from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from ...core.access import operator_guard
from ...db.base import utcnow
from ...models import BusinessPreferences, JobEvent, Scheduler
from ...scheduling import queue
from ...scheduling.policy import Policy, Priority
from ...schemas.orders import Accepted
from ...services.access import require_operator
from ...services.job_service import write
from ...services.preferences import current

router = APIRouter(
    prefix="/operator", tags=["Scheduling"], dependencies=[Depends(operator_guard)]
)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy: Policy


class Level(BaseModel):
    model_config = ConfigDict(extra="forbid")
    priority: Literal["LOW", "NORMAL", "HIGH", "URGENT"]


@router.get("/queue")
def preview(request: Request):
    state = request.app.state
    with state.sessions() as db:
        _, desk, _ = require_operator(db, request)
        return state.hub.projection(db, state, desk.id)


@router.get("/scheduler/settings")
def settings(request: Request):
    state = request.app.state
    with state.sessions() as db:
        require_operator(db, request)
        config = db.get(Scheduler, 1)
        return dict(
            policy=config.policy,
            automatic=config.automatic,
            model=current(db).timing() if db.get(BusinessPreferences, 1).revision else None,
        )


def configure(request, *, automatic=None, policy=None):
    state = request.app.state
    with write(state.sessions) as db:
        require_operator(db, request)
        config = db.get(Scheduler, 1)
        if policy is not None:
            config.policy = policy
        if automatic is not None:
            config.automatic = automatic
        result = dict(policy=config.policy, automatic=config.automatic)
    state.dispatcher.wake.set()
    return result


@router.put("/scheduler/settings")
def update(request: Request, body: Selection):
    return configure(request, policy=body.policy)


@router.post("/queue/resume")
def resume(request: Request):
    return configure(request, automatic=True)


@router.post("/queue/pause")
def pause(request: Request):
    return configure(request, automatic=False)


@router.post("/queue/print-next", status_code=202)
def next_job(request: Request) -> Accepted:
    return request.app.state.dispatcher.dispatch(request)


@router.patch("/orders/{order_id}/priority")
def priority(request: Request, order_id: int, body: Level):
    state = request.app.state
    with write(state.sessions) as db:
        _, desk, _ = require_operator(db, request)
        pool, _ = queue.candidates(db, state, desk.id, utcnow())
        if order_id not in pool:
            raise HTTPException(409, "Only eligible queued jobs can change priority")
        descriptor, job, _, _ = pool[order_id]
        target = Priority[body.priority]
        if target != descriptor.priority:
            job.priority = int(target)
            db.add(
                JobEvent(
                    job_id=job.id,
                    event_type="priority_changed",
                    actor_type="operator",
                    previous_status=job.status,
                    new_status=job.status,
                    reason=f"{descriptor.priority.name} to {target.name}",
                )
            )
    state.dispatcher.wake.set()
    return body


@router.get("/scheduler/metrics")
def metrics(request: Request):
    with request.app.state.sessions() as db:
        _, desk, _ = require_operator(db, request)
        return queue.metrics(db, desk.id)
