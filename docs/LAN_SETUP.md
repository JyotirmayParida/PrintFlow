# Trusted LAN demonstration on Windows 11

A phone treats 127.0.0.1 as the phone itself. The development Vite server
listens only on the laptop. A QR containing the laptop Wi-Fi address also
needs an HTTP server at that address serving both the UI and customer API.

## Start and stop

Use a trusted router, phone hotspot or wired Ethernet with a reachable Wi-Fi
client on the same subnet. Keep this demonstration off shared and guest
networks. HTTP is unencrypted. Use synthetic files and disposable tickets
only. Do not forward ports, enable a tunnel or disable the firewall.

1. Stop your previous development backend with Ctrl+C. Vite can be stopped
   too. LAN mode uses the compiled build. If needed run scripts\migrate.cmd
   first. See [Setup](SETUP.md) for initial dependency installation.
2. Double-click scripts\start-lan.cmd or run it from PowerShell. It uses
   project Python and Node, builds the frontend, checks schema readiness,
   and reserves TCP 8765 on two specific addresses. If Windows classifies
   the network as Public, type TRUST only on a network you control.
3. Open http://127.0.0.1:8765/operator on the laptop. Sign in and choose
   Rotate QR if a code already exists, or Generate QR. Check the origin above
   the QR. A restart cannot reconstruct the original credential from its digest.
4. On the Samsung phone open the displayed HTTP customer origin plus /join
   in Chrome. A page requesting a scan is expected. Scan the fresh code with
   the camera and open it in the same browser. Verify a ticket and expiry.
   A link without the fragment cannot establish a ticket.
5. Upload a synthetic PDF, review the quote and confirm. Refresh desk orders,
   approve, print and download locally. Customers cannot download output.
6. Revoke invitations, end customer sessions, finish printing and press
   Ctrl+C in the launcher. Use backend.cmd and frontend.cmd separately for
   the original local workflow. Do not run both backend modes simultaneously.

```powershell
.\scripts\start-lan.cmd
# Example override only, replace with a current private address
.\scripts\start-lan.cmd $env:PRINTFLOW_TEST_IP
```

The launcher uses preferred IPv4 addresses on active physical adapters.
It excludes VPN and virtual names, non-RFC1918 addresses and inactive
interfaces. A default gateway is preferred. If multiple candidates remain,
pass the IP of the intended adapter. An override must also be eligible.
The --trusted option explicitly confirms a trusted network for unattended
launch. The --self-test option restricts the customer listener to this laptop.
No .env change is required. Production HTTP startup is refused.

Restart after changing networks, even if a new network uses the same IP.
The operator page checks address availability every ten seconds. An address
loss hides the old QR and prevents generation until the adapter is restored
or the launcher is restarted. Rotate after restart. QR expiration, logout
and revocation are independent of network connectivity.

## Access boundaries

A single Uvicorn process binds loopback and one Wi-Fi or Ethernet IPv4.
The LAN listener allows only the configured Host, on-subnet peers, customer
routes, compiled assets and the customer API. The LAN root redirects to /join.
The operator UI, all operator APIs, health, readiness and development docs
are excluded. A spoofed Host or forwarded header does not change the actual
socket or peer. The loopback listener excludes customer APIs in this mode.
Vite remains loopback-only. Existing session, Origin, CSRF, ownership,
HttpOnly, SameSite and path restrictions apply. There is no wildcard CORS.
QR fragments are removed before exchange. No Web Crypto secure-context
API is required for joining. The backend issues credentials and CSRF tokens.
Use current Chrome with cookies enabled. Do not share QR URLs or screenshots.

## Troubleshooting and firewall

Compare these results to the current launcher. Do not assume an old address
still belongs to the laptop.

```powershell
Get-NetConnectionProfile
Get-NetIPConfiguration
Get-NetTCPConnection -State Listen -LocalPort 8765
```

A refused connection usually warrants checking the host, port and launcher.
For a timeout, confirm that both devices are on the same network, use HTTP,
avoid guest client isolation and check hotspot client restrictions or VPN
routing. A same-machine test cannot establish inbound reachability from a phone.
A 403 on /operator from Wi-Fi is intended. If /join loads but no ticket appears,
rotate QR and scan the complete new invitation. Check browser cookie settings.

During verification Wi-Fi was Public with default inbound blocking. An enabled
Public TCP program exception matched the resolved project Python executable.
No firewall or profile changes were made. Do not add a duplicate exception.
An existing broad rule is not narrowed by adding another rule.

Only if a future trusted **Private** network lacks an applicable rule and
inbound access is blocked, the following optional elevated PowerShell example
permits only the project interpreter, selected adapter, local IP, subnet and
TCP 8765. Run from the repository root. Substitute the current adapter name.
This deliberately refuses the Public profile. Do not change profiles merely
to bypass a connection problem.

```powershell
$nic = 'Wi-Fi'
if ((Get-NetConnectionProfile -InterfaceAlias $nic).NetworkCategory -ne 'Private') {
    throw 'Use only on your trusted Private network.'
}
$listener = @(Get-NetTCPConnection -State Listen -LocalPort 8765 |
    Where-Object LocalAddress -ne '127.0.0.1')
if ($listener.Count -ne 1) { throw 'Check the LAN server first.' }
$ip = Get-NetIPAddress -InterfaceAlias $nic -IPAddress $listener[0].LocalAddress -AddressFamily IPv4 -ErrorAction Stop
$exe = .\.venv\Scripts\python.exe -c "import sys,pathlib;print(pathlib.Path(sys._base_executable).resolve())"
$subnet = .\.venv\Scripts\python.exe -c "import ipaddress,sys;print(ipaddress.ip_interface(sys.argv[1]).network)" "$($ip.IPAddress)/$($ip.PrefixLength)"
New-NetFirewallRule -Name PrintFlowDemo8765 -DisplayName 'PrintFlow trusted demo' -Direction Inbound -Action Allow -Profile Private -InterfaceAlias $nic -LocalAddress $ip.IPAddress -RemoteAddress $subnet -Program $exe -Protocol TCP -LocalPort 8765 -EdgeTraversalPolicy Block
```

Remove only that optional rule after testing.

```powershell
Remove-NetFirewallRule -Name PrintFlowDemo8765
```

See [Microsoft's firewall rule parameters](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule).

## Reproducible checks

With 8765 free and the frontend built, use the project root.

```powershell
.\scripts\test-backend.cmd
.\scripts\check-frontend.cmd
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --lan --printer"
```

The browser harness uses a disposable database, synthetic PDFs and a laptop-only
LAN listener. It decodes the QR, checks session reload, blocks administration,
checks CSRF and verifies both PDF workflows. Separate ASGI tests simulate a
different customer device and disallowed peers. Only a physical phone scan
can verify camera behaviour and the actual path through the access point.

## Device verification

The developer confirmed QR onboarding and customer order submission on a
physical Samsung Galaxy M56 over a mobile hotspot. The laptop received the
same order. The end-to-end READY check was automated in Chrome only.

## Phase 07 queue access

The hotspot setup and adapter selection are unchanged. Scheduler controls,
priority assignment, metrics and all-order previews require the local desk.
The customer portal shows only the current ticket's order projections.
The developer's physical test covered onboarding, submission and laptop receipt.
The Phase 07 queue and READY verifications use disposable browser automation.

### Multiple active connections

With both Wi-Fi and Samsung USB tethering active, two default gateways may
exist. Choose the adapter sharing the phone's network. Discover the current
addresses each time. USB tethering and a Wi-Fi hotspot are different links.

```powershell
Get-NetIPConfiguration
$ip = (Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred -InterfaceAlias 'Wi-Fi' | Select-Object -First 1).IPAddress
.\scripts\start-lan.cmd $ip
```

For a laptop-only browser test, stop the server first. Set PRINTFLOW_TEST_IP
in that test terminal only. It supplies the existing manual adapter override
to the test harness. It never changes the server's trust checks.

```powershell
$env:PRINTFLOW_TEST_IP = $ip
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --lan --queue"
```

## Phase 08

Open /operator/qr on the loopback origin. LAN / enters /join. Customer list and detail
routes work on reload. Both listeners use the same process for HTTP and WebSockets.
A Live indicator means an authenticated subscription. Polling means HTTP fallback.
Use synthetic documents only. For a launcher regression select the current private
adapter, set PRINTFLOW_TEST_IP and use the --lan --queue --launcher command in SETUP.
The launcher test passes --self-test and rejects other devices. Prior intermittent LAN
timeout is unconfirmed. A stale frontend build can independently cause setup navigation
timeouts. Rebuild before testing.
