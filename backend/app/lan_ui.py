"""Two socket boundaries, one origin per role. Registered only by the LAN launcher."""

import socket
from ipaddress import IPv4Address
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .core.config import ROOT


def assigned(ip):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind((str(ip), 0))
        return True
    except OSError:
        return False


def install(app, adapter, self_only=False):
    dist = ROOT / "frontend/dist"
    customer_host = urlsplit(adapter.origin).netloc
    ip = adapter.interface.ip
    app.state.lan_address = ip
    app.state.lan_network = adapter.interface.network
    app.state.self_only = self_only

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        path = request.url.path
        peer = request.client.host if request.client else ""
        bound = request.scope.get("server") or ("", 0)
        local = bound[0] == "127.0.0.1" and peer == "127.0.0.1"
        hosts = request.headers.getlist("host")
        origins = request.headers.getlist("origin")
        if local:
            allowed = hosts == ["127.0.0.1:8765"] and not path.startswith("/api/v1/customer")
        else:
            try:
                device = IPv4Address(peer)
                trusted = device in adapter.interface.network and (
                    not self_only or device == ip
                )
            except ValueError:
                trusted = False
            allowed = (
                trusted
                and bound[0] == str(ip)
                and hosts == [customer_host]
                and (not origins or origins == [adapter.origin])
                and (
                    path in {"/", "/mark.svg", "/join", "/customer", "/customer/orders"}
                    or (path.startswith("/customer/orders/") and path[17:].isdigit())
                    or path.startswith(("/assets/", "/api/v1/customer/"))
                )
            )
        if not allowed:
            return JSONResponse(
                {"detail": "Access denied"}, 403, headers={"Cache-Control": "no-store"}
            )
        if not local and path == "/":
            return RedirectResponse("/join")
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.get("/customer/orders/{order_id:int}", include_in_schema=False)
    @app.get("/customer/orders", include_in_schema=False)
    @app.get("/operator/{page}", include_in_schema=False)
    @app.get("/", include_in_schema=False)
    @app.get("/operator", include_in_schema=False)
    @app.get("/operator/login", include_in_schema=False)
    @app.get("/operator/setup", include_in_schema=False)
    @app.get("/join", include_in_schema=False)
    @app.get("/customer", include_in_schema=False)
    def spa():
        return FileResponse(dist / "index.html")

    @app.get("/mark.svg", include_in_schema=False)
    def mark():
        return FileResponse(dist / "mark.svg")

    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
