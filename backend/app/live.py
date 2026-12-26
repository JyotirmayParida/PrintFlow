"""Single-process invalidation channel. HTTP remains authoritative."""

import asyncio
import secrets
from contextlib import suppress
from datetime import UTC, datetime
from ipaddress import IPv4Address
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException, Request, WebSocket
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from .core.access import csrf_value, guard
from .models import JobEvent, PrintDesk, PrintJob, Scheduler
from .models.access import CustomerSession, DeskQR, OperatorSession
from .services import access

KINDS = dict(
    submitted="created",
    approved="approved",
    retried="queued",
    processing="processing",
    ready="ready",
    failed="failed",
    recovered="failed",
    cancelled="cancelled",
    expired="expired",
)


class Hub:
    def __init__(self, sessions):
        self.clients = {}
        self.loop = None
        self.sequence = 0
        self.lock = Lock()
        self.cache = {}
        self.aging_timer = None
        event.listen(sessions, "after_flush", self.collect)
        event.listen(sessions, "after_commit", self.commit)
        event.listen(sessions, "after_rollback", self.rollback)

    def projection(self, db, state, desk):
        from .scheduling.queue import preview

        with self.lock:
            now = monotonic()
            if desk not in self.cache or now - self.cache[desk][0] > 0.5:
                view = preview(db, state, desk)
                self.cache[desk] = (now, view)
                if self.loop and view["policy"] == "AGING":
                    interval = view["model"].aging_ms
                    remaining = [
                        interval - row["waited_ms"] % interval
                        for row in view["items"]
                        if row["effective"] != "URGENT"
                    ]
                    if remaining:
                        self.loop.call_soon_threadsafe(
                            self.schedule, desk, view, now + min(remaining) / 1000
                        )
            return self.cache[desk][1]

    def schedule(self, desk, view, due):
        # One desk, one timer. Recompute only when a subscriber requests a snapshot.
        with self.lock:
            if desk not in self.cache or self.cache[desk][1] is not view:
                return
        self.cancel_timer()
        self.aging_timer = self.loop.call_later(
            max(0.5, due - monotonic()), self.threshold, desk, view
        )

    def cancel_timer(self):
        if self.aging_timer:
            self.aging_timer.cancel()
            self.aging_timer = None

    def threshold(self, desk, view):
        with self.lock:
            if desk not in self.cache or self.cache[desk][1] is not view:
                return
            self.cache.clear()
        self.publish({("queue.updated", None)})

    def collect(self, db, _):
        pending = db.info.setdefault("live", set())
        for obj in db.new | db.dirty:
            if isinstance(obj, JobEvent):
                owner = db.scalar(select(PrintJob.ticket_id).where(PrintJob.id == obj.job_id))
                kind = KINDS.get(obj.event_type)
                pending.add(("order." + kind if kind else "priority.updated", owner))
            elif isinstance(obj, Scheduler):
                pending.add(("scheduler.updated", None))
            elif isinstance(obj, DeskQR):
                pending.add(("qr.updated", None))
            elif isinstance(obj, PrintDesk):
                pending.add(("desk.updated", None))
            elif isinstance(obj, (CustomerSession, OperatorSession)) and obj.revoked_at:
                pending.add(("check", None))

    def rollback(self, db):
        db.info.pop("live", None)

    def commit(self, db):
        batch = db.info.pop("live", ())
        if batch:
            with self.lock:
                self.cache.clear()
            if self.loop and not self.loop.is_closed():
                with suppress(RuntimeError):
                    self.loop.call_soon_threadsafe(self.publish, batch)

    def publish(self, batch):
        for kind, owner in batch:
            for channel, ticket in list(self.clients.items()):
                name = kind
                if ticket is not None and ticket != owner:
                    if kind in ("qr.updated", "order.created"):
                        continue
                    if kind not in ("check", "desk.updated"):
                        name = "queue.updated"
                if channel.full():
                    while not channel.empty():
                        channel.get_nowait()
                    name = "queue.updated"
                channel.put_nowait(name)

    def packet(self, name):
        self.sequence += 1
        return dict(
            v=1,
            id=uuid4().hex,
            type=name,
            revision=self.sequence,
            utc=datetime.now(UTC).isoformat(),
        )


def identity(ws, role):
    scope = dict(
        ws.scope,
        type="http",
        method="GET",
        scheme="https" if ws.url.scheme == "wss" else "http",
    )
    req = Request(scope)
    state = req.app.state
    guard(req, role)
    origin = f"{req.url.scheme}://{req.headers['host']}"
    if req.headers.getlist("origin") != [origin] or req.url.query:
        raise HTTPException(403)
    if hasattr(state, "lan_address"):
        addr = scope["server"][0]
        if role == "operator":
            if addr != "127.0.0.1" or req.headers["host"] != "127.0.0.1:8765":
                raise HTTPException(403)
        else:
            peer = IPv4Address(req.client.host)
            if (
                addr != str(state.lan_address)
                or peer not in state.lan_network
                or (state.self_only and peer != state.lan_address)
                or origin != state.settings.customer_origin
            ):
                raise HTTPException(403)
    elif not IPv4Address(req.client.host).is_loopback:
        raise HTTPException(403)
    nonce = req.cookies.get("pf_nonce", "")
    protocols = scope.get("subprotocols", [])
    if (
        not nonce
        or len(protocols) != 2
        or protocols[0] != "pf.v1"
        or not secrets.compare_digest(protocols[1], "csrf." + csrf_value(req, nonce))
    ):
        raise HTTPException(403)
    with state.sessions() as db:
        if role == "operator":
            access.require_operator(db, req)
            return None
        access.customer(db, req)
        return access.session_for(db, req, CustomerSession).ticket_id


async def stream(ws: WebSocket, role: str):
    if role not in ("operator", "customer"):
        return await ws.close(1008)
    hub = ws.app.state.hub
    channel = asyncio.Queue(maxsize=32)
    reader = None
    try:
        ticket = await asyncio.to_thread(identity, ws, role)
        hub.clients[channel] = ticket
        await ws.accept("pf.v1")
        reader = asyncio.create_task(ws.receive())
        while True:
            receive = asyncio.create_task(channel.get())
            try:
                done, _ = await asyncio.wait(
                    [reader, receive], timeout=10, return_when=asyncio.FIRST_COMPLETED
                )
                if reader in done:
                    if reader.result()["type"] != "websocket.disconnect":
                        await ws.close(1008)
                    return
                name = receive.result() if receive in done else "heartbeat"
            finally:
                receive.cancel()
            if await asyncio.to_thread(identity, ws, role) != ticket:
                raise HTTPException(403)
            if name != "check":
                await asyncio.wait_for(ws.send_json(hub.packet(name)), 3)
    except (HTTPException, ValueError):
        await ws.close(4401)
    except (SQLAlchemyError, TimeoutError):
        await ws.close(1013)
    except OSError:
        pass
    finally:
        hub.clients.pop(channel, None)
        if reader:
            reader.cancel()
