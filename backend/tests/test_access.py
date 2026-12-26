import asyncio
import secrets
from datetime import timedelta
from io import BytesIO

import pytest
import zxingcpp
from alembic import command
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.core import access
from backend.app.core.config import Settings
from backend.app.db.base import utcnow
from backend.app.db.session import database_engine, schema_ready
from backend.app.main import create_app
from backend.app.models import CustomerTicket, PrintDesk, PrintJob
from backend.app.models.access import CustomerSession, DeskQR, Operator, OperatorSession

pytestmark = pytest.mark.anyio
ORIGIN = "http://127.0.0.1:5173"
LOGIN = {"username": "test.user", "password": secrets.token_urlsafe(24)}
SETUP = {**LOGIN, "shop_name": "Demo shop"}
OP = "/api/v1/operator/"
CU = "/api/v1/customer/"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def app(config, sessions):
    instance = create_app(
        Settings(
            environment="test",
            database_path=config.attributes["database_path"],
            customer_origin=ORIGIN,
        )
    )
    async with instance.router.lifespan_context(instance):
        yield instance


def browser(app, peer="127.0.0.1", origin=ORIGIN):
    return AsyncClient(
        transport=ASGITransport(app=app, client=(peer, 5000)),
        base_url=origin,
        headers={"Origin": origin},
    )


async def post(client, path, data=None):
    prefix = CU if path.startswith(CU) else OP
    token = (await client.get(prefix + "csrf")).json()["csrf"]
    return await client.post(path, json=data or {}, headers={"X-CSRF-Token": token})


@pytest.fixture
async def client(app):
    async with browser(app) as c:
        yield c


@pytest.fixture
async def operator(client):
    assert (await post(client, OP + "setup", SETUP)).status_code == 201
    assert (await post(client, OP + "login", LOGIN)).status_code == 200
    return client


@pytest.fixture
async def code(operator):
    response = await post(operator, OP + "qr/generate")
    assert response.status_code == 200
    return {"credential": response.json()["url"].split("#")[1]}


async def test_setup(client, sessions):
    assert not (await client.get(OP + "setup-status")).json()["configured"]
    result = await post(client, OP + "setup", SETUP)
    assert result.json() == {"configured": True}
    assert (await post(client, OP + "setup", SETUP)).status_code == 409
    assert (await client.get(OP + "setup-status")).json()["configured"]
    with sessions() as db:
        account = db.get(Operator, 1)
        assert account.password_hash.startswith("$argon2id$")
        assert LOGIN["password"] not in account.password_hash
        assert db.get(PrintDesk, 1).name == SETUP["shop_name"]
    with pytest.raises(IntegrityError), sessions.begin() as db:
        db.add(Operator(id=2, desk_id=1, username="another", password_hash="invalid"))


async def test_simultaneous_setup(app, client):
    async with browser(app) as other:
        results = await asyncio.gather(
            post(client, OP + "setup", SETUP), post(other, OP + "setup", SETUP)
        )
        assert sorted(r.status_code for r in results) == [201, 409]


@pytest.mark.parametrize(
    "bad",
    [
        {"username": "x!"},
        {"shop_name": " "},
        {"password": "short"},
        {"password": " " * 20},
        {"username": "a" * 33},
        {"password": "x" * 257},
    ],
)
async def test_invalid_setup(client, bad):
    result = await post(client, OP + "setup", SETUP | bad)
    assert result.status_code == 422
    assert result.json() == {"detail": "Check the supplied fields"}


@pytest.mark.parametrize(
    "path",
    [
        "setup-status",
        "setup",
        "csrf",
        "login",
        "logout",
        "me",
        "qr",
        "qr/image",
        "qr/generate",
        "qr/revoke",
        "qr/rotate",
    ],
)
async def test_remote(app, path):
    async with browser(app, "192.168.1.12") as c:
        c.headers.update(
            {"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "::1", "Forwarded": "for=127.0.0.1"}
        )
        method = "GET" if path in ("setup-status", "csrf", "me", "qr", "qr/image") else "POST"
        assert (await c.request(method, OP + path, json=SETUP)).status_code == 403


async def test_ipv6(app):
    async with browser(app, "::1", "http://[::1]:8765") as c:
        assert (await post(c, OP + "setup", SETUP)).status_code == 201


@pytest.mark.parametrize(
    "path", ["setup", "login", "logout", "qr/generate", "qr/rotate", "qr/revoke"]
)
async def test_csrf(client, path):
    assert (await client.post(OP + path, json=SETUP)).status_code == 403
    token = (await client.get(OP + "csrf")).json()["csrf"]
    for headers in [
        {"X-CSRF-Token": "0" * 64},
        {"Origin": "https://example.com", "X-CSRF-Token": token},
        {"Host": "bad.example", "X-CSRF-Token": token},
    ]:
        assert (await client.post(OP + path, json=SETUP, headers=headers)).status_code == 403


async def test_missing_origin_and_customer_csrf(client):
    client.headers.pop("origin")
    assert (await post(client, OP + "setup", SETUP)).status_code == 403
    client.headers["origin"] = ORIGIN
    for path in ["join", "logout"]:
        assert (await client.post(CU + path, json={})).status_code == 403


async def test_login_rotation_logout(operator, app, sessions):
    old = operator.cookies["pf_operator"]
    csrf = (await operator.get(OP + "csrf")).json()["csrf"]
    result = await post(operator, OP + "login", LOGIN)
    assert result.status_code == 200
    assert set(result.json()) == {"username", "shop_name", "expires_at"}
    header = result.headers["set-cookie"].lower()
    assert all(v in header for v in ("httponly", "samesite=strict", "path=/api/v1/operator"))
    token = operator.cookies["pf_operator"]
    assert token != old and token not in result.text
    with sessions() as db:
        assert db.scalar(
            select(OperatorSession).where(OperatorSession.digest == access.digest(old))
        ).revoked_at
    assert (
        await operator.post(OP + "logout", headers={"X-CSRF-Token": csrf})
    ).status_code == 403
    async with browser(app) as stale:
        stale.cookies.set("pf_operator", old)
        assert (await stale.get(OP + "me")).status_code == 401
    assert (await post(operator, OP + "logout")).status_code == 204
    operator.cookies.set("pf_operator", token)
    assert (await operator.get(OP + "me")).status_code == 401


async def test_cooldown(client, monkeypatch):
    await post(client, OP + "setup", SETUP)
    monkeypatch.setattr(access, "monotonic", lambda: 100)
    for i in range(5):
        bad = LOGIN | ({"username": "unknown"} if i % 2 else {"password": "incorrect"})
        result = await post(client, OP + "login", bad)
        assert result.status_code == 401
        assert result.json() == {"detail": "Invalid username or password"}
    assert (await post(client, OP + "login", LOGIN)).status_code == 429
    monkeypatch.setattr(access, "monotonic", lambda: 161)
    assert (await post(client, OP + "login", LOGIN)).status_code == 200


@pytest.mark.parametrize("cause", ["idle", "absolute", "revoked", "disabled"])
async def test_expired_operator(operator, sessions, cause):
    with sessions.begin() as db:
        row = db.scalar(select(OperatorSession))
        if cause == "idle":
            row.last_activity_at = utcnow() - timedelta(hours=1)
        if cause == "absolute":
            row.created_at = utcnow() - timedelta(days=1)
            row.expires_at = utcnow() - timedelta(seconds=1)
        if cause == "revoked":
            row.revoked_at = utcnow()
        if cause == "disabled":
            db.get(Operator, 1).is_active = False
    assert (await operator.get(OP + "me")).status_code == 401
    assert (await post(operator, OP + "qr/generate")).status_code == 401


async def test_qr_decode(operator, code, sessions):
    image = await operator.get(OP + "qr/image")
    assert image.headers["content-type"] == "image/png"
    assert image.headers["cache-control"] == "no-store"
    decoded = zxingcpp.read_barcode(Image.open(BytesIO(image.content)))
    assert decoded.text == ORIGIN + "/join#" + code["credential"]
    with sessions() as db:
        assert db.scalar(select(DeskQR.digest)) == access.digest(code["credential"])
    assert (await post(operator, OP + "qr/generate")).status_code == 409


@pytest.mark.parametrize("cause", ["expired", "inactive", "revoked", "rotated", "invalid"])
async def test_bad_code(operator, code, sessions, cause):
    if cause == "expired":
        with sessions.begin() as db:
            row = db.scalar(select(DeskQR))
            row.created_at = utcnow() - timedelta(days=2)
            row.expires_at = utcnow() - timedelta(days=1)
    if cause == "inactive":
        with sessions.begin() as db:
            db.get(PrintDesk, 1).is_active = False
    if cause == "revoked":
        assert (await post(operator, OP + "qr/revoke")).status_code == 200
    if cause == "rotated":
        assert (await post(operator, OP + "qr/rotate")).status_code == 200
    if cause == "invalid":
        code = {"credential": secrets.token_urlsafe(32)}
    assert (await post(operator, CU + "join", code)).status_code == 403


async def test_separation(app, operator, code, sessions):
    first = (await post(operator, CU + "join", code)).json()
    assert set(first) == {"ticket_number", "shop_name", "expires_at"}
    assert (await post(operator, CU + "join", code)).json() == first
    assert (await operator.get(OP + "me")).status_code == 200
    async with browser(app) as other:
        second = (await post(other, CU + "join", code)).json()
        assert first["ticket_number"] != second["ticket_number"]
        assert (await other.get(CU + "me?ticket=" + first["ticket_number"])).json() == second
        assert (await other.get(CU + "tickets/" + first["ticket_number"])).status_code == 404
        assert (await other.get("/api/v1/output/" + first["ticket_number"])).status_code == 404
        assert (await other.get("/runtime/data/printflow.db")).status_code == 404
        assert (await other.get(OP + "qr/image")).status_code == 401
        other.cookies.set("pf_operator", other.cookies["pf_customer"])
        assert (await post(other, OP + "qr/rotate")).status_code == 401
        other.cookies.clear()
        other.cookies.set("pf_customer", first["ticket_number"])
        assert (await other.get(CU + "me")).status_code == 401
    with sessions() as db:
        assert db.scalar(select(func.count(CustomerTicket.id))) == 2
        assert db.scalar(
            select(CustomerSession).where(
                CustomerSession.digest == access.digest(operator.cookies["pf_customer"])
            )
        )
    await post(operator, OP + "qr/rotate")
    assert (await operator.get(CU + "me")).json() == first
    await post(operator, CU + "logout")
    assert (await operator.get(CU + "me")).status_code == 401
    assert (await operator.get(OP + "me")).status_code == 200


@pytest.mark.parametrize("reason", ["expired", "revoked", "ticket"])
async def test_customer_expiry(operator, code, sessions, reason):
    assert (await post(operator, CU + "join", code)).status_code == 200
    with sessions.begin() as db:
        row = db.scalar(select(CustomerTicket if reason == "ticket" else CustomerSession))
        if reason == "revoked":
            row.revoked_at = utcnow()
        else:
            row.created_at = utcnow() - timedelta(days=1)
            row.expires_at = utcnow() - timedelta(minutes=1)
    assert (await operator.get(CU + "me")).status_code == 401


async def test_join_throttle(client):
    bad = {"credential": "x" * 43}
    for _ in range(20):
        assert (await post(client, CU + "join", bad)).status_code == 403
    assert (await post(client, CU + "join", bad)).status_code == 429


async def test_restart_qr(operator, code, app):
    app.state.qr_token = None
    assert (await operator.get(OP + "qr")).json()["state"] == "rotate"
    assert (await post(operator, CU + "join", code)).status_code == 200


async def test_upgrade(config):
    command.upgrade(config, "0001")
    engine = database_engine(config.attributes["database_path"])
    sessions = sessionmaker(engine)
    with sessions.begin() as db:
        assert not schema_ready(db)
        db.add(
            CustomerTicket(
                desk_id=1, ticket_number="A-01", expires_at=utcnow() + timedelta(hours=2)
            )
        )
    # Seed the historical schema without binding columns introduced after 0001.
    key = 1
    with sessions.begin() as db:
        db.execute(
            text("""INSERT INTO print_jobs
            (id,ticket_id,status,print_mode,source_page_count,selected_page_count,copies,
             priority,expires_at,updated_at,retry_count,version,created_at)
            VALUES (1,1,'PENDING','mono',2,2,1,0,datetime('now','+1 hour'),
            CURRENT_TIMESTAMP,0,1,CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO pricing_snapshots
            (job_id,unit_price_paise,billable_pages,copies,total_amount_paise,currency,created_at)
            VALUES (1,150,2,1,300,'INR',CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO job_events
            (job_id,new_status,event_type,actor_type,created_at)
            VALUES (1,'PENDING','submitted','customer',CURRENT_TIMESTAMP)""")
        )
    engine.dispose()
    for revision in ("head", "0001", "head"):
        if revision == "0001":
            command.downgrade(config, revision)
        else:
            command.upgrade(config, revision)
        with sessions() as db:
            from sqlalchemy.orm import defer

            job = db.get(PrintJob, key, options=[defer(PrintJob.attempt)])
            assert job.pricing.total_amount_paise == 300 and len(job.events) == 1
            assert job.ticket.ticket_number == "A-01"
            assert schema_ready(db) == (revision == "head")
        with pytest.raises(IntegrityError), sessions.begin() as db:
            db.execute(text("DELETE FROM job_events"))
        engine.dispose()


@pytest.mark.parametrize(
    "value",
    [
        "http://8.8.8.8",
        "http://example.com",
        "http://localhost/path",
        "http://localhost:0",
        "http://user@localhost",
    ],
)
async def test_origin_validation(value):
    with pytest.raises(ValueError):
        access.customer_origin(Settings(customer_origin=value))


async def test_lan(app, operator):
    origin = "http://192.168.1.10:8765"
    app.state.settings.customer_origin = origin
    url = (await post(operator, OP + "qr/generate")).json()["url"]
    assert url.startswith(origin + "/join#")
    async with browser(app, "192.168.1.22", origin) as remote:
        assert (await remote.get(OP + "setup-status")).status_code == 403
        assert (
            await post(remote, CU + "join", {"credential": url.split("#")[1]})
        ).status_code == 200


async def test_offline_reset(operator, code, sessions):
    from backend.reset_operator import reset

    password = secrets.token_urlsafe(32)
    reset(sessions, password)
    assert (await operator.get(OP + "me")).status_code == 401
    assert (await post(operator, CU + "join", code)).status_code == 403
    assert (await post(operator, OP + "login", LOGIN)).status_code == 401
    assert (
        await post(operator, OP + "login", LOGIN | {"password": password})
    ).status_code == 200


async def test_concurrent_duplicate_join(operator, code, sessions):
    token = (await operator.get(CU + "csrf")).json()["csrf"]
    results = await asyncio.gather(
        *(
            operator.post(CU + "join", json=code, headers={"X-CSRF-Token": token})
            for _ in range(2)
        )
    )
    assert sorted(r.status_code for r in results) == [200, 409]
    with sessions() as db:
        assert db.scalar(select(func.count(CustomerTicket.id))) == 1


async def test_production(app):
    app.state.settings.environment = "production"
    async with browser(app) as plain:
        assert (await plain.get(OP + "csrf")).status_code == 403
    async with browser(app, origin="https://localhost") as secure:
        assert (await post(secure, OP + "setup", SETUP)).status_code == 201
        result = await post(secure, OP + "login", LOGIN)
        assert result.status_code == 200
        assert "secure" in result.headers["set-cookie"].lower()


async def test_lan_detection(monkeypatch):
    settings = Settings(customer_origin="lan")
    monkeypatch.setattr(
        access.socket, "gethostbyname_ex", lambda _: ("host", [], ["192.168.0.10"])
    )
    assert access.customer_origin(settings) == "http://192.168.0.10:8765"
    monkeypatch.setattr(access.socket, "gethostbyname_ex", lambda _: ("host", [], []))
    with pytest.raises(ValueError):
        access.customer_origin(settings)
