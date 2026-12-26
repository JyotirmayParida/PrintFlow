from alembic import context
from backend.app.core.config import Settings
from backend.app.db.base import UtcTime
from backend.app.db.session import database_engine
from backend.app.models import Base


def render_type(kind, obj, _):
    # Freeze the underlying SQLite representation in each revision.
    if kind == "type" and isinstance(obj, UtcTime):
        return "sa.DateTime()"
    return False


path = context.config.attributes.get("database_path") or Settings().database_path
path.parent.mkdir(parents=True, exist_ok=True)
engine = database_engine(path)
try:
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL").close()
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            render_item=render_type,
            render_as_batch=True,
            transactional_ddl=True,
        )
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        try:
            context.run_migrations()
            connection.commit()
        except Exception:
            connection.rollback()
            raise
finally:
    engine.dispose()
