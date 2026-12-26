import asyncio
from datetime import timedelta
from threading import Event

import pytest
from alembic import command
from sqlalchemy import select, text

from backend.app.db.base import utcnow
from backend.app.db.session import database_engine
from backend.app.main import create_app
from backend.app.models import Document, PrintJob, Status
from backend.app.scheduling import queue
from backend.app.services import virtual_printer as vp
from backend.tests.print_samples import sample
from backend.tests.test_access import CU, OP, browser, post
from backend.tests.test_orders import review, upload
from backend.tests.test_printer import make, wait

pytest_plugins = ["backend.tests.test_access"]
pytestmark = pytest.mark.anyio
NEXT = OP + "queue/print-next"
RESUME = OP + "queue/resume"
PAUSE = OP + "queue/pause"
CONFIG = OP + "scheduler/settings"


@pytest.fixture
async def desk(operator, code):
    assert (await post(operator, CU + "join", code)).status_code == 200
    return operator


async def change(c, body, path=CONFIG):
    csrf = (await c.get(OP + "csrf")).json()["csrf"]
    return await c.request(
        "PUT" if path == CONFIG else "PATCH", path, json=body, headers={"X-CSRF-Token": csrf}
    )


async def small(c, operator=None):
    key = (await upload(c, sample(1))).json()["draft_id"]
    data = await review(c, dict(draft_id=key, pages="all", copies=1, print_mode="colour"))
    order = (await post(c, CU + "orders", data)).json()["order_id"]
    path = OP + "orders/" + str(order)
    assert (await post(operator or c, path + "/approve")).status_code == 200
    return path


async def view(c):
    r = await c.get(OP + "queue")
    assert r.status_code == 200, r.text
    return r.json()


async def until(c, path, status):
    async with asyncio.timeout(20):
        while (await c.get(path)).json()["status"] != status:
            await asyncio.sleep(0.05)


@pytest.mark.parametrize(
    ("policy", "expected"), [("FCFS", 1), ("SJF", 2), ("PRIORITY", 2), ("AGING", 2)]
)
async def test_next(desk, policy, expected, sessions):
    paths = [await make(desk), await small(desk)]
    assert (
        await change(desk, {"priority": "URGENT"}, paths[1] + "/priority")
    ).status_code == 200
    assert (await change(desk, {"policy": policy})).status_code == 200
    rows = (await view(desk))["items"]
    assert rows[0]["order_id"] == expected
    assert rows[1]["projected_wait_ms"] == rows[0]["service_ms"]
    assert rows[0]["projected_wait_ms"] == 0
    assert (await post(desk, NEXT)).json()["order_id"] == expected
    await wait(desk, paths[expected - 1], "READY")
    assert len((await view(desk))["items"]) == 1
    with sessions() as db:
        job = db.get(PrintJob, 2)
        assert job.pricing.total_amount_paise == 1000
        assert job.events[2].event_type == "priority_changed"
        assert job.events[2].previous_status == job.events[2].new_status == Status.QUEUED


async def test_dynamic(desk, monkeypatch):
    first = await make(desk)
    await change(desk, {"priority": "LOW"}, first + "/priority")
    await small(desk)
    await change(desk, {"policy": "AGING"})
    t = utcnow()
    monkeypatch.setattr(queue, "utcnow", lambda: t + timedelta(seconds=180))
    items = (await view(desk))["items"]
    assert items[0]["order_id"] == 1
    assert items[0]["effective"] == "URGENT" and items[0]["priority"] == "LOW"


async def test_compete(desk, app, monkeypatch):
    first = await make(desk)
    second = await small(desk)
    gate = Event()
    real = vp.execute

    def block(*args):
        assert gate.wait(10)
        return real(*args)

    monkeypatch.setattr(vp, "execute", block)
    try:
        results = await asyncio.gather(post(desk, NEXT), post(desk, NEXT))
        assert sorted(r.status_code for r in results) == [202, 409]
        assert (await post(desk, first + "/cancel")).status_code == 409
        assert (
            await change(desk, {"priority": "HIGH"}, first + "/priority")
        ).status_code == 409
        assert (await change(desk, {"policy": "SJF"})).status_code == 200
        await post(desk, RESUME)
        assert (await post(desk, second + "/print")).status_code == 409
        assert (await post(desk, NEXT)).status_code == 409
        assert (await post(desk, PAUSE)).status_code == 200
        assert (await view(desk))["active"] == 1
    finally:
        gate.set()
    await wait(desk, first, "READY")
    assert (await desk.get(second)).json()["status"] == "QUEUED"
    await post(desk, RESUME)
    await until(desk, second, "READY")
    attempts = (await desk.get(OP + "scheduler/metrics")).json()["attempts"]
    assert [a["order_id"] for a in attempts] == [1, 2]
    assert all(a["queue_wait_ms"] >= 0 and a["virtual_duration_ms"] > 0 for a in attempts)


async def test_auto_failure_and_arrival(desk, app, sessions):
    first = await make(desk)
    with sessions() as db:
        doc = db.scalar(select(Document))
        source = app.state.storage.path(doc.storage_key)
        source.write_bytes(b"x" * doc.file_size_bytes)
    second = await small(desk)
    await post(desk, RESUME)
    await until(desk, second, "READY")
    assert (await desk.get(first)).json()["status"] == "FAILED"
    third = await make(desk, False)
    assert not (await view(desk))["items"]
    await post(desk, third + "/approve")
    await until(desk, third, "READY")
    with sessions() as db:
        assert db.get(PrintJob, 1).retry_count == 0


async def test_invalid_waiters(desk, app, sessions):
    first = await make(desk)
    second = await small(desk)
    third = await make(desk)
    await post(desk, second + "/cancel")
    with sessions.begin() as db:
        app.state.storage.path(db.get(PrintJob, 1).documents[0].storage_key).unlink()
        db.get(PrintJob, 3).expires_at = utcnow() - timedelta(milliseconds=1)
    assert (await view(desk))["skipped"] == 1
    assert (await post(desk, NEXT)).status_code == 409
    assert (await change(desk, {"priority": "HIGH"}, first + "/priority")).status_code == 409
    assert (await desk.get(third)).json()["status"] == "EXPIRED"
    fourth = await small(desk)
    assert (await post(desk, NEXT)).json()["order_id"] == 4
    await wait(desk, fourth, "READY")


async def test_retry_entry(desk, app, sessions):
    first = await make(desk)
    with sessions() as db:
        approved = db.get(PrintJob, 1).approved_at
    app.state.storage.budget = 1
    await post(desk, NEXT)
    await wait(desk, first, "FAILED")
    app.state.storage.budget = 10**7
    await small(desk)
    assert (await post(desk, first + "/retry")).status_code == 200
    assert [r["order_id"] for r in (await view(desk))["items"]] == [2, 1]
    with sessions() as db:
        assert db.get(PrintJob, 1).approved_at == approved


async def test_restart(desk, app):
    await change(desk, {"policy": "SJF"})
    await post(desk, RESUME)
    assert (await view(desk))["automatic"]
    app.state.dispatcher.close()
    assert (await post(desk, NEXT)).status_code == 409
    new = create_app(app.state.settings)
    async with new.router.lifespan_context(new):
        async with browser(new) as c:
            c.cookies.update(desk.cookies)
            result = await view(c)
            assert result["policy"] == "SJF" and not result["automatic"]


async def test_access(desk, app, code):
    path = await make(desk)
    async with browser(app) as c:
        assert (await c.get(OP + "queue")).status_code == 401
        await post(c, CU + "join", code)
        assert (await post(c, NEXT)).status_code == 401
        assert (await change(c, {"policy": "SJF"})).status_code == 401
        assert (await change(c, {"priority": "HIGH"}, path + "/priority")).status_code == 401
        assert (await c.get(CU + "orders")).json()["items"] == []
        await small(c, desk)
        mine = (await c.get(CU + "orders")).json()["items"]
        assert len(mine) == 1 and mine[0]["order_id"] == 2
        assert set(mine[0]["queue"]) == {"position", "ahead", "projected_wait_ms", "active"}
        assert mine[0]["queue"]["ahead"] == 1
        await post(desk, path + "/cancel")
        assert (await c.get(CU + "orders/2")).json()["queue"]["ahead"] == 0
    assert (await desk.post(RESUME)).status_code == 403
    assert (await change(desk, {"policy": "WRONG"})).status_code == 422
    assert (await change(desk, {"priority": 5}, path + "/priority")).status_code == 422
    async with browser(app, "192.168.0.2") as remote:
        remote.cookies.update(desk.cookies)
        for url in [
            OP + "queue",
            NEXT,
            CONFIG,
            PAUSE,
            RESUME,
            OP + "scheduler/metrics",
            path + "/priority",
        ]:
            method = "GET"
            if url in (NEXT, PAUSE, RESUME):
                method = "POST"
            elif url.endswith("/priority"):
                method = "PATCH"
            elif url == CONFIG:
                method = "PUT"
            assert (await remote.request(method, url)).status_code == 403


def test_migration(config):
    command.upgrade(config, "0004")
    engine = database_engine(config.attributes["database_path"])
    with engine.begin() as db:
        db.execute(
            text(
                """INSERT INTO operators
                (id,desk_id,username,password_hash,is_active,created_at,updated_at)
                VALUES (1,1,'fixture','dummy',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"""
            )
        )
        db.execute(
            text("""INSERT INTO operator_sessions
            (operator_id,digest,expires_at,last_activity_at,created_at)
            VALUES (1,:d,datetime('now','+1 hour'),CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"""),
            {"d": "a" * 64},
        )
        db.execute(
            text("""INSERT INTO customer_tickets (desk_id,ticket_number,created_at,expires_at)
            VALUES (1,'A',CURRENT_TIMESTAMP,datetime('now','+1 hour'))""")
        )
        db.execute(
            text("""INSERT INTO print_jobs
            (id,ticket_id,status,print_mode,source_page_count,selected_page_count,copies,
            priority,expires_at,updated_at,retry_count,version,created_at,approved_at)
            VALUES (1,1,'QUEUED','mono',2,2,1,0,datetime('now','+1 hour'),
            CURRENT_TIMESTAMP,0,1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO pricing_snapshots
            (job_id,unit_price_paise,billable_pages,copies,total_amount_paise,currency,created_at)
            VALUES (1,150,2,1,300,'INR',CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO documents
            (job_id,document_type,storage_key,file_size_bytes,mime_type,
             page_count,created_at,expires_at)
            VALUES (1,'input',:key,42,'application/pdf',2,CURRENT_TIMESTAMP,
                datetime('now','+1 hour'))"""),
            {"key": "c" * 32},
        )
    command.upgrade(config, "head")
    with engine.connect() as db:
        for table in (
            "operators",
            "operator_sessions",
            "documents",
            "pricing_snapshots",
            "print_jobs",
        ):
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 1
        assert db.scalar(text("SELECT priority FROM print_jobs")) == 1
        assert db.scalar(text("SELECT total_amount_paise FROM pricing_snapshots")) == 300
        assert db.scalar(text("SELECT policy FROM scheduler")) == "FCFS"
    engine.dispose()
