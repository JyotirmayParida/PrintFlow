import hashlib
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select

from ..db.base import utcnow
from ..models import CustomerTicket, Document, PrintJob, Status
from ..models.access import CustomerSession
from ..models.draft import UploadDraft as Draft
from ..schemas.orders import DraftInfo, Order, Preferences, Quote
from ..schemas.print_job import JobInput
from . import access
from .job_service import change_job, create_pending, write
from .preferences import current
from .pricing import price
from .storage import analyse


def owner(db, request):
    session = access.session_for(db, request, CustomerSession)
    if session:
        ticket = db.get(CustomerTicket, session.ticket_id)
        if ticket.expires_at > utcnow() and ticket.desk.is_active:
            return ticket.id
    raise HTTPException(401, "Session expired. Scan the current shop code.")


def active(ticket_id):
    return select(Draft).where(
        Draft.ticket_id == ticket_id, Draft.consumed_at.is_(None), Draft.expires_at > utcnow()
    )


def capacity(db, request):
    ticket = owner(db, request)
    count = db.scalar(select(func.count()).select_from(active(ticket).subquery()))
    if count >= request.app.state.settings.max_drafts:
        raise HTTPException(409, "Remove or confirm a draft before uploading another PDF")
    return ticket


def preflight(request):
    with request.app.state.sessions() as db:
        return capacity(db, request)


def store(request, name, data):
    state = request.app.state
    settings = state.settings
    pages = analyse(data, settings)
    key = uuid4().hex
    published = False
    try:
        with write(state.sessions) as db:
            ticket = capacity(db, request)
            draft = Draft(
                ticket_id=ticket,
                display_name=name,
                file_size_bytes=len(data),
                storage_key=key,
                checksum=hashlib.sha256(data).hexdigest(),
                source_page_count=pages,
                expires_at=utcnow() + timedelta(seconds=settings.draft_seconds),
            )
            db.add(draft)
            db.flush()
            result = DraftInfo.model_validate(draft)
            state.storage.save(key, data)
            published = True
        return result
    except Exception:
        if published:
            state.storage.remove(key)
        raise


def draft_for(db, request, draft_id, *, allow_consumed=False):
    ticket = owner(db, request)
    draft = db.scalar(
        select(Draft).where(Draft.ticket_id == ticket, Draft.draft_id == draft_id)
    )
    if not draft:
        raise HTTPException(404, "Draft not found")
    if draft.consumed_at:
        if allow_consumed:
            return draft
        raise HTTPException(409, "This draft was already confirmed")
    if draft.expires_at <= utcnow():
        raise HTTPException(410, "Draft expired. Upload again.")
    return draft


def quote(db, request, prefs):
    state = request.app.state
    draft = draft_for(db, request, prefs.draft_id)
    state.storage.verify(draft)
    calc = price(state.settings, current(db), draft.source_page_count, prefs)
    draft.quote_id = uuid4().hex
    draft.quote_expires_at = min(
        draft.expires_at, utcnow() + timedelta(seconds=state.settings.quote_seconds)
    )
    draft.quote = calc.model_dump()
    return Quote(
        **draft.quote,
        draft_id=draft.draft_id,
        quote_id=draft.quote_id,
        expires_at=draft.quote_expires_at,
    )


def describe(job, draft):
    snapshot = job.pricing
    pages = (
        [int(p) for p in job.page_selection.split(",")]
        if job.page_selection
        and len(job.page_selection) <= 160
        and all(
            p.isascii() and p.isdigit() and len(p) <= 2 for p in job.page_selection.split(",")
        )
        else list(range(1, job.selected_page_count + 1))
    )
    status = job.status
    if (
        status in (Status.PENDING, Status.QUEUED, Status.FAILED, Status.READY)
        and job.expires_at <= utcnow()
    ):
        status = Status.EXPIRED
    return Order(
        order_id=job.id,
        ticket_number=job.ticket.ticket_number,
        display_name=draft.display_name if draft else "Document",
        created_at=job.created_at,
        status=status,
        source_page_count=job.source_page_count,
        selected_pages=pages,
        selected_page_count=job.selected_page_count,
        copies=job.copies,
        print_mode=job.print_mode,
        unit_price_paise=snapshot.unit_price_paise,
        impressions=snapshot.billable_pages * job.copies,
        total_amount_paise=snapshot.total_amount_paise,
    )


def confirm(db, request, data):
    state = request.app.state
    draft = draft_for(db, request, data.draft_id, allow_consumed=True)
    if draft.quote_id != data.quote_id:
        raise HTTPException(409, "Quotation changed. Review the latest price.")
    if draft.consumed_at:
        return describe(db.get(PrintJob, draft.confirmed_job_id), draft)
    if draft.quote_expires_at <= utcnow():
        raise HTTPException(410, "Quotation expired. Request a new price.")
    state.storage.verify(draft)
    stored = draft.quote
    selection = ",".join(map(str, stored["selected_pages"]))
    prefs = Preferences(
        draft_id=data.draft_id,
        pages=selection,
        print_mode=stored["print_mode"],
        copies=stored["copies"],
    )
    calc = price(state.settings, current(db), draft.source_page_count, prefs)
    if calc.model_dump() != stored:
        raise HTTPException(409, "Rates changed. Request a new price.")
    now = utcnow()
    expiry = now + timedelta(seconds=state.settings.pending_seconds)
    job = create_pending(
        db,
        JobInput(
            ticket_id=draft.ticket_id,
            print_mode=calc.print_mode,
            source_page_count=calc.source_page_count,
            selected_page_count=calc.selected_page_count,
            copies=calc.copies,
            unit_price_paise=calc.unit_price_paise,
            expires_at=expiry,
        ),
        selection,
    )
    db.add(
        Document(
            job_id=job.id,
            document_type="input",
            storage_key=draft.storage_key,
            file_size_bytes=draft.file_size_bytes,
            page_count=draft.source_page_count,
            expires_at=expiry,
        )
    )
    draft.consumed_at = now
    draft.confirmed_job_id = job.id
    draft.quote = None
    return describe(job, draft)


def scoped(db, request):
    query = (
        select(PrintJob, Draft)
        .join(CustomerTicket, CustomerTicket.id == PrintJob.ticket_id)
        .outerjoin(Draft, Draft.confirmed_job_id == PrintJob.id)
    )
    if request.state.role == "customer":
        return query.where(PrintJob.ticket_id == owner(db, request))
    _, desk, _ = access.require_operator(db, request)
    return query.where(CustomerTicket.desk_id == desk.id)


def find(db, request, order_id):
    row = db.execute(scoped(db, request).where(PrintJob.id == order_id)).first()
    if not row:
        raise HTTPException(404, "Order not found")
    return row


def act(db, request, order_id, target):
    job, draft = find(db, request, order_id)
    if job.expires_at <= utcnow():
        raise HTTPException(410, "Order expired")
    if (
        target == Status.QUEUED or request.state.role == "customer"
    ) and job.status != Status.PENDING:
        raise HTTPException(409, "Only pending orders are eligible")
    if target == Status.QUEUED:
        if not draft:
            raise HTTPException(409, "No validated input")
        request.app.state.storage.verify(draft)
    change_job(job, target, actor=request.state.role)
    if target == Status.QUEUED:
        job.expires_at = utcnow() + timedelta(seconds=request.app.state.settings.queue_seconds)
        for doc in job.documents:
            doc.expires_at = job.expires_at
    return describe(job, draft)
