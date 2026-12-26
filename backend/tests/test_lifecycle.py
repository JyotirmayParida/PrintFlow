import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from itertools import product
from threading import Barrier

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.app.core.config import ROOT, Settings
from backend.app.db.base import utcnow
from backend.app.main import create_app
from backend.app.models import PrintJob
from backend.app.models import Status as S
from backend.app.services import job_service as service
from backend.app.services.job_service import InvalidTransition, claim, recover, transition

# Independent specification. Reach every starting state through the service.
paths = {
    S.PENDING: [],
    S.QUEUED: [S.QUEUED],
    S.PROCESSING: [S.QUEUED, S.PROCESSING],
    S.READY: [S.QUEUED, S.PROCESSING, S.READY],
    S.FAILED: [S.QUEUED, S.PROCESSING, S.FAILED],
    S.EXPIRED: [S.EXPIRED],
    S.CANCELLED: [S.CANCELLED],
}
allowed = {
    S.PENDING: [S.QUEUED, S.EXPIRED, S.CANCELLED],
    S.QUEUED: [S.PROCESSING, S.EXPIRED, S.CANCELLED],
    S.PROCESSING: [S.READY, S.FAILED],
    S.FAILED: [S.QUEUED, S.EXPIRED, S.CANCELLED],
    S.READY: [S.EXPIRED],
}


@pytest.mark.parametrize(("start", "target"), list(product(S, repeat=2)))
def test_matrix(sessions, job_id, start, target):
    history = [S.PENDING, *paths[start]]
    for step in paths[start]:
        transition(sessions, job_id, step)
    if target in allowed.get(start, []):
        transition(sessions, job_id, target)
        history.append(target)
    else:
        with pytest.raises(InvalidTransition):
            transition(sessions, job_id, target)
    with sessions() as db:
        job = db.get(PrintJob, job_id)
        assert job.status == history[-1]
        assert [e.new_status for e in job.events] == history
        assert [e.previous_status for e in job.events] == [None, *history[:-1]]
        assert job.version == len(history)
        assert bool(job.approved_at) == (S.QUEUED in history)
        assert bool(job.completed_at) == (S.READY in history)
        assert job.pricing.total_amount_paise == 750


def test_retry_limit(sessions, job_id):
    transition(sessions, job_id, S.QUEUED)
    for attempt in range(4):
        claim(sessions, job_id)
        transition(sessions, job_id, S.FAILED)
        if attempt < 3:
            transition(sessions, job_id, S.QUEUED)
    with pytest.raises(service.RetryLimit):
        transition(sessions, job_id, S.QUEUED)
    with sessions() as db:
        job = db.get(PrintJob, job_id)
        assert job.retry_count == 3
        assert job.status == S.FAILED
        assert job.failure_reason == "processing_failed"


def test_deadline(monkeypatch, sessions, job_id):
    future = utcnow() + timedelta(days=1)
    monkeypatch.setattr(service, "utcnow", lambda: future)
    with pytest.raises(service.ExpiredJob):
        transition(sessions, job_id, S.QUEUED)


def test_event_rollback(sessions, job_id):
    with sessions.begin() as db:
        db.execute(
            text("""CREATE TRIGGER fail_event BEFORE INSERT ON job_events
                          BEGIN SELECT RAISE(ABORT,'injected'); END""")
        )
    with pytest.raises(IntegrityError, match="injected"):
        transition(sessions, job_id, S.QUEUED)
    with sessions() as db:
        job = db.get(PrintJob, job_id)
        assert job.status == S.PENDING and job.approved_at is None
        assert job.version == 1 and len(job.events) == 1


def test_competition(sessions, job_id):
    transition(sessions, job_id, S.QUEUED)
    gate = Barrier(2)

    def compete():
        gate.wait(timeout=10)
        try:
            claim(sessions, job_id)
        except InvalidTransition:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(compete) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [False, True]
    with sessions() as db:
        job = db.get(PrintJob, job_id)
        assert job.status == S.PROCESSING
        assert sum(e.new_status == S.PROCESSING for e in job.events) == 1


@pytest.mark.anyio
async def test_restart(sessions, job_id, config):
    transition(sessions, job_id, S.QUEUED)
    path = config.attributes["database_path"]
    code = """import sys
from pathlib import Path
from sqlalchemy.orm import sessionmaker
from backend.app.db.session import database_engine
from backend.app.services.job_service import claim
claim(sessionmaker(database_engine(Path(sys.argv[1]))),int(sys.argv[2]))
print('claimed',flush=True)
input()
"""
    with subprocess.Popen(
        [sys.executable, "-c", code, str(path), str(job_id)],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as worker:
        try:
            assert worker.stdout.readline().strip() == "claimed"
            assert recover(sessions) == 0
            with pytest.raises(InvalidTransition):
                transition(sessions, job_id, S.READY)
        finally:
            worker.communicate("\n", timeout=15)
    assert worker.returncode == 0
    app = create_app(Settings(environment="test", database_path=path))
    async with app.router.lifespan_context(app):
        assert recover(sessions) == 0
        with sessions() as db:
            job = db.get(PrintJob, job_id)
            assert job.status == S.FAILED and job.worker_pid is None
            assert job.failure_reason == "worker_interrupted"
            assert [e.event_type for e in job.events] == [
                "submitted",
                "approved",
                "processing",
                "recovered",
            ]
        transition(sessions, job_id, S.QUEUED)
        with sessions() as db:
            assert db.get(PrintJob, job_id).retry_count == 1


def test_delayed_approval_is_not_retry(sessions, job_id):
    service.approve(sessions, job_id)
    with pytest.raises(InvalidTransition):
        service.approve(sessions, job_id)
    claim(sessions, job_id)
    transition(sessions, job_id, S.FAILED)
    with pytest.raises(InvalidTransition):
        service.approve(sessions, job_id)
    service.retry(sessions, job_id)
    with pytest.raises(InvalidTransition):
        service.retry(sessions, job_id)
    with sessions() as db:
        job = db.get(PrintJob, job_id)
        assert job.retry_count == 1
        assert [e.event_type for e in job.events] == [
            "submitted",
            "approved",
            "processing",
            "failed",
            "retried",
        ]


def test_expired_queue_cannot_be_claimed(monkeypatch, sessions, job_id):
    service.approve(sessions, job_id)
    future = utcnow() + timedelta(days=1)
    monkeypatch.setattr(service, "utcnow", lambda: future)
    with pytest.raises(service.ExpiredJob):
        claim(sessions, job_id)
    transition(sessions, job_id, S.EXPIRED)


def test_missing_job(sessions):
    with pytest.raises(service.JobNotFound):
        claim(sessions, 999)
