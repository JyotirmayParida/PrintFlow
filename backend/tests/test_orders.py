import asyncio
import subprocess
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pymupdf
import pytest
from alembic import command
from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import ROOT, Settings
from backend.app.db.base import utcnow
from backend.app.db.session import database_engine, schema_ready
from backend.app.models import Document, JobEvent, PricingSnapshot, PrintJob, Status
from backend.app.models.access import CustomerSession, DeskQR, Operator
from backend.app.models.draft import UploadDraft
from backend.app.schemas.orders import Preferences
from backend.app.services import storage
from backend.app.services.cleanup import cleanup
from backend.app.services.job_service import claim
from backend.app.services.pricing import parse_pages, price
from backend.tests.test_access import (
    CU,
    OP,
    browser,
    post,
)

pytest_plugins = ["backend.tests.test_access"]

SAMPLE = (ROOT / "reference/sample.pdf").read_bytes()


def pdf(n=1, width=500, locked=False):
    with pymupdf.open() as doc:
        for _ in range(n):
            doc.new_page(width=width, height=700)
        if locked:
            return doc.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                owner_pw=uuid4().hex,
                user_pw=uuid4().hex,
            )
        return doc.tobytes()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("all", [1, 2, 3, 4, 5]),
        ("1", [1]),
        ("1-3", [1, 2, 3]),
        ("1,3,5", [1, 3, 5]),
        (" 2 - 3 , 1 ", [1, 2, 3]),
        ("3,3,1", [1, 3]),
        ("1-3,2-4", [1, 2, 3, 4]),
    ],
)
def test_ranges(value, expected):
    assert parse_pages(value, 5) == expected


@pytest.mark.parametrize(
    "value",
    [
        "0",
        "-1",
        "3-1",
        "1/3",
        "1,",
        "1,,2",
        "1-2-3",
        "6",
        "",
        "   ",
        "9" * 200,
        "1-999999999",
        "2.0",
    ],
)
def test_bad_ranges(value):
    with pytest.raises(HTTPException):
        parse_pages(value, 5)


@pytest.mark.parametrize(
    ("count", "selection", "copies", "mode", "total"),
    [
        (3, "all", 2, "mono", 1200),
        (4, "all", 3, "colour", 12000),
        (15, "1-5,8,10-12", 2, "mono", 3600),
        (20, "all", 5, "colour", 100000),
    ],
)
def test_prices(count, selection, copies, mode, total):
    result = price(
        Settings(),
        Settings(),
        count,
        Preferences(draft_id="a" * 32, pages=selection, copies=copies, print_mode=mode),
    )
    assert type(result.total_amount_paise) is int
    assert result.total_amount_paise == total


@pytest.fixture
async def user(operator, code):
    assert (await post(operator, CU + "join", code)).status_code == 200
    return operator


async def upload(c, body=SAMPLE, name="sample.pdf", mime="application/pdf", csrf=True):
    headers = {"Content-Type": mime, "X-PDF-Name": name}
    if csrf:
        headers["X-CSRF-Token"] = (await c.get(CU + "csrf")).json()["csrf"]
    return await c.post(CU + "drafts", headers=headers, content=body)


async def prepare(c):
    response = await upload(c)
    assert response.status_code == 201, response.text
    key = response.json()["draft_id"]
    return dict(draft_id=key, print_mode="mono", copies=2, pages="all")


async def review(c, prefs):
    result = await post(c, CU + "quotes", prefs)
    assert result.status_code == 200, result.text
    return dict(draft_id=prefs["draft_id"], quote_id=result.json()["quote_id"])


async def confirmed(c):
    body = await review(c, await prepare(c))
    result = await post(c, CU + "orders", body)
    assert result.status_code == 200, result.text
    return result.json()["order_id"]


@pytest.mark.parametrize("count", [1, 3, 20])
def test_valid_pdf(count):
    assert storage.analyse(pdf(count), Settings()) == count


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"not a pdf",
        b"%PDF-1.7\ncorrupt\n%%EOF",
        SAMPLE[:-100],
        pdf(21),
        pdf(locked=True),
        pdf(width=3000),
    ],
    ids=["empty", "renamed", "corrupt", "truncated", "pages", "password", "size"],
)
def test_invalid_pdf(data):
    with pytest.raises(HTTPException):
        storage.analyse(data, Settings())


@pytest.mark.parametrize(
    "name",
    [
        "a.exe",
        "..%2Fnote.pdf",
        "NUL.pdf",
        "C:%5Cnote.pdf",
        "%00.pdf",
        "/a.pdf",
        "a.pdf.exe",
        "",
        "fake%0D.pdf",
    ],
)
def test_unsafe_name(name):
    with pytest.raises(HTTPException):
        storage.filename(name)


def test_timeout(monkeypatch):
    def slow(*args, **kwargs):
        raise subprocess.TimeoutExpired("probe", 1)

    monkeypatch.setattr(storage.subprocess, "run", slow)
    with pytest.raises(HTTPException, match="too long"):
        storage.analyse(SAMPLE, Settings())


@pytest.mark.anyio
async def test_upload_limits(user, app, sessions):
    assert (await upload(user, b"")).status_code == 422
    assert (await upload(user, mime="text/plain")).status_code == 415
    assert (await upload(user, name="")).status_code == 422
    assert (await upload(user, csrf=False)).status_code == 403
    assert (await upload(user, b"x" * (5 * 1024 * 1024 + 1))).status_code == 413

    async def chunks():
        for _ in range(6):
            yield b"x" * 1024 * 1024

    assert (await upload(user, chunks())).status_code == 413

    async def interrupted():
        yield b"%PDF-"
        raise OSError("interrupted")

    assert (await upload(user, interrupted())).status_code >= 400
    assert not app.state.storage.root.exists()
    assert app.state.slots.acquire(False) and app.state.slots.acquire(False)
    assert (await upload(user)).status_code == 429
    app.state.slots.release()
    app.state.slots.release()
    app.state.storage.budget = 1
    assert (await upload(user)).status_code == 507
    with sessions() as db:
        assert not db.scalar(select(UploadDraft))


@pytest.mark.anyio
async def test_drafts(user, sessions, app):
    for _ in range(3):
        prefs = await prepare(user)
    assert (await upload(user)).status_code == 409
    path = CU + "drafts/" + prefs["draft_id"]
    result = (await user.get(path)).json()
    assert result["source_page_count"] == 3 and result["file_size_bytes"] == len(SAMPLE)
    assert "storage_key" not in result
    with sessions() as db:
        assert not db.scalar(select(PrintJob))
        key = db.scalar(
            select(UploadDraft.storage_key).where(UploadDraft.draft_id == prefs["draft_id"])
        )
    assert (await user.get("/runtime/uploads/" + key)).status_code == 404
    assert (await user.delete(path)).status_code == 403
    csrf = (await user.get(CU + "csrf")).json()["csrf"]
    assert (await user.delete(path, headers={"X-CSRF-Token": csrf})).status_code == 204
    assert not app.state.storage.path(key).exists()
    assert (await user.get(path)).status_code == 404


@pytest.mark.anyio
async def test_quote_rules(user, app):
    prefs = await prepare(user)
    for invalid in (
        {"copies": 0},
        {"copies": 6},
        {"copies": True},
        {"copies": 1.5},
        {"total_amount_paise": 1},
        {"pages": "0"},
        {"ticket_id": 2},
        {"print_mode": "bad"},
    ):
        assert (await post(user, CU + "quotes", prefs | invalid)).status_code == 422
    first = await review(user, prefs)
    latest = await review(user, prefs | {"pages": "3,1-3,2"})
    assert (await post(user, CU + "orders", first)).status_code == 409
    assert (await post(user, CU + "orders", latest | {"copies": 1})).status_code == 422
    from backend.app.models import BusinessPreferences

    with app.state.sessions.begin() as db:
        db.get(BusinessPreferences, 1).mono_paise = 201
    assert (await post(user, CU + "orders", latest)).status_code == 409


@pytest.mark.anyio
async def test_concurrent_confirm(user, sessions, app):
    body = await review(user, await prepare(user))
    results = await asyncio.gather(*(post(user, CU + "orders", body) for _ in range(2)))
    assert [r.status_code for r in results] == [200, 200]
    assert results[0].json() == results[1].json()
    record = results[0].json()
    assert record["status"] == "PENDING" and record["total_amount_paise"] == 1200
    assert record["selected_pages"] == [1, 2, 3]
    from backend.app.models import BusinessPreferences

    with app.state.sessions.begin() as db:
        db.get(BusinessPreferences, 1).mono_paise = 700
    assert (await post(user, CU + "orders", body)).json() == record
    with sessions() as db:
        for model in (PrintJob, Document, PricingSnapshot, JobEvent):
            assert db.scalar(select(func.count(model.id))) == 1
        job = db.scalar(select(PrintJob))
        assert job.page_selection == "1,2,3"
        assert job.ticket_id == db.scalar(select(UploadDraft.ticket_id))
        assert job.documents[0].storage_key == db.scalar(select(UploadDraft.storage_key))


@pytest.mark.anyio
async def test_rollback(user, sessions):
    body = await review(user, await prepare(user))
    with sessions.begin() as db:
        db.execute(
            text("""CREATE TRIGGER fail_input BEFORE INSERT ON documents
                        BEGIN SELECT RAISE(ABORT,'private failure'); END""")
        )
    result = await post(user, CU + "orders", body)
    assert result.status_code == 503 and "private failure" not in result.text
    with sessions.begin() as db:
        assert not db.scalar(select(PrintJob))
        assert not db.scalar(select(UploadDraft)).consumed_at
        db.execute(text("DROP TRIGGER fail_input"))
    assert (await post(user, CU + "orders", body)).status_code == 200


@pytest.mark.anyio
async def test_isolation(user, app, code):
    prefs = await prepare(user)
    body = await review(user, prefs)
    async with browser(app) as other:
        assert (await upload(other)).status_code == 401
        assert (await post(other, CU + "join", code)).status_code == 200
        assert (await other.get(CU + "drafts/" + prefs["draft_id"])).status_code == 404
        assert (await post(other, CU + "quotes", prefs)).status_code == 404
        assert (await post(other, CU + "orders", body)).status_code == 404
        job = (await post(user, CU + "orders", body)).json()["order_id"]
        route = f"orders/{job}"
        assert (await other.get(CU + route)).status_code == 404
        assert (await post(other, CU + route + "/cancel")).status_code == 404
        assert (await post(other, OP + route + "/approve")).status_code == 401
        assert (await post(other, CU + route + "/approve")).status_code == 404
        assert (await other.get(CU + "orders")).json()["total"] == 0
    async with browser(app, "192.168.1.33") as remote:
        assert (await remote.get(OP + "orders")).status_code == 403


@pytest.mark.anyio
async def test_approval(user, app, sessions):
    job = await confirmed(user)
    route = f"orders/{job}"
    assert (await user.get(OP + "orders?status=PENDING")).json()["pending"] == 1
    assert (await post(user, OP + route + "/approve")).json()["status"] == "QUEUED"
    assert (await post(user, OP + route + "/approve")).status_code == 409
    assert (await post(user, CU + route + "/cancel")).status_code == 409
    assert (await user.get(CU + route)).json()["status"] == "QUEUED"
    assert (await user.get(OP + "orders?limit=1&page=2")).json()["items"] == []
    with sessions.begin() as db:
        row = db.scalar(select(CustomerSession))
        row.created_at = utcnow() - timedelta(hours=1)
        row.expires_at = utcnow() - timedelta(seconds=1)
    assert (await user.get(CU + route)).status_code == 401
    assert (await upload(user)).status_code == 401
    cleanup(app.state)
    assert (await user.get(OP + route)).json()["status"] == "QUEUED"
    assert (await post(user, OP + route + "/cancel")).json()["status"] == "CANCELLED"


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["draft", "quote", "missing", "changed"])
async def test_unavailable(user, app, sessions, kind):
    body = await review(user, await prepare(user))
    with sessions.begin() as db:
        draft = db.scalar(select(UploadDraft))
        assert draft.quote_expires_at <= draft.expires_at
        if kind in ("draft", "quote"):
            draft.quote_expires_at = utcnow() - timedelta(minutes=1)
            if kind == "draft":
                draft.created_at = utcnow() - timedelta(hours=1)
                draft.expires_at = draft.quote_expires_at
        else:
            path = app.state.storage.path(draft.storage_key)
            if kind == "missing":
                path.unlink()
            else:
                path.write_bytes(b"x" * len(SAMPLE))
    result = await post(user, CU + "orders", body)
    assert result.status_code == (410 if kind in ("draft", "quote") else 409)


@pytest.mark.anyio
async def test_cleanup_restart(user, app, sessions, monkeypatch):
    key = await confirmed(user)
    await prepare(user)
    store = app.state.storage
    with pytest.raises(ValueError):
        store.path("../outside")
    with sessions.begin() as db:
        draft = db.scalar(select(UploadDraft).where(UploadDraft.consumed_at.is_(None)))
        draft.created_at = utcnow() - timedelta(hours=1)
        draft.expires_at = utcnow() - timedelta(seconds=1)
        expired = store.path(draft.storage_key)
        path = store.path(db.scalar(select(Document.storage_key)))
    assert (await post(user, CU + f"orders/{key}/cancel")).json()["status"] == "CANCELLED"
    orphan = store.path(uuid4().hex, "temp")
    orphan.write_bytes(b"temp")
    with monkeypatch.context() as ctx:
        original = Path.unlink

        def fail(self, *args, **kwargs):
            if self == path:
                raise PermissionError
            return original(self, *args, **kwargs)

        ctx.setattr(Path, "unlink", fail)
        cleanup(app.state)
    assert not orphan.exists() and not expired.exists() and path.exists()
    from backend.app.main import create_app

    restart = create_app(app.state.settings)
    async with restart.router.lifespan_context(restart):
        assert not path.exists()
    cleanup(app.state)
    with sessions() as db:
        assert db.scalar(select(Document.deleted_at))
        assert db.scalar(select(JobEvent).order_by(JobEvent.id.desc())).actor_type == "customer"
        assert db.scalar(select(PricingSnapshot.total_amount_paise)) == 1200


@pytest.mark.anyio
@pytest.mark.parametrize("state", ["PENDING", "QUEUED", "PROCESSING"])
async def test_retention(user, sessions, app, state):
    key = await confirmed(user)
    if state != "PENDING":
        await post(user, OP + f"orders/{key}/approve")
    if state == "PROCESSING":
        claim(sessions, key)
    with sessions.begin() as db:
        job = db.get(PrintJob, key)
        job.created_at = utcnow() - timedelta(days=2)
        job.expires_at = utcnow() - timedelta(seconds=1)
        path = app.state.storage.path(job.documents[0].storage_key)
    cleanup(app.state)
    with sessions() as db:
        assert db.get(PrintJob, key).status == (
            Status.PROCESSING if state == "PROCESSING" else Status.EXPIRED
        )
        assert path.exists() == (state == "PROCESSING")


def test_upgrade_0002(config):
    command.upgrade(config, "0002")
    engine = database_engine(config.attributes["database_path"])
    sessions = sessionmaker(engine)
    with sessions.begin() as db:
        db.add(Operator(id=1, desk_id=1, username="sample", password_hash="fixture"))
        db.add(DeskQR(desk_id=1, digest="a" * 64, expires_at=utcnow() + timedelta(hours=1)))
    engine.dispose()
    for revision in ("head", "0002", "head"):
        if revision == "head":
            command.upgrade(config, revision)
        else:
            command.downgrade(config, revision)
        with sessions() as db:
            assert schema_ready(db) == (revision == "head")
            assert db.get(Operator, 1).username == "sample"
            assert db.scalar(select(DeskQR.digest)) == "a" * 64
        engine.dispose()


@pytest.mark.anyio
async def test_file_publication_rollback(user, app, sessions):
    from sqlalchemy import event
    from sqlalchemy.exc import OperationalError

    files = app.state.storage.root

    def fail(conn):
        assert list((files / "uploads").iterdir())
        raise OperationalError("injected", {}, RuntimeError())

    engine = app.state.sessions.kw["bind"]
    event.listen(engine, "commit", fail)
    try:
        assert (await upload(user)).status_code == 503
    finally:
        event.remove(engine, "commit", fail)
    assert not list((files / "uploads").iterdir())
    with sessions() as db:
        assert db.scalar(select(UploadDraft)) is None


@pytest.mark.anyio
async def test_failed_publish(user, app, monkeypatch):
    def fail(*args):
        raise OSError("private storage fault")

    monkeypatch.setattr(Path, "replace", fail)
    result = await upload(user)
    assert result.status_code == 503 and "private storage fault" not in result.text
    assert not list((app.state.storage.root / "temp").iterdir())


@pytest.mark.anyio
async def test_foreign_delete_and_forged_order(user, app, code):
    prefs = await prepare(user)
    body = await review(user, prefs)
    async with browser(app) as other:
        await post(other, CU + "join", code)
        csrf = (await other.get(CU + "csrf")).json()["csrf"]
        result = await other.delete(
            CU + "drafts/" + body["draft_id"], headers={"X-CSRF-Token": csrf}
        )
        assert result.status_code == 404
    for field in ("ticket_id", "total_amount_paise", "status", "priority", "source_page_count"):
        assert (await post(user, CU + "orders", body | {field: 1})).status_code == 422
    assert (await user.get(CU + "orders")).json()["total"] == 0


@pytest.mark.anyio
async def test_live_queue_survives_cleanup(user, app, sessions):
    key = await confirmed(user)
    assert (await post(user, OP + f"orders/{key}/approve")).status_code == 200
    cleanup(app.state)
    with sessions() as db:
        job = db.get(PrintJob, key)
        assert job.status == Status.QUEUED
        assert app.state.storage.path(job.documents[0].storage_key).is_file()
        assert job.expires_at == job.documents[0].expires_at
