import asyncio
import os
import time
from datetime import timedelta
from threading import Event
from uuid import uuid4

import pymupdf as pdf
import pytest
from alembic import command
from sqlalchemy import event, select, text

from backend.app.core.config import Settings
from backend.app.db.base import utcnow
from backend.app.db.session import database_engine
from backend.app.models import Document, PrintJob
from backend.app.models import Status as S
from backend.app.models.access import OperatorSession
from backend.app.services import virtual_printer as vp
from backend.app.services.cleanup import cleanup
from backend.app.services.job_service import change_job, recover
from backend.tests.print_samples import sample, verify
from backend.tests.test_access import CU, OP, browser, post
from backend.tests.test_orders import review, upload

pytest_plugins = ["backend.tests.test_access"]
pytestmark = pytest.mark.anyio


def process(source, count, pages, copies=1, mode="colour", limit=104857600):
    return vp.execute(
        Settings(),
        source,
        dict(pages=pages, source=count, copies=copies, mode=mode, dpi=150, limit=limit),
    )


@pytest.mark.parametrize(
    ("n", "pages", "copies", "mode"),
    [
        (1, [1], 1, "colour"),
        (3, [1, 2, 3], 2, "mono"),
        (10, [2, 5, 8], 3, "colour"),
        (10, [1, 2, 3, 6, 8, 9, 10], 2, "mono"),
        (20, list(range(1, 21)), 5, "colour"),
        (20, list(range(1, 21)), 5, "mono"),
    ],
)
def test_sequence(n, pages, copies, mode):
    data = sample(n)
    start = time.perf_counter()
    result = process(data, n, pages, copies, mode)
    print(mode, len(pages) * copies, len(result), round(time.perf_counter() - start, 3))
    verify(result, pages * copies, mode == "mono")


@pytest.mark.parametrize("mode", ["mono", "colour"])
def test_mixed(mode):
    data = sample(3, mixed=True)
    with (
        pdf.open(stream=data) as src,
        pdf.open(stream=process(data, 3, [1, 2, 3], 1, mode)) as out,
    ):
        for before, after in zip(src, out, strict=True):
            assert before.rect == after.rect
            assert min(after.get_pixmap().samples) < 70
            assert after.get_pixmap().pixel(10, 10) != (255, 255, 255) or before.rotation == 90


def test_annotation():
    with pdf.open(stream=process(sample(1, annotated=True, gray=True), 1, [1])) as out:
        pix = out[0].get_pixmap(dpi=144)
        assert any(pix.pixel(x, 400)[1] < 100 for x in range(46, 51))
        assert not out[0].first_annot


def test_size_limit():
    with pytest.raises(vp.Failure, match="resource_limit"):
        process(sample(1), 1, [1], limit=100)


def test_corrupt():
    with pytest.raises(vp.Failure, match="unsupported_pdf"):
        process(b"%PDF-broken", 1, [1])


def test_timeout():
    with pytest.raises(vp.Failure, match="timeout"):
        vp.execute(Settings().model_copy(update={"render_seconds": 0.001}), sample(1), {})


def test_upgrade_03(config):
    command.upgrade(config, "0003")
    engine = database_engine(config.attributes["database_path"])
    with engine.begin() as conn:
        conn.execute(text("UPDATE print_desks SET name='Sample desk'"))
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT name FROM print_desks")) == "Sample desk"
        assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0006"
    engine.dispose()


@pytest.fixture
async def desk(operator, code):
    assert (await post(operator, CU + "join", code)).status_code == 200
    return operator


async def make(c, approved=True):
    draft = (await upload(c, sample(3))).json()["draft_id"]
    body = await review(c, dict(draft_id=draft, pages="all", copies=2, print_mode="mono"))
    key = (await post(c, CU + "orders", body)).json()["order_id"]
    path = OP + "orders/" + str(key)
    if approved:
        assert (await post(c, path + "/approve")).status_code == 200
    return path


async def wait(c, path, status):
    async with asyncio.timeout(25):
        while True:
            data = (await c.get(path)).json()
            if data["status"] != "PROCESSING":
                assert data["status"] == status, data.get("printer")
                return data
            await asyncio.sleep(0.08)


async def test_ready(desk, app, sessions, monkeypatch):
    path = await make(desk)
    assert (await post(desk, path + "/print", {"copies": 5})).status_code == 202
    item = await wait(desk, path, "READY")
    assert item["printer"]["pages"] == 6
    assert (await post(desk, path + "/print")).status_code == 409
    assert not (await desk.get(OP + "printer/status")).json()["busy"]
    url = path + "/output"
    response = await desk.get(url)
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert "no-store" in response.headers["cache-control"]
    verify(response.content, [1, 2, 3] * 2, True)
    assert (await desk.get(url)).content == response.content
    assert (await desk.get(CU + "orders/1")).json()["printer"] is None
    storage = app.state.storage
    cleanup(app.state)
    assert not list((storage.root / "uploads").iterdir())
    (output,) = list((storage.root / "outputs").iterdir())
    assert (await desk.get("/outputs/" + output.name)).status_code == 404
    output.write_bytes(b"x" * len(response.content))
    assert (await desk.get(url)).status_code == 409
    with sessions.begin() as db:
        job = db.get(PrintJob, 1)
        job.expires_at = utcnow() - timedelta(milliseconds=1)
        assert len(job.documents) == 2 and len(job.events) == 4
    assert (await desk.get(url)).status_code == 410
    with monkeypatch.context() as patch:
        patch.setattr(storage, "remove", lambda *args: False)
        cleanup(app.state)
        assert output.exists()
    cleanup(app.state)
    cleanup(app.state)
    assert not output.exists()
    with sessions() as db:
        job = db.get(PrintJob, 1)
        assert job.status == S.EXPIRED and len(job.events) == 5
        assert job.pricing.total_amount_paise == 1200


@pytest.mark.parametrize("same", [True, False])
async def test_reservation(desk, app, sessions, monkeypatch, same):
    paths = [await make(desk), await make(desk)]
    gate = Event()
    entered = Event()

    def block(*args):
        entered.set()
        gate.wait(10)
        raise vp.Failure("worker_exit")

    monkeypatch.setattr(vp, "execute", block)
    try:
        replies = await asyncio.gather(
            *(post(desk, p + "/print") for p in (paths[:1] * 2 if same else paths))
        )
        assert sorted(r.status_code for r in replies) == [202, 409]
        assert await asyncio.to_thread(entered.wait, 3)
        assert recover(sessions) == 0
        cleanup(app.state)
        async with asyncio.timeout(3):
            assert (await desk.get("/api/v1/health")).status_code == 200
            states = [(await desk.get(p)).json()["status"] for p in paths]
            assert sorted(states) == ["PROCESSING", "QUEUED"]
            assert (await desk.get(OP + "printer/status")).json()["busy"]
    finally:
        gate.set()
    path = paths[states.index("PROCESSING")]
    assert (await wait(desk, path, "FAILED"))["printer"]["retry"]
    assert not (await desk.get(OP + "printer/status")).json()["busy"]
    for i in range(3):
        assert (await post(desk, path + "/retry")).json()["status"] == "QUEUED"
        assert (await post(desk, path + "/print")).status_code == 202
        assert (await wait(desk, path, "FAILED"))["printer"]["retries_left"] == 2 - i
    assert (await post(desk, path + "/retry")).status_code == 409


@pytest.mark.parametrize(
    "case", ["missing", "changed", "selection", "quota", "publish", "commit"]
)
async def test_failure(desk, app, sessions, monkeypatch, case):
    path = await make(desk)
    storage = app.state.storage
    (source,) = list((storage.root / "uploads").iterdir())
    if case == "missing":
        source.unlink()
    if case == "changed":
        source.write_bytes(b"x" * source.stat().st_size)
    if case == "selection":
        with sessions.begin() as db:
            db.get(PrintJob, 1).page_selection = "1,2,9"
    if case == "quota":
        storage.budget = 1
    if case == "publish":

        def broken(*args):
            raise OSError

        monkeypatch.setattr(os, "link", broken)
    if case == "commit":

        def broken_commit(conn):
            if list((storage.root / "outputs").iterdir()):
                raise RuntimeError

        event.listen(app.state.sessions.kw["bind"], "commit", broken_commit)
    assert (await post(desk, path + "/print")).status_code == 202
    item = await wait(desk, path, "FAILED")
    assert item["printer"]["retry"] == (case in {"quota", "publish", "commit"})
    if case == "commit":
        event.remove(app.state.sessions.kw["bind"], "commit", broken_commit)
    orphan = storage.path(uuid4().hex, "outputs")
    orphan.write_bytes(b"incomplete")
    cleanup(app.state)
    assert not list((storage.root / "outputs").iterdir())
    assert not list((storage.root / "temp").iterdir())
    with sessions() as db:
        assert not db.scalar(select(Document).where(Document.document_type == "output"))


async def test_access(desk, app, sessions, code):
    path = await make(desk, False)
    assert (await post(desk, path + "/print")).status_code == 409
    assert (await desk.post(path + "/print")).status_code == 403
    async with browser(app) as c:
        for joined in (False, True):
            if joined:
                await post(c, CU + "join", code)
            assert (await post(c, path + "/print")).status_code == 401
            assert (await c.get(path + "/output")).status_code == 401
    async with browser(app, "192.168.0.2") as remote:
        remote.cookies.update(desk.cookies)
        assert (await remote.get(path + "/output")).status_code == 403
        assert (await remote.post(path + "/print")).status_code == 403
    await post(desk, path + "/cancel")
    assert (await post(desk, path + "/print")).status_code == 409
    with sessions.begin() as db:
        session = db.scalar(select(OperatorSession))
        session.created_at = utcnow() - timedelta(hours=2)
        session.expires_at = utcnow() - timedelta(seconds=2)
    assert (await post(desk, path + "/print")).status_code == 401


async def test_recovery(desk, app, sessions, monkeypatch):
    path = await make(desk)
    with sessions.begin() as db:
        job = db.get(PrintJob, 1)
        change_job(job, S.PROCESSING)
        job.attempt = token = uuid4().hex
    monkeypatch.setattr("backend.app.services.job_service._reused", lambda job: True)
    assert recover(sessions) == 1
    with pytest.raises(vp.Failure, match="claim_changed"):
        vp.finish(app.state, 1, token, 3, b"stale")
    assert (await post(desk, path + "/retry")).status_code == 200
    assert not list((app.state.storage.root / "outputs").iterdir())


async def test_expired_claim(desk, sessions):
    path = await make(desk)
    with sessions.begin() as db:
        db.get(PrintJob, 1).expires_at = utcnow() - timedelta(microseconds=1)
    assert (await post(desk, path + "/print")).status_code == 409
    assert (await desk.get(path)).json()["status"] == "EXPIRED"


async def test_missing_output(desk, app):
    path = await make(desk)
    await post(desk, path + "/print")
    await wait(desk, path, "READY")
    (output,) = list((app.state.storage.root / "outputs").iterdir())
    output.unlink()
    assert (await desk.get(path + "/output")).status_code == 404
    assert not (await desk.get(path)).json()["printer"]["available"]


@pytest.mark.parametrize("exit_code", [0, 7])
async def test_bad_worker(desk, app, monkeypatch, tmp_path, exit_code):
    path = await make(desk)
    script = tmp_path / "fake.py"
    script.write_text(
        "import sys; sys.stdin.buffer.read(); print('invalid'); sys.exit("
        + str(exit_code)
        + ")"
    )
    original = vp.subprocess.Popen

    def faulty(args, **kwargs):
        return original([args[0], "-I", str(script)], **kwargs)

    monkeypatch.setattr(vp.subprocess, "Popen", faulty)
    assert (await post(desk, path + "/print")).status_code == 202
    await wait(desk, path, "FAILED")
    assert not (await desk.get(OP + "printer/status")).json()["busy"]
    assert not list((app.state.storage.root / "outputs").iterdir())


def test_form_rejection():
    with pdf.open() as d:
        p = d.new_page()
        field = pdf.Widget()
        field.field_type = pdf.PDF_WIDGET_TYPE_TEXT
        field.field_name = "sample"
        field.rect = pdf.Rect(20, 20, 140, 60)
        p.add_widget(field)
        with pytest.raises(vp.Failure, match="unsupported_pdf"):
            process(d.tobytes(), 1, [1])
