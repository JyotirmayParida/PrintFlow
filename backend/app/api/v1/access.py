from io import BytesIO
from typing import Literal

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ...core.access import bootstrap, customer_guard, operator_guard
from ...models.access import CustomerSession, Operator, OperatorSession
from ...schemas.access import Credentials, CustomerInfo, Join, OperatorInfo, QRInfo, Setup
from ...services import access
from ...services.job_service import write

operator = APIRouter(
    prefix="/operator", tags=["Operator"], dependencies=[Depends(operator_guard)]
)
customer = APIRouter(
    prefix="/customer", tags=["Customer"], dependencies=[Depends(customer_guard)]
)
for router in (operator, customer):
    router.add_api_route("/csrf", bootstrap, methods=["GET"])


@operator.get("/setup-status")
def status(request: Request) -> dict[str, bool]:
    with request.app.state.sessions() as db:
        return {"configured": db.get(Operator, 1) is not None}


@operator.post("/setup", status_code=201)
def setup(request: Request, data: Setup) -> dict[str, bool]:
    with write(request.app.state.sessions) as db:
        access.setup(db, data)
    return {"configured": True}


@operator.post("/login")
def login(request: Request, response: Response, data: Credentials) -> OperatorInfo:
    with write(request.app.state.sessions) as db:
        return access.login(db, request, response, data)


@operator.get("/me")
def me(request: Request) -> OperatorInfo:
    with request.app.state.sessions() as db:
        account, desk, session = access.require_operator(db, request)
        return OperatorInfo(
            shop_name=desk.name, username=account.username, expires_at=session.expires_at
        )


@operator.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    with write(request.app.state.sessions) as db:
        access.logout(db, request, response, OperatorSession)


@operator.get("/qr")
def qr(request: Request) -> QRInfo:
    with request.app.state.sessions() as db:
        return access.qr(db, request)


@operator.get("/qr/image", response_class=Response)
def image(request: Request):
    info = qr(request)
    if not info.url:
        raise HTTPException(409, "Generate or rotate the code")
    buffer = BytesIO()
    qrcode.make(info.url, box_size=10, border=4).save(buffer, format="PNG")
    return Response(buffer.getvalue(), media_type="image/png")


@operator.post("/qr/{action}")
def change_qr(request: Request, action: Literal["generate", "rotate", "revoke"]) -> QRInfo:
    with write(request.app.state.sessions) as db:
        return access.qr(db, request, action)


@customer.post("/join")
def join(request: Request, response: Response, data: Join) -> CustomerInfo:
    with write(request.app.state.sessions) as db:
        return access.join(db, request, response, data)


@customer.get("/me")
def ticket(request: Request) -> CustomerInfo:
    with request.app.state.sessions() as db:
        return access.customer(db, request)


@customer.post("/logout", status_code=204)
def end(request: Request, response: Response):
    with write(request.app.state.sessions) as db:
        access.logout(db, request, response, CustomerSession)


@operator.get("/network")
def network(request: Request):
    from ...core.access import customer_origin
    from ...lan_ui import assigned
    from ...services.access import require_operator

    state = request.app.state
    with state.sessions() as db:
        require_operator(db, request)
    ip = getattr(state, "lan_address", None)
    return {
        "lan": ip is not None,
        "origin": customer_origin(state.settings),
        "connected": ip is None or assigned(ip),
    }
