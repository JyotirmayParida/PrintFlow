"""Offline recovery for the Windows account that controls the local database."""

import sys
from getpass import getpass

from sqlalchemy import update
from sqlalchemy.orm import sessionmaker

from .app.core.config import Settings
from .app.db.base import utcnow
from .app.db.session import database_engine, schema_ready
from .app.models.access import DeskQR, Operator, OperatorSession
from .app.services.access import passwords
from .app.services.job_service import write


def reset(sessions, password):
    if not 15 <= len(password) <= 256 or not password.strip():
        raise ValueError("Use 15 to 256 characters")
    with write(sessions) as db:
        if not schema_ready(db) or not (operator := db.get(Operator, 1)):
            raise ValueError("Migrate and set up the operator before using recovery")
        operator.password_hash = passwords.hash(password)
        for model in (OperatorSession, DeskQR):
            db.execute(
                update(model).where(model.revoked_at.is_(None)).values(revoked_at=utcnow())
            )


def main():
    path = Settings().database_path
    if not sys.stdin.isatty() or not path.is_file():
        sys.exit("Use an interactive local terminal with an existing database")
    password = getpass("New operator passphrase: ")
    if password != getpass("Confirm passphrase: "):
        sys.exit("Passphrases differ")
    engine = database_engine(path)
    try:
        reset(sessionmaker(engine), password)
    except ValueError as exc:
        sys.exit(str(exc))
    finally:
        engine.dispose()
    print("Password changed. Previous operator sessions and QR codes revoked.")


if __name__ == "__main__":
    main()
