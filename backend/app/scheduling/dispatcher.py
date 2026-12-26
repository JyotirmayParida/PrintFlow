"""Event-driven controller. Database state is authoritative on every wake."""

import logging
from threading import Event, Lock, Thread
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from ..db.base import utcnow
from ..models import PrintDesk, Scheduler, Status
from ..services import access, orders
from ..services.job_service import change_job, write
from ..services.preferences import current
from ..services.virtual_printer import busy
from .policy import choose
from .queue import candidates, ms


class Dispatcher:
    def __init__(self, state):
        self.state = state
        self.wake = Event()
        self.gate = Lock()
        self.stopping = False
        self.thread = Thread(target=self.loop, name="dispatcher", daemon=True)

    def start(self):
        with write(self.state.sessions) as db:
            db.get(Scheduler, 1).automatic = False
        self.thread.start()

    def close(self):
        with self.gate:
            self.stopping = True
        self.wake.set()
        if self.thread.is_alive():
            self.thread.join()

    def loop(self):
        while True:
            self.wake.wait()
            self.wake.clear()
            if self.stopping:
                return
            try:
                self.dispatch()
            except HTTPException:
                # Completion, explicit operator changes or the next approval wake us.
                continue
            except Exception:
                logging.getLogger("printflow").error('{"event":"dispatch_unavailable"}')
                if not self.stopping:
                    self.wake.wait(5)
                    self.wake.set()

    def dispatch(self, request=None, order_id=None):
        state = self.state
        auto = request is None
        with self.gate:
            if self.stopping or state.printer.closed.is_set():
                raise HTTPException(409, "Dispatcher stopping")
            with write(state.sessions) as db:
                if auto:
                    desk = db.scalar(select(PrintDesk).where(PrintDesk.is_active))
                else:
                    _, desk, _ = access.require_operator(db, request)
                settings = db.get(Scheduler, 1)
                if auto and (not settings.automatic or not desk):
                    return
                if not auto and settings.automatic:
                    raise HTTPException(409, "Pause automatic dispatch first")
                if busy(db):
                    raise HTTPException(409, "Virtual printer busy")
                if order_id is None:
                    now = utcnow()
                    pool, _ = candidates(db, state, desk.id, now)
                    selected = choose(
                        (v[0] for v in pool.values()),
                        settings.policy,
                        ms(now),
                        current(db).timing(),
                    )
                    if not selected:
                        raise HTTPException(409, "No eligible queued orders")
                    order_id = selected.id
                    job = pool[order_id][1]
                else:
                    job, _ = orders.find(db, request, order_id)
                    if job.status != Status.QUEUED or not job.approved_at:
                        raise HTTPException(409, "Only approved queued orders can be printed")
                change_job(job, Status.PROCESSING)
                job.attempt = token = uuid4().hex
            state.printer.launch(state, order_id, token)
            return {"order_id": order_id, "status": "PROCESSING"}
