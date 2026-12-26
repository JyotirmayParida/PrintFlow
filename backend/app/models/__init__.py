from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, Enum, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base as Base
from ..db.base import Record, utcnow
from . import access as access
from . import draft as draft


class Status(StrEnum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


def status_type():
    return Enum(Status, native_enum=False, create_constraint=True, name="job_status")


class PrintDesk(Record):
    __tablename__ = "print_desks"
    __table_args__ = (
        Index("one_active_desk", "is_active", unique=True, sqlite_where=text("is_active = 1")),
        CheckConstraint("length(trim(name)) > 0"),
    )
    name: Mapped[str]
    is_active: Mapped[bool] = mapped_column(Boolean(create_constraint=True), default=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    tickets: Mapped[list[CustomerTicket]] = relationship(back_populates="desk")


class CustomerTicket(Record):
    __tablename__ = "customer_tickets"
    __table_args__ = (
        CheckConstraint("expires_at > created_at"),
        CheckConstraint("length(trim(ticket_number)) BETWEEN 1 AND 32"),
    )
    desk_id: Mapped[int] = mapped_column(ForeignKey("print_desks.id"), index=True)
    ticket_number: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    desk: Mapped[PrintDesk] = relationship(back_populates="tickets")
    jobs: Mapped[list[PrintJob]] = relationship(back_populates="ticket")


class PrintJob(Record):
    __tablename__ = "print_jobs"
    __table_args__ = (
        CheckConstraint("print_mode IN ('mono','colour')"),
        CheckConstraint("typeof(copies)='integer' AND copies BETWEEN 1 AND 5"),
        CheckConstraint(
            "typeof(source_page_count)='integer' AND source_page_count BETWEEN 1 AND 20"
        ),
        CheckConstraint(
            "typeof(selected_page_count)='integer' AND "
            "selected_page_count BETWEEN 1 AND source_page_count"
        ),
        CheckConstraint("typeof(priority)='integer' AND priority >= 0"),
        CheckConstraint("typeof(retry_count)='integer' AND retry_count BETWEEN 0 AND 3"),
        CheckConstraint("expires_at > created_at"),
        CheckConstraint("(status='PROCESSING') = (worker_pid IS NOT NULL)"),
        CheckConstraint(
            "worker_pid IS NULL OR (typeof(worker_pid)='integer' AND worker_pid > 0)"
        ),
        Index("jobs_queue", "status", "approved_at"),
    )
    ticket_id: Mapped[int] = mapped_column(ForeignKey("customer_tickets.id"), index=True)
    status: Mapped[Status] = mapped_column(status_type(), default=Status.PENDING)
    print_mode: Mapped[str]
    source_page_count: Mapped[int]
    selected_page_count: Mapped[int]
    page_selection: Mapped[str | None]
    copies: Mapped[int]
    priority: Mapped[int] = mapped_column(default=1)
    approved_at: Mapped[datetime | None]
    processing_started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    expires_at: Mapped[datetime] = mapped_column(index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    retry_count: Mapped[int] = mapped_column(default=0)
    failure_reason: Mapped[str | None]
    attempt: Mapped[str | None]
    worker_pid: Mapped[int | None]
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}
    ticket: Mapped[CustomerTicket] = relationship(back_populates="jobs")
    documents: Mapped[list[Document]] = relationship(back_populates="job")
    pricing: Mapped[PricingSnapshot | None] = relationship(back_populates="job")
    events: Mapped[list[JobEvent]] = relationship(back_populates="job", order_by="JobEvent.id")


class Document(Record):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("job_id", "document_type"),
        CheckConstraint("document_type IN ('input','output')"),
        CheckConstraint("typeof(file_size_bytes)='integer' AND file_size_bytes >= 0"),
        CheckConstraint("typeof(page_count)='integer' AND page_count BETWEEN 1 AND 100"),
        CheckConstraint("document_type != 'input' OR page_count <= 20"),
        CheckConstraint("length(storage_key)=32 AND storage_key NOT GLOB '*[^0-9a-f]*'"),
        CheckConstraint("expires_at > created_at"),
    )
    job_id: Mapped[int] = mapped_column(ForeignKey("print_jobs.id"))
    document_type: Mapped[str]
    storage_key: Mapped[str] = mapped_column(unique=True)
    file_size_bytes: Mapped[int]
    checksum: Mapped[str | None]
    mime_type: Mapped[str] = mapped_column(default="application/pdf")
    page_count: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(index=True)
    deleted_at: Mapped[datetime | None]
    job: Mapped[PrintJob] = relationship(back_populates="documents")


class PricingSnapshot(Record):
    __tablename__ = "pricing_snapshots"
    __table_args__ = (
        CheckConstraint("typeof(unit_price_paise)='integer' AND unit_price_paise >= 0"),
        CheckConstraint("typeof(billable_pages)='integer' AND billable_pages BETWEEN 1 AND 20"),
        CheckConstraint("typeof(copies)='integer' AND copies BETWEEN 1 AND 5"),
        CheckConstraint(
            "typeof(total_amount_paise)='integer' AND "
            "total_amount_paise = unit_price_paise * billable_pages * copies"
        ),
        CheckConstraint("currency='INR'"),
    )
    job_id: Mapped[int] = mapped_column(ForeignKey("print_jobs.id"), unique=True)
    unit_price_paise: Mapped[int]
    billable_pages: Mapped[int]
    copies: Mapped[int]
    total_amount_paise: Mapped[int]
    currency: Mapped[str] = mapped_column(default="INR")
    job: Mapped[PrintJob] = relationship(back_populates="pricing")


class JobEvent(Record):
    __tablename__ = "job_events"
    __table_args__ = (Index("job_history", "job_id", "id"),)
    job_id: Mapped[int] = mapped_column(ForeignKey("print_jobs.id"))
    previous_status: Mapped[Status | None] = mapped_column(status_type())
    new_status: Mapped[Status] = mapped_column(status_type())
    event_type: Mapped[str]
    reason: Mapped[str | None]
    actor_type: Mapped[str]
    job: Mapped[PrintJob] = relationship(back_populates="events")


class Scheduler(Base):
    __tablename__ = "scheduler"
    __table_args__ = (
        CheckConstraint("id=1"),
        CheckConstraint("policy IN ('FCFS','SJF','PRIORITY','AGING')"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    policy: Mapped[str]
    automatic: Mapped[bool] = mapped_column(Boolean(create_constraint=True))


class BusinessPreferences(Base):
    """Revision zero requires an explicit operator recovery."""

    __tablename__ = "business_preferences"
    __table_args__ = (
        CheckConstraint(
            "id = 1 AND (revision = 0 OR (revision > 0 AND "
            "(mono_paise IS NOT NULL AND "
            "typeof(mono_paise)='integer' AND mono_paise BETWEEN 0 AND 10000000) AND "
            "(colour_paise IS NOT NULL AND "
            "typeof(colour_paise)='integer' AND colour_paise BETWEEN 0 AND 10000000) AND "
            "(mono_ms IS NOT NULL AND "
            "typeof(mono_ms)='integer' AND mono_ms BETWEEN 1 AND 86400000) AND "
            "(colour_ms IS NOT NULL AND "
            "typeof(colour_ms)='integer' AND colour_ms BETWEEN 1 AND 86400000) AND "
            "(setup_ms IS NOT NULL AND "
            "typeof(setup_ms)='integer' AND setup_ms BETWEEN 0 AND 86400000) AND "
            "(aging_ms IS NOT NULL AND "
            "typeof(aging_ms)='integer' AND aging_ms BETWEEN 1 AND 86400000)))"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    revision: Mapped[int]
    mono_paise: Mapped[int | None]
    colour_paise: Mapped[int | None]
    mono_ms: Mapped[int | None]
    colour_ms: Mapped[int | None]
    setup_ms: Mapped[int | None]
    aging_ms: Mapped[int | None]
