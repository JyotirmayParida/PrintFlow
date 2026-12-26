"""Translate persisted jobs to pure scheduling descriptors."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from ..db.base import utcnow
from ..models import CustomerTicket, JobEvent, PrintJob, Scheduler, Status
from ..models.draft import UploadDraft
from ..services.preferences import current
from ..services.virtual_printer import Failure, busy, validated_input
from .policy import Job, Policy, Priority, ranking
from .simulator import simulate


def ms(date):
    return (date - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)


def candidates(db, state, desk, now):
    # Audit entries survive retries. Priority edits are not new arrivals.
    entry = (
        select(func.max(JobEvent.created_at))
        .where(JobEvent.job_id == PrintJob.id, JobEvent.event_type.in_(("approved", "retried")))
        .scalar_subquery()
    )
    stmt = (
        select(PrintJob, UploadDraft, entry)
        .join(CustomerTicket, CustomerTicket.id == PrintJob.ticket_id)
        .outerjoin(UploadDraft, UploadDraft.confirmed_job_id == PrintJob.id)
        .options(joinedload(PrintJob.pricing), selectinload(PrintJob.documents))
        .where(
            CustomerTicket.desk_id == desk,
            PrintJob.status == Status.QUEUED,
            PrintJob.expires_at > now,
        )
    )
    jobs = {}
    skipped = 0
    for job, draft, entered in db.execute(stmt):
        if not (
            job.approved_at
            and job.approved_at <= now
            and not job.worker_pid
            and not job.attempt
            and 0 <= job.retry_count <= 3
        ):
            skipped += 1
            continue
        try:
            doc, pages = validated_input(job, draft)
            if state.storage.path(doc.storage_key).stat().st_size != doc.file_size_bytes:
                raise Failure("invalid_input")
            arrival = entered or job.approved_at
            if arrival > now or len(pages) * job.copies > state.settings.output_pages:
                raise Failure("invalid_order")
            descriptor = Job(
                job.id,
                ms(arrival),
                len(pages),
                job.copies,
                job.print_mode,
                Priority(job.priority),
            )
        except (Failure, OSError, ValueError):
            skipped += 1
            continue
        jobs[job.id] = (descriptor, job, pages, arrival)
    return jobs, skipped


def preview(db, state, desk):
    model = current(db).timing()
    settings = db.get(Scheduler, 1)
    policy = Policy(settings.policy)
    now = utcnow()
    clock = ms(now)
    jobs, skipped = candidates(db, state, desk, now)
    descriptors = [record[0] for record in jobs.values()]
    ranked = sorted(descriptors, key=ranking(policy, clock, model))
    ranks = {j.id: i for i, j in enumerate(ranked, 1)}
    names = dict(
        db.execute(
            select(UploadDraft.confirmed_job_id, UploadDraft.display_name).where(
                UploadDraft.confirmed_job_id.in_(jobs.keys())
            )
        ).all()
    )
    rows = []
    for i, r in enumerate(simulate(descriptors, policy, model, start=clock), 1):
        j, _, pages, entered = jobs[r.id]
        effective = j.effective(clock, model) if policy == Policy.AGING else j.priority
        rows.append(
            dict(
                order_id=j.id,
                display_name=names.get(j.id, "Document"),
                position=i,
                current_rank=ranks[j.id],
                pages=pages,
                copies=j.copies,
                mode=j.mode,
                impressions=j.pages * j.copies,
                priority=j.priority.name,
                effective=effective.name,
                entered_at=entered,
                waited_ms=clock - j.arrival,
                service_ms=j.service(model),
                projected_wait_ms=r.start_ms - clock,
            )
        )
    return dict(
        policy=policy,
        automatic=settings.automatic,
        active=busy(db),
        items=rows,
        skipped=skipped,
        model=model,
    )


def metrics(db, desk):
    events = db.execute(
        select(JobEvent)
        .join(PrintJob)
        .join(CustomerTicket)
        .where(CustomerTicket.desk_id == desk)
        .order_by(JobEvent.id)
    ).scalars()
    entered = {}
    started = {}
    records = []
    for e in events:
        key = e.job_id
        t = ms(e.created_at)
        if e.event_type in ("approved", "retried"):
            entered[key] = t
        if e.new_status == Status.PROCESSING and key in entered:
            started[key] = t
        if e.previous_status == Status.PROCESSING and key in started:
            begin = started.pop(key)
            records.append(
                dict(
                    order_id=key,
                    status=e.new_status,
                    queue_wait_ms=begin - entered[key],
                    virtual_duration_ms=t - begin if e.event_type != "recovered" else None,
                )
            )
    return {"attempts": records}
