import asyncio

import pytest
from fastapi import HTTPException, WebSocket

from backend.app.db.base import utcnow
from backend.app.live import identity
from backend.app.models import PrintJob, Scheduler, Status
from backend.app.services.preferences import current, initialize
from backend.tests.test_access import CU, OP, ORIGIN, post
from backend.tests.test_printer import wait
from backend.tests.test_scheduler import small

pytest_plugins = ["backend.tests.test_access"]
pytestmark = pytest.mark.anyio


async def socket(c, app, role="operator", peer="127.0.0.1", origin=ORIGIN):
    path = "/api/v1/" + role + "/"
    csrf = (await c.get(path + "csrf")).json()["csrf"]
    req = c.build_request("GET", path + "ws")
    headers = [(k, v) for k, v in req.headers.raw if k.lower() in (b"host", b"cookie")]
    return WebSocket(
        dict(
            type="websocket",
            app=app,
            path=path + "ws",
            scheme="ws",
            client=(peer, 5000),
            query_string=b"",
            headers=[(k.lower(), v) for k, v in headers] + [(b"origin", origin.encode())],
            subprotocols=["pf.v1", "csrf." + csrf],
        ),
        None,
        None,
    )


@pytest.mark.parametrize(
    "bad", ["origin", "host", "peer", "role", "protocol", "query", "logout"]
)
async def test_denial(operator, app, bad):
    ws = await socket(operator, app)
    assert identity(ws, "operator") is None
    if bad == "origin":
        ws = await socket(operator, app, origin="http://other")
    if bad == "host":
        ws = await socket(operator, app)
        ws.scope["headers"].append((b"host", b"duplicate"))
    if bad == "peer":
        ws = await socket(operator, app, peer="192.168.0.4")
    if bad == "protocol":
        ws.scope["subprotocols"] = []
    if bad == "query":
        ws = await socket(operator, app)
        ws.scope["query_string"] = b"x=1"
    if bad == "logout":
        await post(operator, OP + "logout")
    with pytest.raises(HTTPException):
        identity(ws, "customer" if bad == "role" else "operator")


async def test_events(operator, code, app):
    await post(operator, CU + "join", code)
    ticket = identity(await socket(operator, app, "customer"), "customer")
    hub = app.state.hub
    owner = asyncio.Queue(32)
    other = asyncio.Queue(2)
    hub.clients.update({owner: ticket, other: ticket + 1})
    with app.state.sessions() as db:
        db.get(Scheduler, 1).policy = "SJF"
        db.flush()
        db.rollback()
    await asyncio.sleep(0.01)
    assert owner.empty()
    await small(operator)
    assert await asyncio.wait_for(owner.get(), 2) == "order.created"
    assert await owner.get() == "order.approved"
    assert await other.get() == "queue.updated"
    for _ in range(40):
        hub.publish([("order.ready", ticket)])
    assert other.qsize() <= 2
    assert await other.get() == "queue.updated"


async def test_report(operator, code, app):
    await post(operator, CU + "join", code)
    path = await small(operator)
    assert (await operator.get(OP + "orders?search=%231&mode=colour")).json()["total"] == 1
    assert (await operator.get(OP + "orders?mode=mono")).json()["total"] == 0
    assert (await operator.get(OP + "report")).json()["counts"] == {"QUEUED": 1}
    await post(operator, path + "/print")
    await wait(operator, path, "READY")
    with app.state.sessions.begin() as db:
        job = db.get(PrintJob, 1)
        job.expires_at = utcnow()
    result = (await operator.get(OP + "report")).json()
    assert result["completed"] == 1 and result["today"] == 1000 and result["impressions"] == 1
    assert result["status"] == {Status.EXPIRED: 1}
    assert result["wait"] >= 0 and result["render"] >= 0


async def test_settings(operator, app):
    url = OP + "preferences"
    data = (await operator.get(url)).json()
    headers = {"X-CSRF-Token": (await operator.get(OP + "csrf")).json()["csrf"]}
    assert (
        await operator.put(url, json=dict(data, aging_ms=0), headers=headers)
    ).status_code == 422
    assert (
        await operator.put(url, json=dict(data, mono_paise=475), headers=headers)
    ).is_success
    settings = app.state.settings.model_copy(update=dict(mono_paise=20))
    initialize(app.state.sessions, settings)
    with app.state.sessions() as db:
        assert current(db).mono_paise == 475
