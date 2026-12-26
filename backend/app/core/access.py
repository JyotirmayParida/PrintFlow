import hashlib
import hmac
import re
import secrets
import socket
from ipaddress import IPv4Address, ip_address, ip_network
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response

from .config import Settings


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def private(address):
    return any(
        address in ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    )


def customer_origin(settings: Settings) -> str:
    value = settings.customer_origin
    if value == "lan":
        try:
            hosts = {
                ip
                for ip in socket.gethostbyname_ex(socket.gethostname())[2]
                if private(IPv4Address(ip))
            }
        except OSError:
            hosts = set()
        if len(hosts) != 1:
            raise ValueError("Configure one explicit private customer origin")
        value = f"http://{hosts.pop()}:8765"
    url = urlsplit(value)
    host = url.hostname
    if not host or url.scheme not in ("http", "https"):
        raise ValueError("Invalid customer origin")
    if host != "localhost":
        address = ip_address(host)
        if not (address.is_loopback or (address.version == 4 and private(address))):
            raise ValueError("Use a loopback or private IPv4 host")
    authority = f"[{host}]" if ":" in host else host
    if url.port is not None:
        if not url.port:
            raise ValueError("Invalid port")
        if (url.scheme, url.port) not in (("http", 80), ("https", 443)):
            authority += f":{url.port}"
    if value != f"{url.scheme}://{authority}" or (
        settings.environment == "production" and url.scheme != "https"
    ):
        raise ValueError("Use a canonical origin without a path")
    return value


class Attempts:
    """Single-process cooldown with bounded memory."""

    def __init__(self):
        self.lock = Lock()
        self.windows = {}

    def take(self, key, limit):
        with self.lock:
            now = monotonic()
            self.windows = {k: v for k, v in self.windows.items() if v[0] > now}
            until, count = self.windows.get(key, (now + 60, 0))
            if count >= limit or (not count and len(self.windows) >= 2048):
                raise HTTPException(
                    429, "Try again in one minute", headers={"Retry-After": "60"}
                )
            self.windows[key] = (until, count + 1)

    def clear(self, key):
        with self.lock:
            self.windows.pop(key, None)


def cookie(request: Request, response: Response, name: str, value: str, age: int):
    response.set_cookie(
        name,
        value,
        max_age=age,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https"
        or request.app.state.settings.environment == "production",
        path=f"/api/v1/{request.state.role}",
    )


def csrf_value(request: Request, nonce: str):
    role = request.state.role
    session = request.cookies.get(f"pf_{role}", "")
    message = f"{role}:{nonce}:{digest(session)}".encode()
    return hmac.digest(request.app.state.csrf_key, message, "sha256").hex()


def bootstrap(request: Request, response: Response):
    name = "pf_nonce"
    nonce = request.cookies.get(name, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", nonce):
        nonce = secrets.token_urlsafe(32)
        cookie(request, response, name, nonce, 3600)
    return {"csrf": csrf_value(request, nonce)}


def guard(request: Request, role: str):
    request.state.role = role
    settings = request.app.state.settings
    scheme = request.url.scheme
    host = request.headers.get("host", "")
    origin = f"{scheme}://{host}"
    allowed = {
        f"{h}:{port}" for h in ("127.0.0.1", "localhost", "[::1]") for port in (5173, 8765)
    }
    if settings.environment == "test":
        allowed.add("127.0.0.1:15173")
    if scheme == "https":
        allowed.update(("localhost", "127.0.0.1", "[::1]"))
    try:
        local = bool(request.client and ip_address(request.client.host).is_loopback)
    except ValueError:
        local = False
    valid = local and host in allowed
    if role == "customer" and not valid:
        try:
            valid = origin == customer_origin(settings) and urlsplit(origin).hostname not in (
                "localhost",
                "127.0.0.1",
                "::1",
            )
        except ValueError:
            valid = False
    if settings.environment == "production" and scheme != "https":
        valid = False
    if len(request.headers.getlist("host")) != 1 or not valid:
        raise HTTPException(403, "Access denied")
    origins = request.headers.getlist("origin")
    if (origins or request.method != "GET") and origins != [origin]:
        raise HTTPException(403, "Origin rejected")
    if request.method != "GET":
        nonce = request.cookies.get("pf_nonce", "")
        token = request.headers.get("x-csrf-token", "")
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{43}", nonce)
            or not re.fullmatch(r"[0-9a-f]{64}", token)
            or not secrets.compare_digest(token, csrf_value(request, nonce))
        ):
            raise HTTPException(403, "Refresh the page and try again")


def operator_guard(request: Request):
    guard(request, "operator")


def customer_guard(request: Request):
    guard(request, "customer")
