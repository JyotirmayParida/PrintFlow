import asyncio
import hashlib
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import case, func
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from ...core.access import customer_guard, operator_guard
from ...db.base import utcnow
from ...models import CustomerTicket, PrintJob, Status
from ...models.draft import UploadDraft
from ...scheduling.policy import Priority
from ...schemas.orders import (
    Accepted,
    Confirmation,
    DraftInfo,
    Order,
    OrderList,
    Preferences,
    PrinterStatus,
    PrintInfo,
    Quote,
)
from ...services import access, orders
from ...services import virtual_printer as printer
from ...services.job_service import change_job, write
from ...services.storage import filename

customer = APIRouter(
    prefix="/customer", tags=["Customer orders"], dependencies=[Depends(customer_guard)]
)
operator = APIRouter(
    prefix="/operator", tags=["Desk orders"], dependencies=[Depends(operator_guard)]
)


@customer.get("/drafts")
def drafts(request: Request):
    state = request.app.state
    s = state.settings
    with state.sessions() as db:
        ticket = orders.owner(db, request)
        rows = db.scalars(orders.active(ticket))
        return {
            "items": [DraftInfo.model_validate(d) for d in rows],
            "max_bytes": s.upload_bytes,
            "max_pages": s.max_pages,
            "max_copies": s.max_copies,
            "max_drafts": s.max_drafts,
        }


@customer.post(
    "/drafts",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def upload(request: Request) -> DraftInfo:
    state = request.app.state
    await run_in_threadpool(orders.preflight, request)
    if request.headers.get("content-type", "").lower() != "application/pdf":
        raise HTTPException(415, "Choose a PDF file")
    name = filename(request.headers.get("x-pdf-name", ""))
    limit = state.settings.upload_bytes
    size = request.headers.get("content-length", "0")
    if not size.isdecimal() or len(size) > 12 or int(size) > limit:
        raise HTTPException(413, "PDF exceeds the upload limit")
    if not state.slots.acquire(blocking=False):
        raise HTTPException(429, "Uploads busy. Try again shortly.")
    try:
        data = bytearray()
        async with asyncio.timeout(45):
            async for block in request.stream():
                if len(data) + len(block) > limit:
                    raise HTTPException(413, "PDF exceeds the upload limit")
                data.extend(block)
        if not data:
            raise HTTPException(422, "Choose a nonempty PDF")
        return await run_in_threadpool(orders.store, request, name, bytes(data))
    except (TimeoutError, ClientDisconnect) as exc:
        raise HTTPException(408, "Upload interrupted. Try again.") from exc
    finally:
        state.slots.release()


@customer.get("/drafts/{draft_id}")
def metadata(request: Request, draft_id: str) -> DraftInfo:
    with request.app.state.sessions() as db:
        return DraftInfo.model_validate(orders.draft_for(db, request, draft_id))


@customer.delete("/drafts/{draft_id}", status_code=204)
def remove(request: Request, draft_id: str):
    state = request.app.state
    with write(state.sessions) as db:
        draft = orders.draft_for(db, request, draft_id)
        key = draft.storage_key
        db.delete(draft)
    state.storage.remove(key)


@customer.post("/quotes")
def quote(request: Request, data: Preferences) -> Quote:
    with write(request.app.state.sessions) as db:
        return orders.quote(db, request, data)


@customer.post("/orders")
def confirm(request: Request, data: Confirmation) -> Order:
    with write(request.app.state.sessions) as db:
        return orders.confirm(db, request, data)


@operator.get("/orders")
@customer.get("/orders")
def listing(
    request: Request,
    status: Status | None = None,
    search: Annotated[str, Query(max_length=120)] = "",
    mode: str = "",
    day: date | None = None,
    oldest: bool = False,
    page: Annotated[int, Query(ge=1, le=1000000)] = 1,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> OrderList:
    with request.app.state.sessions() as db:
        base = orders.scoped(db, request)
        effective = case(
            (
                (
                    PrintJob.status.in_(
                        [Status.PENDING, Status.QUEUED, Status.FAILED, Status.READY]
                    )
                )
                & (PrintJob.expires_at <= utcnow()),
                Status.EXPIRED.value,
            ),
            else_=PrintJob.status,
        )
        if search:
            term = search.strip().lstrip("#")
            base = base.where(
                (CustomerTicket.ticket_number.icontains(term, autoescape=True))
                | UploadDraft.display_name.icontains(term, autoescape=True)
                | (PrintJob.id == (int(term) if term.isdecimal() and len(term) < 18 else -1))
            )
        if mode:
            base = base.where(PrintJob.print_mode == mode)
        if day:
            base = base.where(func.date(PrintJob.created_at, "localtime") == day.isoformat())
        counts = dict(
            db.execute(
                base.with_only_columns(effective, func.count()).group_by(effective)
            ).all()
        )
        if status:
            base = base.where(effective == status)
        rows = db.execute(
            base.order_by(PrintJob.id if oldest else PrintJob.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return OrderList(
            items=[present(request, *row) for row in rows],
            total=counts.get(status, 0) if status else sum(counts.values()),
            pending=counts.get(Status.PENDING, 0),
            queued=counts.get(Status.QUEUED, 0),
        )


@operator.get("/orders/{order_id}")
@customer.get("/orders/{order_id}")
def detail(request: Request, order_id: int) -> Order:
    with request.app.state.sessions() as db:
        return present(request, *orders.find(db, request, order_id))


@operator.post("/orders/{order_id}/approve")
def approve(request: Request, order_id: int) -> Order:
    with write(request.app.state.sessions) as db:
        result = orders.act(db, request, order_id, Status.QUEUED)
    request.app.state.dispatcher.wake.set()
    return result


@operator.post("/orders/{order_id}/cancel")
@customer.post("/orders/{order_id}/cancel")
def cancel(request: Request, order_id: int) -> Order:
    with write(request.app.state.sessions) as db:
        return orders.act(db, request, order_id, Status.CANCELLED)


def output_doc(job):
    return next(
        (
            d
            for d in job.documents
            if d.document_type == "output"
            and not d.deleted_at
            and d.expires_at > utcnow()
            and d.checksum
        ),
        None,
    )


def present(request, job, draft):
    item = orders.describe(job, draft)
    item.expires_at = job.expires_at
    if request.state.role == "operator":
        item.priority = Priority(job.priority).name
        if request.path_params.get("order_id"):
            item.history = [dict(action=e.event_type, at=e.created_at) for e in job.events]
    if request.state.role != "operator":
        from ...models import BusinessPreferences

        if item.status == Status.QUEUED:
            from sqlalchemy.orm import object_session

            from ...schemas.orders import QueueInfo

            if not object_session(job).get(BusinessPreferences, 1).revision:
                return item
            if not hasattr(request.state, "projection"):
                view = request.app.state.hub.projection(
                    object_session(job), request.app.state, job.ticket.desk_id
                )
                request.state.projection = {
                    row["order_id"]: QueueInfo(
                        position=row["position"],
                        ahead=row["position"] - 1,
                        projected_wait_ms=row["projected_wait_ms"],
                        active=view["active"] is not None,
                    )
                    for row in view["items"]
                }
            item.queue = request.state.projection.get(job.id)
        return item
    state = request.app.state
    if item.status == Status.FAILED:
        item.printer = PrintInfo(
            retries_left=3 - job.retry_count,
            retry=printer.retryable(state, job, draft),
            failure={
                "timeout": "Rendering timed out.",
                "invalid_input": "Original document unavailable.",
                "unsupported_pdf": "Unsupported PDF or form.",
                "storage": "Check private storage capacity.",
                "resource_limit": "Rendering limit exceeded.",
                "invalid_order": "Invalid saved preferences.",
            }.get(job.failure_reason, "Processing interrupted."),
        )
    if item.status == Status.READY:
        item.printer = PrintInfo()
        if doc := output_doc(job):
            try:
                available = (
                    state.storage.path(doc.storage_key, "outputs").stat().st_size
                    == doc.file_size_bytes
                )
            except (OSError, ValueError):
                available = False
            item.printer = PrintInfo(
                available=available,
                pages=doc.page_count,
                size=doc.file_size_bytes,
                expires_at=doc.expires_at,
            )
    return item


@operator.get("/printer/status")
def printer_status(request: Request) -> PrinterStatus:
    with request.app.state.sessions() as db:
        access.require_operator(db, request)
        current = printer.busy(db)
        return PrinterStatus(busy=current is not None, order_id=current)


@operator.post("/orders/{order_id}/print", status_code=202)
def start(request: Request, order_id: int) -> Accepted:
    return request.app.state.dispatcher.dispatch(request, order_id)


@operator.post("/orders/{order_id}/retry")
def retry(request: Request, order_id: int) -> Order:
    state = request.app.state
    with write(state.sessions) as db:
        job, draft = orders.find(db, request, order_id)
        if not printer.retryable(state, job, draft):
            raise HTTPException(409, "Retry unavailable. Check input, expiry and retry limit.")
        change_job(job, Status.QUEUED)
        result = orders.describe(job, draft)
    state.dispatcher.wake.set()
    return result


class Download(StreamingResponse):
    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.stream.close()


@operator.get(
    "/orders/{order_id}/output",
    response_class=StreamingResponse,
    responses={200: {"content": {"application/pdf": {}}}},
)
def download(request: Request, order_id: int):
    state = request.app.state
    with state.sessions() as db:
        job, _ = orders.find(db, request, order_id)
        if job.status == Status.EXPIRED or job.expires_at <= utcnow():
            raise HTTPException(410, "Order expired")
        doc = output_doc(job)
        if job.status != Status.READY or not doc:
            raise HTTPException(409, "Output unavailable")
        try:
            stream = state.storage.path(doc.storage_key, "outputs").open("rb")
        except (OSError, ValueError) as exc:
            raise HTTPException(404, "Output unavailable") from exc
        try:
            if (
                hashlib.file_digest(stream, "sha256").hexdigest() != doc.checksum
                or stream.tell() != doc.file_size_bytes
            ):
                raise HTTPException(409, "Output unavailable")
            stream.seek(0)
            response = Download(
                iter(lambda: stream.read(65536), b""),
                media_type="application/pdf",
                headers={
                    "Content-Disposition": (
                        f'attachment; filename="PrintFlow-Order-{order_id}.pdf"'
                    ),
                    "Content-Length": str(doc.file_size_bytes),
                    "Cache-Control": "private, no-store",
                },
            )
            response.stream = stream
            return response
        except Exception:
            stream.close()
            raise
