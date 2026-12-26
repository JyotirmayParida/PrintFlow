# PrintFlow environment on Windows

Use a writable checkout on Windows 11 x64. Run commands from the folder containing AGENTS.md.
See [Contributing](../CONTRIBUTING.md) for the shortest fresh-clone procedure.

## Tool selection

The original workstation used Git for Windows 2.51.0 and uv 0.10.7.
Use Git, uv and a working npm.cmd on PATH for bootstrap. The project selects
Python 3.12.12 in .venv, Node 24.24.0 in .tools/node-lts and npm 11.11.0 in
.tools/npm-pinned. scripts/select-node.cmd checks both versions. The separate
.venv-reference is optional for historical prototype checks. Leave system
Python, Anaconda and system Node installations alone.

## Fresh setup

Check the boundary using `git rev-parse --show-toplevel`. Run `git init` as the
workspace owner only if there is no repository here or above it. This copy
already has a local repository. No remote or Git security exception is needed.
First-time downloads require network access. Run the environment creation
commands once on a fresh copy. Reuse existing compatible environments.

```powershell
git --version
uv --version
Get-Command git,uv,npm.cmd -All
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$PWD\.uv-python"
uv venv --managed-python --python 3.12.12 .venv
uv venv --managed-python --python 3.12.12 .venv-reference
uv pip install --python .venv-reference\Scripts\python.exe -r reference\requirements.txt
uv pip check --python .venv-reference\Scripts\python.exe
$env:npm_config_cache = "$PWD\.tools\npm-cache"
npm.cmd install --prefix .tools\node-lts --no-save --no-package-lock --ignore-scripts --no-audit --no-fund node-win-x64@24.24.0
npm.cmd install --prefix .tools\npm-pinned --no-save --no-package-lock --ignore-scripts --no-audit --no-fund npm@11.11.0
```

The audit used selectors 3.12 and node-win-x64@24 for discovery. The commands
above pin the versions they selected. The prototype dependencies are isolated
in .venv-reference. The four published pins resolved exactly from
the package index. FastAPI 0.141.1, Uvicorn 0.52.1, PyMuPDF 1.26.6 and
ReportLab 4.4.10 matched the installed metadata. All 17 packages passed
`uv pip check`. Transitive versions may change on a fresh resolution.

## Each new PowerShell session

```powershell
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$PWD\.uv-python"
$env:npm_config_cache = "$PWD\.tools\npm-cache"
$nodeDir = "$PWD\.tools\node-lts\node_modules\node-win-x64\bin"
$env:Path = "$nodeDir;$env:Path"
node -p "process.execPath+' '+process.version+' '+process.release.lts"
$npmCli = "$PWD\.tools\npm-pinned\node_modules\npm\bin\npm-cli.js"
node $npmCli --version
.\.venv\Scripts\python.exe -I -c "import sys, sqlite3; print(sys.executable, sys.version, sqlite3.sqlite_version)"
```

Use `node $npmCli` for npm commands with local Node. The system npm.cmd
can select its adjacent Node 25. These settings expire when PowerShell closes.
No activation script, global PATH edit or execution policy change is needed.

## Repeat the backend check

The three loopback TCP binds succeeded during the audit. Availability can
change. If a bind fails, identify the listener before running the test.

```powershell
foreach ($port in 8765,5173,18765) {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,$port)
    try {
        $listener.ExclusiveAddressUse = $true
        $listener.Start()
        "$port free"
    } finally { $listener.Stop() }
}
$env:PRINTFLOW_IP = '127.0.0.1'
Push-Location reference
try {
    ..\.venv-reference\Scripts\python.exe -E -s -B test_api.py
    if ($LASTEXITCODE -ne 0) { throw 'Prototype API test failed' }
} finally { Pop-Location }
```

The test starts its own server on 18765 and uses only sample.pdf.
Expect `mono passed` and `colour passed`. The flags isolate Python from user
packages and Python environment overrides and prevent bytecode writes.
No standalone launcher, browser, phone or physical printer is required.
There are no remaining Phase 01 blockers.

## Application dependencies and development

After fresh setup, install from the two lockfiles in the root PowerShell session.
These commands reuse .venv. npm ci recreates only the frontend dependency tree.

```powershell
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$PWD\.uv-python"
uv sync --locked
.\scripts\install-ui.cmd
```

Installed versions are FastAPI 0.168.4, Uvicorn 0.58.0, Pydantic Settings
2.16.4, pytest 9.2.0, HTTPX 0.29.0 and Ruff 0.17.8. React and React DOM
19.3.1 use Vite 8.4.5, plugin-react 6.4.0, TypeScript 5.9.3, Tailwind CSS
and its Vite plugin 4.3.5, Lucide React 1.96.0 and Inter Variable 5.3.2.
ESLint 10.17.0, typescript-eslint 8.77.0 and Playwright Core 1.66.1 support checks.

Configuration is optional. Use the root .env.example for PRINTFLOW_ENVIRONMENT
(development, test or production) and frontend/.env.example for
VITE_HEALTH_TIMEOUT_MS (1 to 60000 milliseconds, default 5000). Copy examples
to .env in the corresponding directory if needed. VITE_ values are public.
Restart servers after changes. No keys or external API accounts are used.

### Database setup

SQLAlchemy 2.1.10 and Alembic 1.20.1 use the built-in SQLite driver.
After uv sync, run the migration before starting the backend.

```powershell
.\scripts\migrate.cmd
.\.venv\Scripts\python.exe -m alembic check
```

The default file is runtime/data/printflow.db. The optional root .env setting
PRINTFLOW_DATABASE_PATH must point to a private local file. Use the same setting
for migrations and the server. Revision 0001 seeds the active desk and 0002 adds access tables. Revision 0003 adds drafts. Repeating
the upgrade preserves data. Never downgrade a working database for testing.
See [database design](DATABASE.md) for recovery and isolated migration checks.

Run `.\scripts\backend.cmd` and `.\scripts\frontend.cmd` from the project root
in separate terminals. Scripts select the runtime inside their local process.
Use Ctrl+C in the owning terminal to stop a server. Restart the backend after
Python edits. If a port is occupied, inspect the owning process first.

| URL | Purpose |
| --- | --- |
| http://127.0.0.1:5173/ | Application |
| http://127.0.0.1:5173/api/v1/health | Vite proxy |
| http://127.0.0.1:8765/api/v1/health | Direct API |
| http://127.0.0.1:8765/api/v1/ready | Database connectivity and schema, 200 or 503 |
| http://127.0.0.1:8765/docs | Development Swagger UI, default assets use a CDN |
| http://127.0.0.1:8765/openapi.json | Local development schema |

### Verification

```powershell
.\scripts\test-backend.cmd
.\scripts\check-frontend.cmd
# With both servers running in development and Chrome installed
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --connection"
```

The browser check compares real responses, captures desktop and mobile views
in ignored frontend/test-results, and intercepts individual requests to simulate
failure, invalid JSON shape and timeout. Retry uses the real API. Run the
prototype regression separately using the Phase 01 backend check above.
The build output is in frontend/dist. Production hosting is outside Phase 02.

## Phase 04 setup and verification

Use the locked installation above, including the frontend npm ci script.
Argon2-cffi 25.1.0 hashes passphrases. qrcode 8.3.1 and Pillow 13.0.0 render
PNG codes locally. The development dependency zxing-cpp 3.2.2 decodes the
actual image in tests. @types/node 24.19.5 provides Vite socket typings.
Run scripts\migrate.cmd to reach 0006. Keep the default loopback configuration.

Open http://127.0.0.1:5173/operator and follow [Authentication](AUTHENTICATION.md).
The root .env.example lists PRINTFLOW_OPERATOR_SECONDS, PRINTFLOW_IDLE_SECONDS,
PRINTFLOW_CUSTOMER_SECONDS, PRINTFLOW_QR_SECONDS and PRINTFLOW_CUSTOMER_ORIGIN.
Durations are positive integers. Restart after editing .env. Before changing
the customer origin read [QR onboarding](QR_ONBOARDING.md).

Run from a root PowerShell terminal. The access harness starts its own servers. The access check starts separate test servers on
15173 and 18766, uses an isolated temporary SQLite file and synthetic credentials,
and masks private content in frontend/test-results. Both checks use installed Chrome.

```powershell
.\scripts\test-backend.cmd
.\scripts\check-frontend.cmd
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --connection"
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs"
```

## Phase 05 verification

Stop any previous backend before upgrading. From the project root in PowerShell
with the local tools installed, run

```powershell
$env:UV_CACHE_DIR="$PWD\.uv-cache"
$env:UV_PYTHON_INSTALL_DIR="$PWD\.uv-python"
uv sync --locked
.\scripts\migrate.cmd
.venv\Scripts\alembic.exe current
.venv\Scripts\alembic.exe check
.\scripts\test-backend.cmd
.\scripts\check-frontend.cmd
```

Run .\scripts\backend.cmd and .\scripts\frontend.cmd in separate terminals.
With both running and Chrome installed, use a third terminal.

```powershell
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --connection"
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs"
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --orders"
```

Run access suites sequentially. They use temporary databases and separate
loopback ports. Masked screenshots stay in ignored frontend/test-results.
PyMuPDF 1.28.2 reads PDFs locally. Windows pywin32 312 limits the probe with
a Job Object. Uploads send raw application/pdf without a multipart dependency.
See .env.example for limits, rates in paise and lifetimes in seconds. Restart
after settings changes. Keep the database and adjacent .files directory private
and together when moving a stopped installation. See [PDF intake](DOCUMENT_PROCESSING.md).

## Phase 06 virtual printer

Use Windows 11, local NTFS, one backend and the existing locked packages.
Stop the old backend, run .\scripts\migrate.cmd and verify 0006 with
.\.venv\Scripts\alembic.exe current. Start the servers as above.
The print settings are in .env.example. Restart after changes.

Run the following from the repository root with Chrome installed, separately
from the other access suites.

```powershell
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --printer"
```

The script uses a temporary database and a reduced test-only quota to provoke
one recoverable failure. It replaces the two synthetic downloads in ignored
demonstration-artifacts and writes masked captures under frontend/test-results.
See [Virtual printer](VIRTUAL_PRINTER.md) for the desk walkthrough.

## Phase 06.5 trusted LAN demo

Use .\scripts\start-lan.cmd instead of the development servers for smartphone
testing. It builds the UI and serves the desk at http://127.0.0.1:8765/operator
and the customer portal on the selected private IP. The customer origin is
set for this process only. See [LAN setup](LAN_SETUP.md) for opt-in, adapter
selection and test commands. No new dependencies or database migrations.

## Phase 07 commands

Stop the previous backend. From the repository root run

```powershell
.\scripts\migrate.cmd
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe check
.\scripts\test-backend.cmd
.\scripts\check-frontend.cmd
.\.venv\Scripts\python.exe -m backend.app.scheduling.simulator
.\.venv\Scripts\python.exe -m backend.app.scheduling.simulator docs\aging-example.json
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --queue"
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --lan --queue"
```

The LAN test requires an active private IPv4 adapter and port 8765 free.
With multiple gateways set PRINTFLOW_TEST_IP as in [LAN setup](LAN_SETUP.md).
Start scripts\start-lan.cmd for the hotspot or start the two local servers
as above. The initial mode is manual. Timing assumptions are listed in
.env.example. See [Scheduling](SCHEDULING.md) for policy and pause semantics.

## Phase 08 live interface

From the root in PowerShell, use the existing Python 3.12 environment and local Node selector.

~~~powershell
$env:UV_CACHE_DIR = "$pwd\.uv-cache"
uv sync --locked
.\scripts\migrate.cmd
.\scripts\check-frontend.cmd
.\scripts\backend.cmd
~~~

In a second root terminal run .\scripts\frontend.cmd and open http://127.0.0.1:5173/.
The status card is at /operator/status after login. Use the existing install-ui script
if node_modules is missing. wsproto supplies Uvicorn WebSocket transport. No extra
frontend package is needed. Keep Vite loopback-only.

Revision 0006 keeps shop name, policy, pricing and simulation values in SQLite.
Stop the desk and make a consistent private backup of the database, its sidecars,
document directory and any neighboring .preferences.json before upgrading.
Run scripts\migrate.cmd from the root, then scripts\backend.cmd. On first startup
a valid legacy file is imported without changing it. Existing installations with
missing or invalid legacy rates must sign in and enter verified amounts and timings
in Settings. New quotes and confirmations stay paused until this succeeds.
Once initialized, the SQLite values take precedence on every restart. Environment
rates seed only a fresh installation. See [Stabilization](PHASE-08.6-STABILIZATION.md).

Run these from the root with test ports free. Browser fixtures create temporary databases,
use installed Chrome and start their own servers. Run serially. For LAN use only your
intended adapter, substituting its name if necessary.

~~~powershell
.\scripts\test-backend.cmd
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --orders"
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --printer"
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --queue"
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --live"
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --connection --recovery"
$env:PRINTFLOW_TEST_IP=(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred -InterfaceAlias 'Wi-Fi' | Select-Object -First 1).IPAddress
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node tests\access.mjs --lan --queue --launcher"
~~~

The current harness writes masked captures to frontend/test-results/phase-08.7. The historical previews script needs local Phase 07/08 artifacts excluded from Git.
