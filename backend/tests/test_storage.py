from datetime import UTC, timedelta, timezone

import pytest
from alembic import command
from alembic.runtime.migration import MigrationContext
from pydantic import ValidationError
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.db.base import utcnow
from backend.app.db.session import database_engine, schema_ready
from backend.app.main import create_app
from backend.app.models import (
    CustomerTicket,
    Document,
    PricingSnapshot,
    PrintDesk,
    PrintJob,
)
from backend.app.schemas.print_job import JobInput
from backend.tests.test_api import client_for


def test_migration_cycle(config):
    path = config.attributes["database_path"]
    assert not path.exists()
    command.upgrade(config, "head")
    command.check(config)
    engine = database_engine(path)
    with engine.connect() as conn:
        assert MigrationContext.configure(conn).get_current_revision() == "0006"
        assert conn.scalar(text("PRAGMA journal_mode")) == "wal"
    engine.dispose()
    command.downgrade(config, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    engine.dispose()
    command.upgrade(config, "head")
    with Session(engine) as db:
        assert schema_ready(db)
    engine.dispose()


def test_persistence(sessions, job_id, config, order):
    local = utcnow().astimezone(timezone(timedelta(hours=5, minutes=30)))
    with sessions.begin() as db:
        db.add(
            Document(
                job_id=job_id,
                document_type="input",
                storage_key="a" * 32,
                page_count=4,
                file_size_bytes=123,
                created_at=local,
                expires_at=order.expires_at,
            )
        )
    sessions.kw["bind"].dispose()
    command.upgrade(config, "head")
    command.check(config)
    engine = database_engine(config.attributes["database_path"])
    with Session(engine) as db:
        job = db.get(PrintJob, job_id)
        assert job.ticket.desk.name == "PrintFlow"
        assert job.ticket.ticket_number == "A-001"
        assert job.pricing.total_amount_paise == 750
        assert job.documents[0].created_at == local
        assert job.documents[0].created_at.tzinfo is UTC
        assert len(job.events) == 1
    engine.dispose()


def test_fk_and_timeout(sessions):
    with sessions() as first, sessions() as second:
        for db in (first, second):
            assert db.scalar(text("PRAGMA foreign_keys")) == 1
            assert db.scalar(text("PRAGMA busy_timeout")) == 5000
    with pytest.raises(IntegrityError), sessions.begin() as db:
        db.add(PrintDesk(name="second", is_active=False))
        db.flush()
        db.add(
            CustomerTicket(
                desk_id=999, ticket_number="T", expires_at=utcnow() + timedelta(days=1)
            )
        )
    with sessions() as db:
        assert db.scalar(select(PrintDesk).where(PrintDesk.name == "second")) is None


def test_unique_desk_ticket_snapshot(sessions, job_id, order):
    for record in [
        PrintDesk(name="second"),
        CustomerTicket(desk_id=1, ticket_number="A-001", expires_at=order.expires_at),
        PricingSnapshot(
            job_id=job_id,
            unit_price_paise=125,
            billable_pages=3,
            copies=2,
            total_amount_paise=750,
        ),
    ]:
        with pytest.raises(IntegrityError), sessions.begin() as db:
            db.add(record)


@pytest.mark.parametrize(
    "assignment",
    [
        "copies=0",
        "copies=6",
        "copies=1.5",
        "source_page_count=21",
        "source_page_count=0",
        "selected_page_count=5",
        "selected_page_count=0",
        "status='OTHER'",
        "print_mode='other'",
        "retry_count=-1",
        "priority=-1",
        "ticket_id=999",
        "status='PROCESSING'",
    ],
)
def test_database_checks(sessions, job_id, assignment):
    with pytest.raises(IntegrityError), sessions.begin() as db:
        db.execute(text("UPDATE print_jobs SET " + assignment))


@pytest.mark.parametrize(
    "values",
    [
        {"job_id": 999},
        {"document_type": "other"},
        {"storage_key": "../private"},
        {"page_count": 21},
        {"file_size_bytes": -1},
    ],
)
def test_invalid_document(sessions, job_id, order, values):
    data = dict(
        job_id=job_id,
        document_type="input",
        storage_key="a" * 32,
        page_count=4,
        file_size_bytes=123,
        expires_at=order.expires_at,
    )
    with pytest.raises(IntegrityError), sessions.begin() as db:
        db.add(Document(**(data | values)))


@pytest.mark.parametrize(
    "values",
    [
        {"copies": 6},
        {"source_page_count": 21},
        {"selected_page_count": 5},
        {"unit_price_paise": -1},
        {"unit_price_paise": 1.5},
        {"copies": True},
    ],
)
def test_input_validation(order, values):
    with pytest.raises(ValidationError):
        JobInput.model_validate(order.model_dump() | values)


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM job_events",
        "UPDATE job_events SET actor_type='changed'",
        "DELETE FROM pricing_snapshots",
        "UPDATE pricing_snapshots SET unit_price_paise=0,total_amount_paise=0",
    ],
)
def test_history_protected(sessions, job_id, query):
    with pytest.raises(IntegrityError, match="immutable record"), sessions.begin() as db:
        db.execute(text(query))


def test_negative_price_and_missing_price(sessions, order):
    with sessions.begin() as db:
        job = PrintJob(**order.model_dump(exclude={"unit_price_paise"}))
        db.add(job)
        db.flush()
        key = job.id
    with pytest.raises(IntegrityError), sessions.begin() as db:
        db.add(
            PricingSnapshot(
                job_id=key,
                unit_price_paise=-2,
                billable_pages=3,
                copies=2,
                total_amount_paise=-12,
            )
        )
    with pytest.raises(IntegrityError, match="snapshot"), sessions.begin() as db:
        db.execute(text("UPDATE print_jobs SET status='QUEUED'"))


def test_no_naive_timestamps(sessions, job_id):
    with pytest.raises(StatementError, match="aware timestamp"), sessions.begin() as db:
        db.get(PrintJob, job_id).expires_at = utcnow().replace(tzinfo=None)


@pytest.mark.anyio
@pytest.mark.parametrize("state", ["missing", "unmigrated", "corrupt", "incomplete", "ready"])
async def test_readiness(config, state):
    path = config.attributes["database_path"]
    if state == "corrupt":
        path.write_bytes(b"invalid database" * 100)
    if state == "unmigrated":
        path.touch()
    if state in ("ready", "incomplete"):
        command.upgrade(config, "head")
    if state == "incomplete":
        engine = database_engine(path)
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE documents")
        engine.dispose()
    app = create_app(Settings(environment="test", database_path=path))
    async with app.router.lifespan_context(app), client_for(app) as client:
        result = await client.get("/api/v1/ready")
        if state == "ready":
            assert result.status_code == 200
            assert result.json() == {"status": "ready", "database": "connected"}
        else:
            assert result.status_code == 503
            assert result.json() == {"status": "unavailable", "database": "unavailable"}
        assert (await client.get("/api/v1/health")).status_code == 200
        assert (await client.get("/api/v1/jobs")).status_code == 404
    if state == "missing":
        assert not path.exists()


@pytest.mark.parametrize("directory", ["frontend/public", "frontend/dist", "reference"])
def test_private_database(directory):
    with pytest.raises(ValidationError):
        Settings(database_path=directory + "/orders.db")
