from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Record, utcnow


class Operator(Record):
    __tablename__ = "operators"
    __table_args__ = (CheckConstraint("id=1"),)
    desk_id: Mapped[int] = mapped_column(ForeignKey("print_desks.id"))
    username: Mapped[str]
    password_hash: Mapped[str]
    is_active: Mapped[bool] = mapped_column(Boolean(create_constraint=True), default=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    last_login_at: Mapped[datetime | None]


class Credential(Record):
    __abstract__ = True
    digest: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(index=True)
    revoked_at: Mapped[datetime | None]


def checks():
    return CheckConstraint("length(digest)=64"), CheckConstraint("expires_at>created_at")


class OperatorSession(Credential):
    __tablename__ = "operator_sessions"
    __table_args__ = checks()
    operator_id: Mapped[int] = mapped_column(ForeignKey("operators.id"), index=True)
    last_activity_at: Mapped[datetime] = mapped_column(default=utcnow)


class DeskQR(Credential):
    __tablename__ = "desk_qrs"
    __table_args__ = (
        *checks(),
        Index("current_qr", "desk_id", unique=True, sqlite_where=text("revoked_at IS NULL")),
    )
    desk_id: Mapped[int] = mapped_column(ForeignKey("print_desks.id"))


class CustomerSession(Credential):
    __tablename__ = "customer_sessions"
    __table_args__ = checks()
    ticket_id: Mapped[int] = mapped_column(ForeignKey("customer_tickets.id"), unique=True)
    join_digest: Mapped[str] = mapped_column(unique=True)
