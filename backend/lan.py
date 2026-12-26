"""Explicit Windows LAN demo. Never bind a wildcard address."""

import argparse
import json
import re
import socket
import subprocess
from contextlib import ExitStack
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Interface

import uvicorn
from sqlalchemy.exc import SQLAlchemyError

from .app.core.access import private
from .app.core.config import ROOT, Settings
from .app.db.session import schema_ready
from .app.lan_ui import install
from .app.main import create_app

PORT = 8765

DISCOVERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$profiles = Get-NetConnectionProfile
$ips = Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred
$gateways = Get-NetRoute -AddressFamily IPv4 | Where-Object DestinationPrefix -eq '0.0.0.0/0'
$adapters = Get-NetAdapter -Physical | Where-Object Status -eq 'Up'
$rows = foreach ($nic in $adapters) {
  $idx = $nic.ifIndex
  $profile = $profiles | Where-Object InterfaceIndex -eq $idx | Select-Object -First 1
  foreach ($ip in $ips | Where-Object InterfaceIndex -eq $idx) {
    if (!$ip.SkipAsSource) {
      [pscustomobject]@{ name=$nic.Name; description=$nic.InterfaceDescription;
        ip=$ip.IPAddress; prefix=$ip.PrefixLength; profile=[string]$profile.NetworkCategory;
        gateway=($idx -in $gateways.InterfaceIndex) }
    }
  }
}
ConvertTo-Json -InputObject @($rows) -Compress
"""


@dataclass(frozen=True)
class Adapter:
    name: str
    interface: IPv4Interface
    profile: str
    gateway: bool

    @property
    def origin(self):
        return f"http://{self.interface.ip}:{PORT}"


def discover():
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", DISCOVERY],
        capture_output=True,
        timeout=30,
        check=True,
    )
    return json.loads(result.stdout.decode("utf-8-sig"))


def select_adapter(rows, override=None):
    options = []
    for row in rows:
        label = row["name"] + " " + row["description"]
        if re.search(
            r"vpn|virtual|vmware|vbox|hyper-v|wsl|docker|tunnel|wireguard|tailscale|\btap\b|\btun\b",
            label,
            re.I,
        ):
            continue
        interface = IPv4Interface(f"{row['ip']}/{row['prefix']}")
        if private(interface.ip) and (not override or str(interface.ip) == override):
            options.append(Adapter(row["name"], interface, row["profile"], row["gateway"]))
    preferred = [a for a in options if a.gateway] or options
    if len(preferred) != 1:
        choices = ", ".join(f"{a.name} {a.interface.ip}" for a in options)
        raise ValueError(
            "Specify one active private IPv4 with scripts/start-lan.cmd IP. "
            + (choices or "No eligible address found.")
        )
    return preferred[0]


def serve(adapter, settings, self_only=False):
    if settings.environment == "production":
        raise ValueError("HTTP LAN demo is disabled in production. Keep HTTPS enabled.")
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise ValueError("Missing frontend build. Run scripts/start-lan.cmd.")
    if not settings.database_path.is_file():
        raise ValueError("Missing database. Run scripts/migrate.cmd.")
    settings.customer_origin = adapter.origin
    app = create_app(settings)
    with app.state.sessions() as db:
        if not schema_ready(db):
            raise ValueError("Run scripts/migrate.cmd before LAN mode.")
    install(app, adapter, self_only)
    with ExitStack() as stack:
        listeners = []
        for address in ("127.0.0.1", str(adapter.interface.ip)):
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                sock.bind((address, PORT))
            except OSError as exc:
                raise ValueError(
                    f"Cannot bind {address}:{PORT}. Check IP and stop only "
                    "your previous PrintFlow backend with Ctrl+C."
                ) from exc
            listeners.append(sock)
        print("Operator  http://127.0.0.1:8765/operator")
        print("Customer ", adapter.origin)
        print(
            "Laptop-only connectivity test"
            if self_only
            else "LAN demo enabled for local subnet"
        )
        print("Press Ctrl+C to stop. After a network change restart and rotate QR.", flush=True)
        config = uvicorn.Config(app, proxy_headers=False, access_log=False, server_header=False)
        uvicorn.Server(config).run(sockets=listeners)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ip", nargs="?", type=IPv4Address)
    parser.add_argument(
        "--trusted", action="store_true", help="Confirm this trusted demonstration network"
    )
    parser.add_argument("--self-test", action="store_true", help="Reject other devices")
    args = parser.parse_args()
    try:
        adapter = select_adapter(discover(), str(args.ip) if args.ip else None)
        print(f"Network   {adapter.name} / {adapter.interface} / {adapter.profile}")
        print("Warning: HTTP is unencrypted. Use synthetic PDFs on a trusted network only.")
        if not args.self_test and not args.trusted and adapter.profile != "Private":
            if (
                input("Profile is not Private. Type TRUST only for your own trusted LAN: ")
                != "TRUST"
            ):
                raise ValueError("LAN start cancelled. No settings changed.")
        serve(adapter, Settings(), args.self_test)
    except (subprocess.SubprocessError, EOFError, OSError, SQLAlchemyError) as exc:
        raise SystemExit(
            "Check Windows adapter access and database migration readiness."
        ) from exc
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
