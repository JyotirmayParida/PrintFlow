from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Record


class UploadDraft(Record):
    __tablename__ = "upload_drafts"
    __table_args__ = (
        CheckConstraint("file_size_bytes>0 AND source_page_count BETWEEN 1 AND 20"),
        CheckConstraint("length(storage_key)=32 AND storage_key NOT GLOB '*[^0-9a-f]*'"),
        CheckConstraint("expires_at>created_at"),
        CheckConstraint("(consumed_at IS NULL) = (confirmed_job_id IS NULL)"),
        CheckConstraint("quote_expires_at IS NULL OR quote_expires_at<=expires_at"),
        Index("draft_owner", "ticket_id", "consumed_at", "expires_at"),
    )
    draft_id: Mapped[str] = mapped_column(unique=True, default=lambda: uuid4().hex)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("customer_tickets.id"))
    storage_key: Mapped[str] = mapped_column(unique=True)
    checksum: Mapped[str]
    display_name: Mapped[str]
    file_size_bytes: Mapped[int]
    source_page_count: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(index=True)
    quote_id: Mapped[str | None] = mapped_column(unique=True)
    quote_expires_at: Mapped[datetime | None]
    quote: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    consumed_at: Mapped[datetime | None]
    confirmed_job_id: Mapped[int | None] = mapped_column(
        ForeignKey("print_jobs.id"), unique=True
    )
