import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException
from sqlalchemy import select, update

from ..core.access import cookie, customer_origin, digest
from ..db.base import utcnow
from ..models import CustomerTicket, PrintDesk
from ..models.access import CustomerSession, DeskQR, Operator, OperatorSession
from ..schemas.access import CustomerInfo, OperatorInfo, QRInfo

passwords = PasswordHasher()


def session_for(db, request, model):
    raw = request.cookies.get("pf_" + request.state.role)
    if not raw:
        return None
    return db.scalar(
        select(model).where(
            model.digest == digest(raw), model.revoked_at.is_(None), model.expires_at > utcnow()
        )
    )


def require_operator(db, request):
    session = session_for(db, request, OperatorSession)
    account = db.get(Operator, 1)
    idle = timedelta(seconds=request.app.state.settings.idle_seconds)
    if (
        not session
        or not account
        or not account.is_active
        or (session.last_activity_at + idle <= utcnow())
    ):
        raise HTTPException(401, "Sign in to continue")
    desk = db.get(PrintDesk, account.desk_id)
    if not desk.is_active:
        raise HTTPException(403, "Desk unavailable")
    if request.method in ("POST", "PUT", "PATCH"):
        session.last_activity_at = utcnow()
    return account, desk, session


def setup(db, data):
    if db.get(Operator, 1):
        raise HTTPException(409, "Setup already completed")
    desk = db.scalar(select(PrintDesk).where(PrintDesk.is_active))
    if not desk:
        raise HTTPException(409, "No active desk")
    desk.name = data.shop_name
    db.add(
        Operator(
            id=1,
            desk_id=desk.id,
            username=data.username,
            password_hash=passwords.hash(data.password.get_secret_value()),
        )
    )


def login(db, request, response, data):
    state = request.app.state
    state.attempts.take("login", 5)
    account = db.get(Operator, 1)
    valid = False
    if account:
        try:
            valid = passwords.verify(account.password_hash, data.password.get_secret_value())
        except VerificationError:
            pass
    if not valid or not account.is_active or account.username != data.username:
        raise HTTPException(401, "Invalid username or password")
    desk = db.get(PrintDesk, account.desk_id)
    if not desk.is_active:
        raise HTTPException(403, "Desk unavailable")
    state.attempts.clear("login")
    now = utcnow()
    account.last_login_at = now
    db.execute(
        update(OperatorSession)
        .where(OperatorSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    token = secrets.token_urlsafe(32)
    seconds = state.settings.operator_seconds
    expires = now + timedelta(seconds=seconds)
    db.add(OperatorSession(operator_id=account.id, digest=digest(token), expires_at=expires))
    cookie(request, response, "pf_operator", token, seconds)
    return OperatorInfo(shop_name=desk.name, username=account.username, expires_at=expires)


def logout(db, request, response, model):
    session = session_for(db, request, model)
    if session:
        session.revoked_at = utcnow()
    cookie(request, response, "pf_" + request.state.role, "", 0)
    cookie(request, response, "pf_nonce", "", 0)


def qr(db, request, action="read"):
    _, desk, _ = require_operator(db, request)
    state = request.app.state
    now = utcnow()
    current = db.scalar(
        select(DeskQR).where(DeskQR.desk_id == desk.id, DeskQR.revoked_at.is_(None))
    )
    active = current and current.expires_at > now
    if action == "read":
        if not active:
            return QRInfo(state="inactive")
        token = state.qr_token
        if not token or digest(token) != current.digest:
            return QRInfo(state="rotate", expires_at=current.expires_at)
    else:
        if active and action == "generate":
            raise HTTPException(409, "An active code exists. Rotate it instead.")
        if current:
            current.revoked_at = now
            db.flush()
        if action == "revoke":
            state.qr_token = None
            return QRInfo(state="inactive")
        token = secrets.token_urlsafe(32)
        current = DeskQR(
            desk_id=desk.id,
            digest=digest(token),
            expires_at=now + timedelta(seconds=state.settings.qr_seconds),
        )
        db.add(current)
    if hasattr(state, "lan_address"):
        from ..lan_ui import assigned

        if not assigned(state.lan_address):
            if action == "read":
                return QRInfo(state="rotate", expires_at=current.expires_at)
            raise HTTPException(503, "Network changed. Restart LAN mode and rotate QR.")
    try:
        origin = customer_origin(state.settings)
    except ValueError as exc:
        raise HTTPException(503, "Configure a valid customer origin") from exc
    if action != "read":
        state.qr_token = token
    return QRInfo(state="active", url=f"{origin}/join#{token}", expires_at=current.expires_at)


def customer(db, request):
    session = session_for(db, request, CustomerSession)
    if session:
        ticket = db.get(CustomerTicket, session.ticket_id)
        if ticket.expires_at > utcnow() and ticket.desk.is_active:
            return CustomerInfo(
                shop_name=ticket.desk.name,
                ticket_number=ticket.ticket_number,
                expires_at=session.expires_at,
            )
    raise HTTPException(401, "Scan a current shop code to join")


def join(db, request, response, data):
    state = request.app.state
    state.attempts.take(("join", request.client.host), 20)
    now = utcnow()
    code = db.scalar(
        select(DeskQR).where(
            DeskQR.digest == digest(data.credential.get_secret_value()),
            DeskQR.revoked_at.is_(None),
            DeskQR.expires_at > now,
        )
    )
    if not code or not (desk := db.get(PrintDesk, code.desk_id)).is_active:
        raise HTTPException(403, "Code unavailable. Scan the current shop code.")
    if session_for(db, request, CustomerSession):
        return customer(db, request)
    # A duplicate in flight has the same pre-session nonce and no session cookie yet.
    key = digest(request.cookies["pf_nonce"])
    if db.scalar(select(CustomerSession.id).where(CustomerSession.join_digest == key)):
        raise HTTPException(409, "Already joined. Open your ticket or reload to retry.")
    seconds = state.settings.customer_seconds
    expiry = now + timedelta(seconds=seconds)
    ticket = CustomerTicket(
        desk_id=desk.id, ticket_number="PF-" + secrets.token_hex(5).upper(), expires_at=expiry
    )
    db.add(ticket)
    db.flush()
    raw = secrets.token_urlsafe(32)
    db.add(
        CustomerSession(
            ticket_id=ticket.id, digest=digest(raw), join_digest=key, expires_at=expiry
        )
    )
    cookie(request, response, "pf_customer", raw, seconds)
    cookie(request, response, "pf_nonce", secrets.token_urlsafe(32), 3600)
    return CustomerInfo(
        shop_name=desk.name, ticket_number=ticket.ticket_number, expires_at=expiry
    )
