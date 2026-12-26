import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from ..db.base import utcnow
from ..models import CustomerTicket, JobEvent, PricingSnapshot, PrintJob
from ..models import Status as S
from ..schemas.print_job import JobInput

TRANSITIONS = {
    S.PENDING: {S.QUEUED, S.CANCELLED, S.EXPIRED},
    S.QUEUED: {S.PROCESSING, S.CANCELLED, S.EXPIRED},
    S.PROCESSING: {S.READY, S.FAILED},
    S.READY: {S.EXPIRED},
    S.FAILED: {S.QUEUED, S.CANCELLED, S.EXPIRED},
    S.CANCELLED: set(),
    S.EXPIRED: set(),
}


class JobError(Exception):
    """Rejected job operation."""


class InvalidTransition(JobError):
    pass


class RetryLimit(InvalidTransition):
    pass


class ExpiredJob(InvalidTransition):
    pass


class JobNotFound(JobError):
    pass


@contextmanager
def write(sessions: sessionmaker) -> Iterator[Session]:
    # Acquire SQLite's writer reservation before reading any lifecycle state.
    with sessions.begin() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        yield db


def submit(sessions: sessionmaker, data: JobInput) -> int:
    with write(sessions) as db:
        ticket = db.get(CustomerTicket, data.ticket_id)
        if not ticket or not ticket.desk.is_active:
            raise JobError("Active desk and ticket required")
        if not utcnow() < data.expires_at <= ticket.expires_at:
            raise ExpiredJob("Job must expire within the ticket lifetime")
        return create_pending(db, data).id


def create_pending(db: Session, data: JobInput, selection: str | None = None) -> PrintJob:
    job = PrintJob(page_selection=selection, **data.model_dump(exclude={"unit_price_paise"}))
    job.pricing = PricingSnapshot(
        unit_price_paise=data.unit_price_paise,
        billable_pages=data.selected_page_count,
        copies=data.copies,
        total_amount_paise=data.unit_price_paise * data.selected_page_count * data.copies,
    )
    job.events.append(
        JobEvent(new_status=S.PENDING, event_type="submitted", actor_type="customer")
    )
    db.add(job)
    db.flush()
    return job


def change_job(
    job: PrintJob, target: S, *, recovery=False, actor="operator", failure="processing_failed"
):
    previous = job.status
    if target not in TRANSITIONS[previous]:
        raise InvalidTransition(f"{previous} cannot move to {target}")
    now = utcnow()
    if target in (S.QUEUED, S.PROCESSING) and now >= job.expires_at:
        raise ExpiredJob("Job deadline has passed")
    event = target.value.lower()
    reason = None
    if target == S.QUEUED:
        if previous == S.FAILED:
            if job.retry_count >= 3:
                raise RetryLimit("Three retries already used")
            event = "retried"
            job.retry_count += 1
            job.failure_reason = None
            job.processing_started_at = None
        else:
            event = "approved"
            job.approved_at = now
    elif target == S.PROCESSING:
        actor = "worker"
        job.worker_pid = os.getpid()
        job.processing_started_at = now
    elif previous == S.PROCESSING:
        if not recovery and job.worker_pid != os.getpid():
            raise InvalidTransition("Another process owns this claim")
        actor = "worker"
        job.worker_pid = None
        job.attempt = None
        if target == S.READY:
            job.completed_at = now
        else:
            if recovery:
                actor, event = "system", "recovered"
            reason = "worker_interrupted" if recovery else failure
            job.failure_reason = reason
    elif target == S.EXPIRED:
        actor = "system"
    job.status = target
    job.updated_at = now
    job.events.append(
        JobEvent(
            previous_status=previous,
            new_status=target,
            event_type=event,
            actor_type=actor,
            reason=reason,
            created_at=now,
        )
    )


def transition(sessions: sessionmaker, job_id: int, target: S, *, expected: S | None = None):
    with write(sessions) as db:
        job = db.get(PrintJob, job_id)
        if job is None:
            raise JobNotFound("Unknown job")
        if expected is not None and job.status != expected:
            raise InvalidTransition("Job state changed")
        if target == S.PROCESSING and db.scalar(
            select(PrintJob.id).where(PrintJob.status == S.PROCESSING)
        ):
            raise InvalidTransition("Printer busy")
        change_job(job, S(target))


def approve(sessions: sessionmaker, job_id: int):
    transition(sessions, job_id, S.QUEUED, expected=S.PENDING)


def retry(sessions: sessionmaker, job_id: int):
    transition(sessions, job_id, S.QUEUED, expected=S.FAILED)


def claim(sessions: sessionmaker, job_id: int):
    transition(sessions, job_id, S.PROCESSING, expected=S.QUEUED)


def _exited(pid: int) -> bool:
    """Only positive evidence of exit permits recovery. Never signal Windows workers."""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False
        return False

    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        return ctypes.get_last_error() == 87  # ERROR_INVALID_PARAMETER, no such PID
    try:
        return kernel.WaitForSingleObject(handle, 0) == 0  # WAIT_OBJECT_0
    finally:
        kernel.CloseHandle(handle)


def recover(sessions: sessionmaker) -> int:
    count = 0
    with write(sessions) as db:
        for job in db.scalars(select(PrintJob).where(PrintJob.status == S.PROCESSING)):
            if _exited(job.worker_pid) or (job.attempt and _reused(job)):
                change_job(job, S.FAILED, recovery=True)
                count += 1
    return count


def _reused(job):
    if os.name != "nt":
        return False
    import pywintypes
    import win32api
    import win32process

    try:
        handle = win32api.OpenProcess(0x1000, False, job.worker_pid)
        try:
            birth = win32process.GetProcessTimes(handle)["CreationTime"]
            return birth.timestamp() > job.processing_started_at.timestamp()
        finally:
            handle.Close()
    except pywintypes.error:
        return False
