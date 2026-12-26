from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, field_validator
from sqlalchemy import case, func, select

from ...core.access import operator_guard
from ...db.base import utcnow
from ...models import (
    BusinessPreferences,
    CustomerTicket,
    JobEvent,
    Status,
)
from ...models import PricingSnapshot as Price
from ...models import PrintJob as Job
from ...services.access import require_operator
from ...services.job_service import write
from ...services.preferences import Rates

router = APIRouter(prefix="/operator", dependencies=[Depends(operator_guard)])


class Preferences(Rates):
    revision: int | None = Field(default=None, ge=0)
    shop_name: str = Field(max_length=80)

    @field_validator("shop_name")
    @classmethod
    def name(cls, value):
        if not value.strip() or not value.isprintable():
            raise ValueError("Invalid name")
        return value.strip()


@router.get("/preferences")
def preferences(request: Request):
    with request.app.state.sessions() as db:
        # One snapshot even if a save interleaves the two reads.
        from sqlalchemy import text

        db.execute(text("BEGIN"))
        _, desk, _ = require_operator(db, request)
        row = db.get(BusinessPreferences, 1)
        if not row or not row.revision:
            return dict(shop_name=desk.name, revision=0)
        return Preferences(
            shop_name=desk.name,
            revision=row.revision,
            **Rates.model_validate(row, from_attributes=True).model_dump(),
        )


@router.put("/preferences")
def save(request: Request, data: Preferences):
    state = request.app.state
    with write(state.sessions) as db:
        _, desk, _ = require_operator(db, request)
        row = db.get(BusinessPreferences, 1)
        if row is None:
            raise HTTPException(503, "Restart to initialize desk preferences")
        if data.revision is not None and row.revision != data.revision:
            raise HTTPException(409, "Preferences changed. Refresh before saving.")
        desk.name = data.shop_name
        for key in Rates.model_fields:
            setattr(row, key, getattr(data, key))
        row.revision += 1
        result = data.model_copy(update={"revision": row.revision})
        db.info.setdefault("live", set()).add(("desk.updated", None))
    state.dispatcher.wake.set()
    return result


@router.get("/report")
def report(request: Request, start: date | None = None, end: date | None = None):
    today = datetime.now().date()
    end = end or today
    start = start or end - timedelta(days=6)
    if not 0 <= (end - start).days < 93:
        raise HTTPException(422, "Choose 1 to 93 days")
    with request.app.state.sessions() as db:
        _, desk, _ = require_operator(db, request)
        scope = select(Job.id).join(CustomerTicket).where(CustomerTicket.desk_id == desk.id)
        status = case(
            (
                Job.status.in_([Status.PENDING, Status.QUEUED, Status.FAILED, Status.READY])
                & (Job.expires_at <= utcnow()),
                "EXPIRED",
            ),
            else_=Job.status,
        )
        counts = dict(
            db.execute(
                scope.with_only_columns(status, func.count()).select_from(Job).group_by(status)
            ).all()
        )
        submitted = func.date(Job.created_at, "localtime")
        completed = func.date(Job.completed_at, "localtime")
        cohort = scope.where(submitted.between(str(start), str(end)))

        def distribution(key):
            return dict(
                db.execute(
                    cohort.with_only_columns(key, func.count()).select_from(Job).group_by(key)
                ).all()
            )

        days = {
            str(start + timedelta(days=i)): dict(orders=0, value=0)
            for i in range((end - start).days + 1)
        }
        for day, n in distribution(submitted).items():
            days[day]["orders"] = n
        finished = scope.join(Price).where(completed.between(str(start), str(end)))
        count = impressions = 0
        for day, total, n, pages in db.execute(
            finished.select_from(Job)
            .with_only_columns(
                completed,
                func.sum(Price.total_amount_paise),
                func.count(Job.id),
                func.sum(Price.billable_pages * Price.copies),
            )
            .group_by(completed)
        ):
            days[day]["value"] = total
            count += n
            impressions += pages
        entered = (
            select(func.max(JobEvent.created_at))
            .where(JobEvent.job_id == Job.id, JobEvent.event_type.in_(["approved", "retried"]))
            .correlate(Job)
            .scalar_subquery()
        )

        def elapsed(a, b):
            return func.avg((func.julianday(b) - func.julianday(a)) * 86400)

        wait, render = db.execute(
            finished.with_only_columns(
                elapsed(entered, Job.processing_started_at),
                elapsed(Job.processing_started_at, Job.completed_at),
            ).select_from(Job)
        ).one()
        activity = db.scalars(
            select(JobEvent)
            .where(JobEvent.job_id.in_(scope))
            .order_by(JobEvent.id.desc())
            .limit(6)
        )
        return dict(
            counts=counts,
            submitted_today=db.scalar(
                scope.where(submitted == str(today))
                .with_only_columns(func.count())
                .select_from(Job)
            ),
            days=days,
            status=distribution(status),
            modes=distribution(Job.print_mode),
            completed=count,
            impressions=impressions,
            today=db.scalar(
                scope.join(Price)
                .where(completed == str(today))
                .with_only_columns(func.sum(Price.total_amount_paise))
                .select_from(Job)
            )
            or 0,
            wait=wait,
            render=render,
            activity=[
                dict(id=e.job_id, action=e.event_type, at=e.created_at) for e in activity
            ],
        )
