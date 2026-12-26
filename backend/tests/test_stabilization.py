import asyncio
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from sqlalchemy import event, text

from backend.app.core.config import ROOT, Settings
from backend.app.db.base import utcnow
from backend.app.db.session import database_engine
from backend.app.main import create_app
from backend.app.models import BusinessPreferences, PrintJob, Status
from backend.app.scheduling import queue
from backend.app.services.job_service import change_job, recover
from backend.app.services.preferences import current, initialize
from backend.tests.test_access import CU, OP, browser, post
from backend.tests.test_orders import prepare, review
from backend.tests.test_printer import make
from backend.tests.test_scheduler import change

pytest_plugins = ["backend.tests.test_access"]
pytestmark = pytest.mark.anyio
URL = OP + "preferences"
RATES = dict(
    mono_paise=300, colour_paise=875, mono_ms=1250, colour_ms=5500, setup_ms=150, aging_ms=60000
)


@pytest.fixture
async def joined(operator, code):
    assert (await post(operator, CU + "join", code)).is_success
    return operator


async def save(c, body):
    token = (await c.get(OP + "csrf")).json()["csrf"]
    return await c.put(URL, json=body, headers={"X-CSRF-Token": token})


async def test_atomic_rates(joined, app, monkeypatch):
    c = joined
    original = (await c.get(URL)).json()
    assert original["revision"] == 1
    previous = (await c.get(OP + "scheduler/settings")).json()
    old = await make(c, False)
    draft = await prepare(c)
    notifications = []
    monkeypatch.setattr(app.state.hub, "publish", notifications.extend)

    def interrupt(session):
        session.flush()
        raise OSError("simulated write failure")

    changed = dict(original, **RATES, shop_name="New name")
    event.listen(app.state.sessions, "before_commit", interrupt)
    try:
        assert (await save(c, changed)).status_code == 503
    finally:
        event.remove(app.state.sessions, "before_commit", interrupt)
    assert (await c.get(URL)).json() == original
    assert (await c.get(OP + "scheduler/settings")).json() == previous
    assert (await post(c, CU + "quotes", draft)).json()["unit_price_paise"] == 200
    assert ("desk.updated", None) not in notifications
    probe = """import sys,json
from backend.app.db.session import database_engine
from backend.app.services.preferences import current, initialize
from backend.app.models import PrintDesk
from backend.app.core.config import Settings
from sqlalchemy.orm import sessionmaker
s=Settings(database_path=sys.argv[1],mono_paise=999)
sessions=sessionmaker(database_engine(s.database_path))
initialize(sessions,s)
with sessions() as db:
 print(json.dumps(dict(current(db).model_dump(),shop_name=db.get(PrintDesk,1).name)))
"""
    data = subprocess.check_output(
        [sys.executable, "-c", probe, str(app.state.settings.database_path)], cwd=ROOT
    )
    assert dict(json.loads(data), revision=1) == original
    stale = await review(c, draft)
    assert (await save(c, dict(changed, mono_ms=-1))).status_code == 422
    assert (await c.get(URL)).json() == original
    saved = await save(c, changed)
    assert saved.json() == dict(changed, revision=2)
    assert (await post(c, CU + "orders", stale)).status_code == 409
    assert (await post(c, CU + "quotes", draft)).json()["unit_price_paise"] == 300
    assert (await c.get(old)).json()["unit_price_paise"] == 200
    assert (await c.get(OP + "queue")).json()["model"]["mono_ms"] == 1250
    assert notifications.count(("desk.updated", None)) == 1
    restarted = create_app(app.state.settings)
    async with restarted.router.lifespan_context(restarted), browser(restarted) as fresh:
        fresh.cookies.update(c.cookies)
        assert (await fresh.get(URL)).json() == saved.json()


async def test_race(operator):
    base = (await operator.get(URL)).json()
    candidates = [dict(base, shop_name=str(n), mono_paise=n, mono_ms=n) for n in (310, 420)]
    results = await asyncio.gather(*(save(operator, d) for d in candidates))
    assert sorted(x.status_code for x in results) == [200, 409]
    winner = next(r.json() for r in results if r.is_success)
    assert (await operator.get(URL)).json() == winner
    assert (await operator.get(OP + "queue")).json()["model"]["mono_ms"] == winner["mono_paise"]


@pytest.mark.parametrize(
    "payload",
    [
        "{",
        "",
        "{}",
        json.dumps(dict(RATES, mono_ms="1")),
        json.dumps(dict(RATES, setup_ms=-1)),
        json.dumps(dict(RATES, colour_paise=10000001)),
        "unreadable",
        "missing",
    ],
)
async def test_recovery(joined, app, payload):
    settings = app.state.settings
    path = settings.database_path.with_suffix(".preferences.json")
    historical = await make(joined, False)
    draft = await prepare(joined)
    body = await review(joined, draft)
    with app.state.sessions.begin() as db:
        db.delete(db.get(BusinessPreferences, 1))
    if payload == "unreadable":
        path.mkdir()
    elif payload != "missing":
        path.write_text(payload)
    instance = create_app(settings)
    async with instance.router.lifespan_context(instance), browser(instance) as c:
        c.cookies.update(joined.cookies)
        assert (await c.get("/api/v1/health")).is_success
        assert (await c.get(historical)).json()["total_amount_paise"] == 1200
        current_values = (await c.get(URL)).json()
        assert current_values == dict(shop_name="Demo shop", revision=0)
        assert (await post(c, CU + "quotes", draft)).status_code == 503
        assert (await post(c, CU + "orders", body)).status_code == 503
        assert (await save(c, dict(current_values, **RATES))).is_success
        assert (await post(c, CU + "quotes", draft)).json()["unit_price_paise"] == 300
        if path.is_file():
            assert path.read_text() == payload
    initialize(app.state.sessions, settings)
    assert (await joined.get(URL)).json()["mono_paise"] == 300


async def test_upgrade_copy(config, tmp_path):
    import sqlite3

    command.upgrade(config, "0005")
    original = config.attributes["database_path"]
    copy = tmp_path / "upgrade copy.db"
    with sqlite3.connect(original) as src, sqlite3.connect(copy) as dest:
        src.execute("UPDATE print_desks SET name='Preserved'")
        src.commit()
        src.backup(dest)
    src.close()
    dest.close()
    config.attributes["database_path"] = copy
    command.upgrade(config, "head")
    command.check(config)
    settings = Settings(database_path=copy)
    path = copy.with_suffix(".preferences.json")
    path.write_text(json.dumps(RATES))
    app = create_app(settings)

    def interrupt(db):
        db.flush()
        raise OSError

    event.listen(app.state.sessions, "before_commit", interrupt, once=True)
    with pytest.raises(OSError):
        initialize(app.state.sessions, settings)
    with app.state.sessions() as db:
        assert db.get(BusinessPreferences, 1) is None
    initialize(app.state.sessions, settings)
    assert json.loads(path.read_text()) == RATES
    path.write_text("{")
    initialize(app.state.sessions, settings)
    with app.state.sessions() as db:
        assert current(db).model_dump() == RATES
        assert db.scalar(text("select name from print_desks")) == "Preserved"
    app.state.sessions.kw["bind"].dispose()
    engine = database_engine(original)
    with engine.connect() as conn:
        assert conn.scalar(text("select version_num from alembic_version")) == "0005"
    engine.dispose()


async def test_boundary(joined, app, monkeypatch):
    from backend.app.services import job_service

    t = utcnow() - timedelta(seconds=11)
    monkeypatch.setattr(job_service, "utcnow", lambda: t)
    await make(joined)
    monkeypatch.setattr(job_service, "utcnow", lambda: t + timedelta(seconds=10))
    second = await make(joined)
    assert (await change(joined, {"priority": "HIGH"}, second + "/priority")).is_success
    await change(joined, {"policy": "AGING"})
    for seconds, expected in [(59.999, [2, 1]), (60, [1, 2]), (70, [2, 1]), (120, [1, 2])]:
        monkeypatch.setattr(
            queue, "utcnow", lambda offset=seconds: t + timedelta(seconds=offset)
        )
        with app.state.sessions() as db:
            items = queue.preview(db, app.state, 1)["items"]
            assert [i["order_id"] for i in items] == expected


async def test_calendar(joined, app, order, sessions):
    from backend.app.services.job_service import submit

    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    yesterday = midnight - timedelta(minutes=1)
    ids = [submit(sessions, order) for _ in range(3)]
    with sessions.begin() as db:
        first, second, third = [db.get(PrintJob, i) for i in ids]
        first.created_at = yesterday
        for target in (
            Status.QUEUED,
            Status.PROCESSING,
            Status.FAILED,
            Status.QUEUED,
            Status.PROCESSING,
            Status.READY,
        ):
            change_job(first, target)
        change_job(second, Status.CANCELLED)
        change_job(third, Status.EXPIRED)

    async def day(offset):
        date = (datetime.now().date() + timedelta(days=offset)).isoformat()
        return (await joined.get(OP + f"report?start={date}&end={date}")).json()

    today = await day(0)
    assert today["submitted_today"] == 2 and today["completed"] == 1
    assert today["status"] == {"CANCELLED": 1, "EXPIRED": 1}
    assert today["today"] == 750 and today["impressions"] == 6
    previous = await day(-1)
    assert previous["status"] == {"READY": 1} and previous["completed"] == 0
    empty = await day(-5)
    assert empty["status"] == {} and empty["completed"] == 0 and empty["render"] is None


async def test_double_write_failure(joined, app, monkeypatch):
    path = await make(joined, False)
    results = await asyncio.gather(*(post(joined, path + "/approve") for _ in range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    calls = []

    def broken(db):
        for job in db.dirty:
            if isinstance(job, PrintJob) and job.status in (Status.READY, Status.FAILED):
                calls.append(job.status)
                raise OSError

    event.listen(app.state.sessions, "before_commit", broken)
    try:
        assert (await post(joined, path + "/print")).status_code == 202
        await asyncio.to_thread(app.state.printer.pool.submit(lambda: None).result, 25)
    finally:
        event.remove(app.state.sessions, "before_commit", broken)
    assert calls == [Status.READY, Status.FAILED, Status.FAILED]
    assert (await joined.get(path)).json()["status"] == "PROCESSING"
    assert (await post(joined, path + "/print")).status_code == 409
    assert recover(app.state.sessions) == 0
    monkeypatch.setattr("backend.app.services.job_service._reused", lambda job: True)
    assert recover(app.state.sessions) == 1
    assert (await joined.get(path)).json()["status"] == "FAILED"
    assert not list((app.state.storage.root / "outputs").iterdir())
