import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ..db.base import utcnow
from ..models import Document, PrintJob, Status
from ..models.draft import UploadDraft as Draft
from .job_service import change_job, write


def cleanup(state):
    storage = state.storage
    now = utcnow()
    # Commit eligibility before unlinking. No action can revive terminal orders.
    with write(state.sessions) as db:
        for job in db.scalars(
            select(PrintJob).where(
                PrintJob.expires_at <= now,
                PrintJob.status.in_(
                    [Status.PENDING, Status.QUEUED, Status.FAILED, Status.READY]
                ),
            )
        ):
            change_job(job, Status.EXPIRED)
        for draft in db.scalars(
            select(Draft).where(Draft.consumed_at.is_(None), Draft.expires_at <= now)
        ):
            db.delete(draft)
    # Upload publication takes the same writer reservation as reconciliation.
    with write(state.sessions) as db:
        for doc in db.scalars(
            select(Document)
            .join(PrintJob)
            .where(
                Document.deleted_at.is_(None),
                PrintJob.status.in_([Status.EXPIRED, Status.CANCELLED])
                | ((PrintJob.status == Status.READY) & (Document.document_type == "input")),
            )
        ):
            if storage.remove(
                doc.storage_key, "outputs" if doc.document_type == "output" else "uploads"
            ):
                doc.deleted_at = now
                draft = db.scalar(select(Draft).where(Draft.confirmed_job_id == doc.job_id))
                if draft:
                    draft.display_name = "Removed document"
        keep = set(db.scalars(select(Draft.storage_key).where(Draft.consumed_at.is_(None))))
        keep.update(
            db.scalars(select(Document.storage_key).where(Document.deleted_at.is_(None)))
        )
        for area in ("uploads", "temp", "outputs"):
            folder = storage.root / area
            if folder.is_dir() and folder.resolve() == folder:
                for path in folder.iterdir():
                    if area == "temp" or path.name not in keep:
                        storage.remove(path.name, area)


async def periodic(state):
    while True:
        await asyncio.sleep(state.settings.cleanup_seconds)
        try:
            await asyncio.to_thread(cleanup, state)
        except (SQLAlchemyError, OSError):
            logging.getLogger("printflow").warning('{"event":"cleanup_retry"}')
