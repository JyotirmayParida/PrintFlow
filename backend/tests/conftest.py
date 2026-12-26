from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import ROOT
from backend.app.db.base import utcnow
from backend.app.db.session import database_engine
from backend.app.models import CustomerTicket
from backend.app.schemas.print_job import JobInput
from backend.app.services.job_service import submit


@pytest.fixture
def config(tmp_path):
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.attributes["database_path"] = tmp_path / "temporary orders.db"
    return cfg


@pytest.fixture
def sessions(config):
    command.upgrade(config, "head")
    engine = database_engine(config.attributes["database_path"])
    try:
        yield sessionmaker(engine)
    finally:
        engine.dispose()


@pytest.fixture
def order(sessions):
    with sessions.begin() as db:
        ticket = CustomerTicket(
            desk_id=1, ticket_number="A-001", expires_at=utcnow() + timedelta(hours=2)
        )
        db.add(ticket)
        db.flush()
        return JobInput(
            ticket_id=ticket.id,
            print_mode="colour",
            source_page_count=4,
            selected_page_count=3,
            copies=2,
            unit_price_paise=125,
            expires_at=utcnow() + timedelta(hours=1),
        )


@pytest.fixture
def job_id(sessions, order):
    return submit(sessions, order)
