"""One database-reserved printer. The child has no storage or publication role."""

import hashlib
import json
import logging
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Event
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from ..db.base import utcnow
from ..models import Document, PrintJob
from ..models import Status as S
from ..models.draft import UploadDraft
from .job_service import change_job, write
from .pricing import parse_pages

log = logging.getLogger("printflow")
PERMANENT = {"invalid_input", "invalid_order", "unsupported_pdf"}


class Failure(Exception):
    pass


def busy(db):
    return db.scalar(select(PrintJob.id).where(PrintJob.status == S.PROCESSING))


def validated_input(job, draft):
    doc = next((d for d in job.documents if d.document_type == "input"), None)
    if not (
        draft
        and doc
        and draft.ticket_id == job.ticket_id
        and draft.confirmed_job_id == job.id
        and draft.storage_key == doc.storage_key
        and doc.deleted_at is None
        and doc.page_count == draft.source_page_count == job.source_page_count
        and 0 < doc.file_size_bytes == draft.file_size_bytes <= 32 * 1024 * 1024
        and doc.expires_at > utcnow()
    ):
        raise Failure("invalid_input")
    try:
        pages = parse_pages(job.page_selection or "", job.source_page_count)
    except HTTPException as exc:
        raise Failure("invalid_order") from exc
    price = job.pricing
    if not (
        ",".join(map(str, pages)) == job.page_selection
        and price
        and len(pages) == job.selected_page_count == price.billable_pages
        and price.copies == job.copies
        and price.currency == "INR"
        and price.total_amount_paise == len(pages) * job.copies * price.unit_price_paise
    ):
        raise Failure("invalid_order")
    return doc, pages


def inputs(state, job, draft):
    doc, pages = validated_input(job, draft)
    try:
        with state.storage.path(doc.storage_key).open("rb") as f:
            source = f.read(doc.file_size_bytes + 1)
    except (ValueError, FileNotFoundError) as exc:
        raise Failure("invalid_input") from exc
    if (
        len(source) != doc.file_size_bytes
        or hashlib.sha256(source).hexdigest() != draft.checksum
    ):
        raise Failure("invalid_input")
    s = state.settings
    if len(pages) * job.copies > s.output_pages:
        raise Failure("resource_limit")
    return source, dict(
        pages=pages,
        copies=job.copies,
        source=job.source_page_count,
        mode=job.print_mode,
        dpi=s.render_dpi,
        limit=s.output_bytes,
    )


def retryable(state, job, draft):
    if (
        job.status != S.FAILED
        or job.retry_count >= 3
        or job.failure_reason in PERMANENT
        or job.expires_at <= utcnow()
    ):
        return False
    try:
        inputs(state, job, draft)
        return True
    except (OSError, Failure):
        return False


def guard_process(process, mb):
    import win32job

    # Only the supervisor owns this handle. Exit kills even a stuck parser.
    guard = win32job.CreateJobObject(None, uuid4().hex)
    kind = win32job.JobObjectExtendedLimitInformation
    info = win32job.QueryInformationJobObject(guard, kind)
    info["BasicLimitInformation"]["LimitFlags"] = (
        win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        | win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
        | win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
    )
    info["BasicLimitInformation"]["ActiveProcessLimit"] = 1
    info["ProcessMemoryLimit"] = mb * 1024 * 1024
    win32job.SetInformationJobObject(guard, kind, info)
    win32job.AssignProcessToJobObject(guard, int(process._handle))
    return guard


def execute(settings, source, plan):
    command = [
        sys._base_executable,
        "-I",
        str(Path(__file__).with_name("rendering.py")),
        str(Path(sys.prefix) / "Lib" / "site-packages"),
    ]
    with subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as child:
        guard = None
        try:
            guard = guard_process(child, settings.render_memory_mb)
            result, _ = child.communicate(
                json.dumps(plan).encode() + b"\n" + source, timeout=settings.render_seconds
            )
        except subprocess.TimeoutExpired as exc:
            raise Failure("timeout") from exc
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()
            if guard:
                guard.Close()
        if child.returncode:
            raise Failure(
                {3: "resource_limit", 4: "unsupported_pdf"}.get(child.returncode, "worker_exit")
            )
    digest, data = result[:32], result[32:]
    if not (
        data.startswith(b"%PDF-")
        and data.rstrip().endswith(b"%%EOF")
        and len(data) <= plan["limit"]
        and hashlib.sha256(data).digest() == digest
    ):
        raise Failure("invalid_output")
    return data


def owned(db, order_id, token):
    job = db.get(PrintJob, order_id)
    if (
        job
        and job.status == S.PROCESSING
        and job.attempt == token
        and job.worker_pid == os.getpid()
    ):
        return job
    return None


def finish(state, order_id, token, version, data):
    key = uuid4().hex
    published = False
    try:
        with write(state.sessions) as db:
            job = owned(db, order_id, token)
            if not job or job.version != version:
                raise Failure("claim_changed")
            state.storage.save(key, data, "outputs")
            published = True
            digest = hashlib.sha256(data).hexdigest()
            with state.storage.path(key, "outputs").open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    raise Failure("invalid_output")
            change_job(job, S.READY)
            job.expires_at = job.completed_at + timedelta(seconds=state.settings.output_seconds)
            job.documents.append(
                Document(
                    document_type="output",
                    storage_key=key,
                    file_size_bytes=len(data),
                    page_count=job.selected_page_count * job.copies,
                    checksum=digest,
                    expires_at=job.expires_at,
                )
            )
    except Exception:
        if published:
            state.storage.remove(key, "outputs")
        raise


def fail(state, order_id, token, reason):
    log.warning(json.dumps({"event": "render_failed", "category": reason}))
    with write(state.sessions) as db:
        job = owned(db, order_id, token)
        if job:
            change_job(job, S.FAILED, failure=reason)


class Printer:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pdf")
        self.closed = Event()

    def close(self):
        self.closed.set()
        self.pool.shutdown(wait=True)

    def launch(self, state, order_id, token):
        try:
            future = self.pool.submit(self.run, state, order_id, token)
            future.add_done_callback(lambda _: state.dispatcher.wake.set())
        except RuntimeError as exc:
            fail(state, order_id, token, "worker_exit")
            state.dispatcher.wake.set()
            raise HTTPException(503, "Printer unavailable") from exc

    def run(self, state, order_id, token):
        try:
            with state.sessions() as db:
                job = owned(db, order_id, token)
                if not job:
                    return
                version = job.version
                draft = db.scalar(
                    select(UploadDraft).where(UploadDraft.confirmed_job_id == job.id)
                )
                source, plan = inputs(state, job, draft)
            data = execute(state.settings, source, plan)
            finish(state, order_id, token, version, data)
            return
        except Failure as exc:
            reason = exc.args[0]
        except (HTTPException, OSError):
            reason = "storage"
        except Exception:
            reason = "worker_error"
        try:
            fail(state, order_id, token, reason)
        except Exception:
            # A failed terminal write must never trigger another render.
            log.error('{"event":"printer_state_write_failed"}')
            fail(state, order_id, token, reason)
