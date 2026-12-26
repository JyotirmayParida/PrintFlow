from io import BytesIO
from ipaddress import IPv4Interface

import pytest
import zxingcpp
from httpx import ASGITransport, AsyncClient
from PIL import Image

from backend import lan
from backend.app.lan_ui import install
from backend.tests.test_access import CU, LOGIN, OP, SETUP, post

pytest_plugins = ["backend.tests.test_access"]
pytestmark = pytest.mark.anyio
LOCAL = "http://127.0.0.1:8765"
WIFI = lan.Adapter("Wi-Fi", IPv4Interface("192.168.50.7/24"), "Public", True)


def test_selection():
    def row(ip, description="Wi-Fi", gateway=True):
        return dict(
            ip=ip,
            prefix=24,
            name=description,
            description=description,
            profile="Public",
            gateway=gateway,
        )

    rows = [
        row("127.0.0.1"),
        row("169.254.1.1"),
        row("8.8.8.8"),
        row("192.168.50.7"),
        row("10.1.2.3", "Ethernet", False),
    ]
    rows.extend(
        row("10.8.0.1", name)
        for name in ["VPN", "VirtualBox", "VMware", "Docker", "WSL", "TAP"]
    )
    assert lan.select_adapter(rows) == WIFI
    assert lan.select_adapter(rows, "10.1.2.3").name == "Ethernet"
    with pytest.raises(ValueError):
        lan.select_adapter(rows + [row("192.168.55.1")])
    with pytest.raises(ValueError):
        lan.select_adapter(rows, "127.0.0.1")


def client(app, origin=WIFI.origin, peer="192.168.50.44"):
    return AsyncClient(
        transport=ASGITransport(app=app, client=(peer, 4999)),
        base_url=origin,
        headers={
            "Origin": origin,
            "X-Forwarded-For": "127.0.0.1",
            "X-Forwarded-Host": "127.0.0.1:8765",
        },
    )


@pytest.fixture
def network(app, monkeypatch, tmp_path):
    # Isolate routing tests from the presence of a frontend build on a fresh checkout.
    root = tmp_path / "frontend" / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("customer shell")
    monkeypatch.setattr("backend.app.lan_ui.ROOT", tmp_path)
    monkeypatch.setattr("backend.app.lan_ui.assigned", lambda ip: True)
    app.state.settings.customer_origin = WIFI.origin
    install(app, WIFI)
    return app


@pytest.mark.parametrize(
    "path",
    [
        "/operator",
        "/operator/setup",
        "/operator/login",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/api/v1/ready",
        "/runtime/data/printflow.db",
        "/api/v1/operator/setup",
        OP + "login",
        OP + "setup-status",
        OP + "orders",
        OP + "orders/1/print",
        OP + "orders/1/output",
        OP + "qr/image",
        OP + "printer/status",
        OP + "network",
        OP + "reset-password",
    ],
)
async def test_boundary(network, path):
    async with client(network) as c:
        assert (await c.get(path)).status_code == 403
        assert (await c.post(path)).status_code == 403


async def test_origins(network):
    async with client(network) as c:
        assert (await c.get("/join")).status_code == 200
        assert (await c.get("/customer")).status_code == 200
        for headers in [{"host": "127.0.0.1:8765"}, {"origin": "http://invalid.test"}]:
            assert (await c.get(CU + "csrf", headers=headers)).status_code == 403
        assert (await c.post(CU + "join", json={})).status_code == 403
    async with client(network, LOCAL) as c:
        assert (await c.get(OP + "setup-status")).status_code == 403
    async with client(network, peer="192.168.51.1") as c:
        assert (await c.get("/join")).status_code == 403


async def test_qr(network, monkeypatch):
    async with client(network, LOCAL, "127.0.0.1") as op, client(network) as phone:
        assert (await post(op, OP + "setup", SETUP)).status_code == 201
        assert (await post(op, OP + "login", LOGIN)).status_code == 200
        result = await post(op, OP + "qr/generate")
        url = result.json()["url"]
        assert url.startswith(WIFI.origin + "/join#")
        png = await op.get(OP + "qr/image")
        assert zxingcpp.read_barcode(Image.open(BytesIO(png.content))).text == url
        assert (
            await post(phone, CU + "join", {"credential": url.split("#")[1]})
        ).status_code == 200
        assert (await phone.get(CU + "me")).status_code == 200
        monkeypatch.setattr("backend.app.lan_ui.assigned", lambda ip: False)
        assert not (await op.get(OP + "network")).json()["connected"]
        assert (await post(op, OP + "qr/rotate")).status_code == 503
