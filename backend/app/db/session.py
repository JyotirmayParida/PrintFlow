from pathlib import Path

from fastapi import Request
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session


def database_engine(path: Path):
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"timeout": 5, "check_same_thread": False},
        hide_parameters=True,
    )

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=5000")

    return engine


def get_session(request: Request):
    with request.app.state.sessions() as session:
        yield session


def schema_ready(session: Session) -> bool:
    from sqlalchemy import select, text

    from ..models import Base

    if session.scalar(text("SELECT version_num FROM alembic_version")) != "0006":
        return False
    for table in Base.metadata.sorted_tables:
        session.execute(select(table).limit(0)).close()
    return session.scalar(text("SELECT id FROM scheduler WHERE id=1")) == 1
