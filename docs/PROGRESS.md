# PrintFlow progress

## 2026-12-23 | Phase 01 | PASS

Windows 11 build 26300 verified. The root initially held the instructions,
docs, prompts, .gitignore and the separate reference prototype. No parent
repository existed. Initialized Git locally under the Windows owner after
the sandbox account caused an ownership mismatch. No global changes, commit
or remote. See [SETUP.md](SETUP.md) for exact paths and repeatable commands.

- Checked `git rev-parse --show-toplevel`, `git status --short`, `git remote`
  and `git check-ignore`. Expanded exclusions for local tools, secrets,
  documents, databases and build output. uv.lock, package-lock.json at root
  and in frontend, .env.example and reference/sample.pdf remain trackable.
- `Get-Command -All`, `py -0p` and version checks found multiple interpreters,
  two npm installations and system Node 25.8.1. Selected project-local
  Node 24.24.0 LTS and verified npm 11.11.0 with it. Git 2.51.0.windows.1
  and uv 0.10.7 worked. Exclusive TCP binds succeeded on 8765, 5173 and 18765.
- `uv venv --managed-python --python 3.12 .venv` selected 3.12.12.
  SQLite 3.50.4 returned 1 for an in-memory SELECT 1. Kept .venv empty.
  In .venv-reference, `uv pip install` resolved all four original pins,
  installed metadata matched 4/4 and `uv pip check` passed for 17 packages.
- From reference, `..\.venv-reference\Scripts\python.exe -E -s -B test_api.py`
  exited 0 on loopback 18765. Mono and colour passed with sample.pdf,
  including invalid input, pricing, approval, duplicate-run rejection,
  virtual PDF page counts and colour checks, deletion and missing status.
  Before/after SHA-256 comparison found zero differences across 10 files.

No blockers. Browser demo, phone and LAN checks remain unverified. There is
no new application code. Next stage is 02 Foundation, pending authorization.

## 2026-12-23 | Phase 02 | PASS

Implemented the application foundation. See [Architecture](ARCHITECTURE.md)
and [Setup](SETUP.md) for the request flow, installed versions and commands.
Root uv.lock and frontend/package-lock.json preserve the resolved dependencies.
The root environment still uses Python 3.12.12. Local Node 24.24.0 ran npm
11.11.0. No global install, Git commit, push or prototype edit was made.

| Check | Observed evidence |
| --- | --- |
| uv sync, uv lock --check --offline, uv pip check | 27 entries including the project, 26 installed packages compatible |
| scripts/test-backend.cmd | 3 pytest cases passed, Ruff lint and formatting passed on 15 files |
| scripts/backend.cmd and scripts/frontend.cmd | Both started on loopback. Duplicate launches exited 1 and left both servers running |
| npm install and npm ls --depth=0 | Dependencies installed and direct versions resolved |
| scripts/check-frontend.cmd | Strict TypeScript, ESLint and production build passed, 2246 modules transformed |
| frontend/tests/connection.mjs in Chrome | Direct and proxied GET returned identical HTTP 200 healthy PrintFlow 0.1.0 development JSON. Live UI, refresh, simulated disconnection, retry, malformed response, timeout, disabled loading button and recovery passed. No unexpected console errors on fresh run |
| Layout | Inspected 1280 x 840 and 360 x 800 screenshots. No horizontal overflow at 360 px |
| Phase 01 regression | From reference, separate Python with -E -s -B test_api.py exited 0, mono and colour passed, 10 SHA-256 hashes unchanged |
| Git | Empty index, both lockfiles and environment examples visible, real .env files, dependencies, caches and dist ignored |

Resolved an unsupported font subpath by importing the package entry point.
Updated ESLint and pinned the Lucide range, used direct HTTPX ASGI transport
to avoid a deprecated test client path, corrected test globals and formatted
line endings. npm reported an existing user config warning for allow-scripts.
No user configuration was changed.

Health refresh is manual after initial load. Chrome used an emulated mobile
viewport and controlled network failures. Real phones, LAN access and deployment
remain untested. No storage, access control, document handling, queue logic or
production launcher was added. No Phase 02 blockers. Phase 03 Storage is next
and has not started.

## 2026-12-23 | Phase 03 | PASS

Created the authorized local Phase 01-02 checkpoint
`eebbea28bdf5f151489ac6683dc58447910cb885` after staged review. Marked PDFs
binary and verified the sample blob before committing. No push. Phase 03
remains uncommitted.

Added six SQLAlchemy entities, revision 0001, UTC handling, integer INR paise,
immutable history and prices, session cleanup, job transitions, serialized
claims and startup recovery. Default database is runtime/data/printflow.db.
See [Database](DATABASE.md) for schema, decisions and limitations.

| Command or check | Result |
| --- | --- |
| uv add, uv lock --check --offline, uv pip check | SQLAlchemy 2.1.10 and Alembic 1.20.1 added, 30 installed packages compatible |
| scripts/migrate.cmd, python -m alembic current and check | 0001 (head), repeated upgrade, no new upgrade operations |
| scripts/test-backend.cmd | 102 passed in 12.06 s, Ruff clean, 25 files formatted |
| Lifecycle | 57 tests including 49 state pairs, rollback on injected event failure, two racing sessions with one claim, live and exited child process, retry limits and delayed approval |
| Storage and readiness | 42 tests covering disposable file databases, constraints, UTC, persistence, upgrade/downgrade/re-upgrade, repeated migration, unavailable schema and private paths |
| Existing API | 3 passed. Live health contract unchanged. Direct and Vite-proxied readiness returned 200 ready/connected. Missing, empty, corrupt and incomplete test databases returned 503 |
| scripts/check-frontend.cmd | TypeScript, ESLint and production build passed, 2246 modules |
| frontend/tests/connection.mjs | Chrome passed live connection, mobile, offline interception, retry, timeout, malformed response and recovery. No unexpected console errors |
| reference/test_api.py with separate interpreter and -E -s -B | Mono and colour passed, exit 0. All 10 reference hashes unchanged |

The first lifecycle run passed 54 tests with a pytest iterable deprecation.
Converted the parameter matrix to a list and split long SQL literals for Ruff.
The first complete run passed 96 tests, then six additional cases brought the
total to 102. No test assertions were relaxed. Replaced the prior local Uvicorn
process to load the new route. No destructive migration ran on development data.

Limitations include single-machine PID ownership, conservative handling of
inaccessible or reused PIDs, three explicit retries, no background expiry and
no public order API. No blockers. Phase 04 Access is next and has not started.

## 2026-12-23 | Phase 04 | PASS

Committed only Phase 03 locally at 56a0b4783fa25854363e7180d7ee560fbcd6f577
after reviewing the 25 staged files, ignored database sidecars, secrets scan
and reference integrity. Phase 04 remains unstaged. No push.

Added Argon2id operator setup, login, idle and absolute expiration, offline
password recovery, CSRF and local peer checks, separate anonymous customer
sessions, PNG generation, rotation, revocation and fragment exchange.
See [Authentication](AUTHENTICATION.md) and [QR onboarding](QR_ONBOARDING.md).

| Command or evidence | Result |
| --- | --- |
| uv lock --check --offline and uv pip check | 38 resolved including project, 37 installed compatible |
| scripts/migrate.cmd and Alembic current/check | 0002 head, no new upgrade operations. 0001 unchanged. Destructive checks used disposable files only |
| scripts/test-backend.cmd | 158 passed in 62.24 s including 102 existing and 56 new. Ruff lint and formatting clean on 33 files. Only expected head changed in the previous suite |
| scripts/check-frontend.cmd | TypeScript, ESLint and production build passed, 2248 modules |
| frontend/tests/access.mjs | Chrome setup, login, PNG display, independent tickets, 360 px mobile, rotation, rejected old code, revocation, customer logout, operator logout and denied protected routes passed with no unexpected console errors |
| frontend/tests/connection.mjs | Live health, connection, timeout, retry and mobile regression passed |
| reference/test_api.py via .venv-reference with -E -s -B | Mono and colour passed. Ten SHA-256 hashes unchanged |
| Local verification | /api/v1/ready 200 and operator/setup-status via Vite 200 configured false. No real account created |

Installed Node 24 typings after the socket check failed compilation. Explicitly
preserved the browser Host through Vite after an initial 403. Handled same-page
fragment changes after Chrome timed out retrying a rotated link. Reran both
browser workflows. Local ZXing decoding matched the generated URL. A real
phone, camera and LAN delivery remain unverified. QR redisplay after restart
requires rotation. Rate limiting is process-local. The test suite uses synthetic
credentials only. Next is Phase 05 Orders, pending authorization.

## 2026-12-23 | Phase 05 | PASS

Committed only Phase 04 locally as 5df03e4 after reviewing staged sources,
tests, lockfiles and ignored runtime data. Phase 05 remains unstaged. No push.

Customers can submit bounded PDF drafts, choose pages and copies, review a
server quotation, confirm once and cancel pending work. The operator can
filter, inspect, approve or cancel via the shared lifecycle. New private file
storage, a limited Windows probe and scheduled cleanup protect temporary data.
See [Intake](DOCUMENT_PROCESSING.md), [Pricing](PRICING.md),
[Orders](ORDER_MANAGEMENT.md) and [Setup](SETUP.md) for commands and examples.

| Verification | Result |
| --- | --- |
| uv sync --locked, uv lock --check --offline, uv pip check | 39 installed packages compatible including PyMuPDF 1.28.2 and Windows pywin32 312 |
| scripts\migrate.cmd and .venv\Scripts\alembic.exe current and check | 0003 head, 11 application tables, no schema drift. Empty and populated upgrades tested. Downgrades used disposable databases only |
| GET /api/v1/health and /api/v1/ready | healthy 0.1.0 and ready with database connected. Development operator still unconfigured |
| scripts\test-backend.cmd | 222 passed in 62.85 s, including 158 prior and 64 new cases. Ruff lint and format clean on 43 files |
| scripts\check-frontend.cmd | TypeScript, ESLint and production build passed |
| node tests/connection.mjs | Direct and proxy, disconnect, timeout, invalid response and retry passed |
| node tests/access.mjs and node tests/access.mjs --orders | Chrome desktop and 360px browser simulation passed. Separate tickets, rotation, revocation, logout, bad PDF and range recovery, INR 12 quote, approval, queued refresh, isolation and cancellation. No unexpected console errors. Redacted captures in frontend/test-results |
| .venv-reference Python -E -s -B test_api.py from reference | Mono and colour passed. All ten SHA-256 hashes unchanged |

The dependency range excludes the heavier 2.x package line. A named Windows
Job Object fixed worker initialization. Explicit fixture registration fixed
test discovery. Editing a page range now clears the old validation alert.
Injected write and commit failures verified cleanup. Concurrent confirmation
produced one order. Only the expected revision changed in the old storage test.

One local backend process, sample inputs and simulated mobile viewports only.
No physical phone test, thumbnail, payment, rendering, scheduling or real-time
updates. No blocker identified. Phase 06 virtual PDF output awaits authorization.

## 2026-12-24 | Phase 06 | PASS

Phase 05 checkpoint f0b73db30324118d50c0357af8bbba0dab34ca47 created locally.
Phase 06 remains uncommitted. No push. See [Virtual printer](VIRTUAL_PRINTER.md)
and [Windows setup](SETUP.md) for implementation, measured files and commands.

One operator-selected job reserves the printer. The bounded Windows child
renders collated colour or grayscale pages and reopens the result for checks.
The supervisor verifies ownership, atomically publishes private output and
records READY or a sanitized failure. Manual retry, operator-only download,
expiry, cleanup and a polling UI are implemented. No new dependencies.

| Verification | Observed result |
| --- | --- |
| scripts\migrate.cmd, alembic current and check | 0004 head, no schema drift, 11 application tables. Earlier revisions unchanged |
| scripts\test-backend.cmd | 251 passed in 81.85 s. 222 existing plus 29 new. Zero failures, errors or skips. Ruff checks passed, 48 formatted files |
| uv lock --check --offline and uv pip check | 39 installed packages compatible |
| scripts\check-frontend.cmd | TypeScript, ESLint and production build passed |
| node tests/connection.mjs | Live health, mobile, disconnection, timeout, invalid response and retry passed |
| node tests/access.mjs and --orders | Authentication, QR rotation, isolation, invalid inputs, quotation, approval, cancellation and logout passed |
| node tests/access.mjs --printer | Both downloads verified. Six grayscale pages in 0.493 s, 47386 bytes. Nine colour pages in 0.522 s, 4326 bytes. Customer denied download. Forced quota failure and explicit requeue passed. No unexpected console errors |
| .venv-reference Python -E -s -B test_api.py | Mono and colour passed, 10 of 10 reference hashes unchanged |
| git diff --check and git check-ignore | Clean whitespace. Both demonstration PDFs and browser captures ignored |

The historical migration test now seeds revision 0001 using its original
columns and defers the new attempt field when reading old rows. Ticket,
price, event and trigger assertions remain. The head assertion now expects
0004. Windows PID recovery uses explicit handle closure. Repeated page
references failed the 100-page test, so collation now uses full page copies.
Both 100-page checks passed without increasing resource limits.

The ignored demonstration-artifacts directory holds monochrome-six.pdf and
colour-nine.pdf. Pixel markers and a rendered contact sheet verified all
15 pages. Ten masked printer captures are in frontend/test-results.
Simulated mobile only. Grayscale is rasterized. Forms are rejected.
This is a local NTFS virtual printer with no physical printing, scheduling
or WebSockets. No blockers. Phase 07 scheduling awaits authorization.

## 2026-12-24 | Phase 06.5 | PASS - phone submission confirmed

Added scripts/start-lan.cmd, backend/lan.py and backend/app/lan_ui.py.
The selected origin reuses Phase 04 QR and cookie protections. The compiled
UI serves direct customer routes. Host, socket, subnet and Origin checks
separate customer access from the local operator. No wildcard bind or CORS.
Original development scripts and the uncommitted Phase 06 work are preserved.

- Wi-Fi on a private subnet, Public profile.
  The user confirmed this trusted demonstration network. Firewall enabled,
  inbound default block. A filtered netsh check found a Public TCP allow rule
  for the resolved project Python. No firewall or network profile changes.
- scripts/start-lan.cmd with the selected IP and explicit trust started one
  process listening on 127.0.0.1 and the selected Wi-Fi address port 8765. Vite stayed on
  loopback 5173. Local /operator and /api/v1/ready returned 200. LAN root
  redirected to /join. LAN /join and /customer returned 200. /operator,
  /api/v1/operator/orders, /docs and /openapi.json returned 403 on LAN.
- scripts/test-backend.cmd passed 272 tests in 84.65 s, including 251 prior
  and 21 additional cases. Zero failures, skips or errors. Ruff clean on
  51 files. scripts/check-frontend.cmd passed TypeScript, ESLint and build.
- Chrome connection, authentication, --orders and --printer suites passed.
  The additional --lan --printer run used disposable data on the laptop
  Wi-Fi address. QR decoding, two tickets, reload, CSRF denial, upload,
  prices, operator approval, six-page grayscale and nine-page colour output,
  failure, retry, rotation and logout passed. No unexpected console errors.
  Remote peers and spoofed headers were also simulated in ASGI tests.
- See [LAN setup](LAN_SETUP.md). Developer confirmed Samsung Galaxy M56 QR onboarding and
  order submission over a mobile hotspot. The laptop received that order.
  The phone workflow through READY was not manually verified. No commit or push. Phase 07 not started.

## 2026-12-24 | Phase 07 | PASS

Created only the local Phase 06 and 06.5 checkpoint
3aea7a49cfbdf374c83d79efb10f3d6062b70ff9. Phase 07 remains unstaged.
No push, global install or firewall change. See [Scheduling](SCHEDULING.md),
[Simulator](SIMULATOR.md) and [Setup](SETUP.md) for commands and assumptions.

Four non-preemptive policies share immutable descriptors and ranking with
the CLI. The desk has manual selection, Print Next, automatic dispatch,
pause and queue priorities. The customer sees only their own projections.
The existing printer claims and attempt checks protect all modes.
Approval and explicit retry events determine queue entry. Mode resets to
manual on restart. Only historical head assertions changed in previous tests.

| Verification | Result |
| --- | --- |
| scripts\migrate.cmd, alembic current/check | 0005 head, 12 application tables, no drift. Disposable 0004 upgrade preserved operator, session, pricing, job and document |
| scripts\test-backend.cmd | 313 passed in 209.87 seconds, including 272 existing and 41 new. 0 failed, 0 skipped, 0 errors. Ruff lint and 60 formatted files clean |
| uv lock --check --offline and uv pip check | 39 compatible installed packages |
| scripts\check-frontend.cmd | TypeScript, ESLint and production build passed |
| python -m backend.app.scheduling.simulator | FCFS mean wait 100.5 s and turnaround 142.5 s. SJF 18 s and 60 s. Both 168 s makespan and 100% utilization. Independent 6/3-page means 9 and 4.5 s |
| simulator docs/aging-example.json | Priority 1,3,2 versus aging 1,2,3. Job 2 waited 183 versus 180 seconds |
| Chrome connection, access, --orders and --printer | Passed, including existing downloads, isolation and retry |
| Chrome --queue and --lan --queue | FCFS, SJF, priority, aging preview, order positions, Print Next, automatic processing, pause and download passed. Three distinct completions 3,1,2. Additional local run used 100 ms test aging and verified unchanged NORMAL base. Eight masked queue-*.png files in frontend/test-results |
| scripts\start-lan.cmd with detected Wi-Fi address and --self-test | Disposable database, local operator and readiness 200. Customer /join and /customer 200, LAN operator queue and docs 403. Closed the test instance |
| .venv-reference Python -E -s -B test_api.py | Mono and colour passed. Ten reference hashes unchanged |
| git diff --check | Passed |

A customer-only test correctly failed to approve work. The fixture now uses
the operator for that action. Remote denial checks use each route's actual
HTTP method. Two simultaneous gateways required explicit adapter selection.
One browser LAN run timed out. A repeat with route diagnostics passed.
The LAN harness accepts PRINTFLOW_TEST_IP and always uses laptop-only testing.
The developer's earlier Samsung hotspot verification covers QR onboarding,
submission and laptop receipt only. No new physical READY claim.

Estimates exclude active and unknown future work. Projection costs O(n squared).
One process per desk. No physical printing, WebSockets or large benchmarks.
Phase 08 has not started. No known blocking issue.

## Phase 08 - PASS | 2026-12-24
Phase 07 staged and reviewed. Automatic commit review blocked the checkpoint pending renewed approval.
Baseline Chrome captures in frontend/test-results/phase-08/baseline cover setup, login, status, shared desk/QR, orders and scheduling, ticket and submission workflow. The shared QR column crowds job controls. Tall ticket panels, large controls and repeated titles push actions below the fold. Separate routes and compact ticket context planned. Added wsproto with uv.

Checkpoint e3ded22bb2f8ff7e061e8236aea1e131bca0dc69 succeeded after explicit confirmation. Added protected WebSocket transport, commit hooks, bounded subscribers, projection reuse, SPA routes and server-side filters. Verification pending.

Added desk report, local-date completion and submission metrics, preference validation and private rate overrides. No schema revision required.

Backend complete suite 323 passed in 189.67 s (313 regression, 10 new). Implemented role shell, filters, queue, reports, settings, customer tracking and live hook. Browser and responsive review pending.

Chrome orders, printer, queue, live and compiled LAN queue via --launcher --self-test passed. All seven viewport widths passed root overflow assertions. Reviewed baseline, desktop and mobile contact sheets. Compact desktop spacing and setup routing fixed. Recovery test passed backend interruption and session expiry, then revealed competing socket and HTTP redirects at logout. Added single navigation guard. Rerun pending.

### Final verification

- .venv/Scripts/python.exe -m pytest -q --tb=short reported 323 passed in 189.67 seconds, zero failures, errors or skips. Ruff lint and format checks passed on 62 files.
- uv lock --check --offline and uv pip check passed, 40 installed packages. Alembic current 0005 head, check clean. Simulator ran. Separate reference test_api.py passed mono and colour with all 10 hashes unchanged.
- scripts/check-frontend.cmd passed TypeScript, ESLint and production build after fixing a CSS slash escape caught by minification. No frontend dependency changes.
- Six final Chrome scenarios passed via tests/access.mjs. Use --orders, --printer, --queue, --live, --connection --recovery and --lan --queue --launcher separately. Full commands in SETUP.md. Both virtual outputs validated, forced failure and explicit retry passed. Separate operator and two customers saw scoped frames including processing and ready. B received generic queue updates only. Live snapshots survived offline/online, tab changes and reload. The operator and customer screens were checked for page overflow at 360, 390, 412, 768, 1024, 1366 and 1920 px.
- Forced disposable backend shutdown produced expected Vite 502 responses. The rerun passed fallback, polling stop, missed expiration, no duplicate order, stale/duplicate packet handling, session expiry and pause-and-sign-out. No unexpected console errors. Bounded queue overflow tested in process.
- Launcher verified QR decoding and LAN access restrictions in laptop-only mode. A stale compiled setup route required rebuilding. This does not establish the cause of the previous intermittent LAN timeout. No new physical device check.
- Reviewed screenshots and regenerated masked sheets under frontend/test-results/phase-08 with tests/previews.mjs. Git whitespace checks clean. Phase 08 remains unstaged. No development database reset or firewall change.
- Limitations include single-process delivery, transient notifications, HTTP only on controlled demo networks and separate SQLite and JSON writes for preferences. Browser checks used Chrome, without native iOS or Android certification. See UI_DESIGN.md, REALTIME.md and ANALYTICS.md. Phase 09 is next and has not started.

## 2026-12-25 | Phase 08.6 | PASS

- Preserved the Phase 08 working tree in ignored runtime/stabilization/before.zip. All 132 source entries matched the original hashes, including 12 untracked files. No commit, push or development database migration.
- Alembic 0006 stores desk preferences in SQLite. Legacy import runs once. Uncertain installations require operator verification in Settings before new billing. Tested rollback through GET, fresh Python process, scheduler and quote. Confirmed snapshots are preserved.
- Controlled drafts, synchronized appearance, advancing waits, idle aging updates, receipt and status separation, reporting dates, role-specific announcements and health timestamps verified. Initial overview API reads dropped from eight to four across identity, orders, queue and report.
- .venv/Scripts/python.exe -m pytest -q --tb=short passed 337 in 262.40 seconds, up from 323. Ruff lint and format passed on 66 files. uv lock --offline --check, uv pip check, fresh migration, 0005 copy upgrade and Alembic check passed.
- scripts/check-frontend.cmd and seven Chrome scenarios passed, including --stabilization and the laptop-only LAN launcher. Ten cold navigations passed without raising the timeout. Reference mono and colour passed, ten original hashes unchanged.
- See [Phase 08.6 stabilization](PHASE-08.6-STABILIZATION.md) for exact commands, measurements, intermediate failures, recovery and the pending physical phone checklist. Historical timeout cause remains uncertain. Real device verification remains separate. Phase 08.7 has not started. Phase 09 remains on hold.

## 2026-12-25 | Phase 08.7 | PASS

- Verified the 149-entry local source checkpoint and restored a private SQLite backup in memory before scripts\migrate.cmd upgraded the development database from 0005 to 0006. All 12 original data tables matched. No legacy rates file was present. Verify both prices and all four timing values in Settings before accepting new quotes.
- Separated current work and daily totals, improved login, navigation, order details, proportional queue timing, QR guidance, analytics, diagnostics and mobile tracking. Settings now displays rupees and seconds with exact integer round trips.
- .venv\Scripts\python.exe -m pytest -q --tb=short passed 337 tests. Ruff, uv, Alembic, scripts\check-frontend.cmd, seven existing Chrome scenarios and two new scenarios passed. Nine viewport sizes checked. Build grew 13,518 bytes. Prototype mono and colour passed in isolation and ten original hashes matched.
- See [Phase 08.7 review](PHASE-08.7-UI-REFINEMENT.md) for commands and evidence. Review sheets and source are in runtime/ui-review-08.7. LAN automation ran on the laptop. Hardware phone and assistive technology checks remain manual. Independent review is next. Phase 09 remains on hold.

## 2026-12-25 | Phase 08.8A | Local PASS, acceptance PARTIAL

- Before this log update, all 153 source files matched the reviewed version after accounting for four sanitized documents. Verified ZIP integrity and every source hash in runtime/private-08.8/PrintFlow-08.7-prepackaging.zip. Original reference hashes matched. No application, configuration, migration or dependency edits.
- Development SQLite remained at 0006 with clean integrity and foreign keys. Before launch the desk, operator, job and event records matched the earlier backup. Normal startup cleanup expired two READY jobs, appended two events and marked two expired outputs deleted. Original order IDs, previous events and pricing snapshots were preserved.
- The existing launcher initialized revision-zero recovery. Sign in and verify both prices and all four timing fields in Settings before quoting. No rates were saved. Database readiness is independent of pricing.
- Ran .venv\Scripts\python.exe -m pytest -q backend/tests/test_stabilization.py backend/tests/test_lan.py backend/tests/test_printer.py --tb=short with 64 passes. The synthetic runtime/demo-08.8/PrintFlow-Sample.pdf passed the upload probe and visual review. Isolated printer checks verified grayscale 1,2,3 twice and colour 1,3 twice.
- Ran scripts\start-lan.cmd on confirmed trusted Wi-Fi. Only the loopback and selected adapter listened on 8765. Health and readiness returned 200, Chrome rendered sign-in and join, LAN operator access returned 403. Recheck the adapter and rotate the QR after network changes. Synthetic files only over HTTP.
- Packaging review only. Prefer a portable folder with private Python, isolated workers, native dependencies, prebuilt UI and migrations. Keep database, spool and logs writable outside program resources. Samsung M56 acceptance, billing confirmation and phone reconnect tests remain pending. Phase 09 remains on hold.

## 2026-12-26 | Phase 08.8B | Private developer handover

- Backed up the six original commits in a verified local Git bundle and verified all 164 source files including the supplied handoff before editing. Kept the historical master branch private because of personal commit metadata and workstation paths. A separate main publication root carries the reviewed project. Use only main and the named checkpoint tag for publication.
- Reviewed the owner?s [handoff](PRINTFLOW-HANDOFF.md), compared all twelve numbered briefs and documented intermediate work, setup and source boundaries. See [Contributing](../CONTRIBUTING.md) for the project-local npm and Node bootstrap, isolated test commands and continuation workflow.
- Read-only inspection found revision 0006 and valid committed billing preferences on the original installation. Fresh clones require independent setup. No operational migration or settings change during this phase.
- .venv/Scripts/python.exe -m pytest -q --tb=short passed 337 tests in 163.10 seconds. Ruff lint and format passed on 66 files. uv lock --offline --check, uv pip check and scripts/check-frontend.cmd passed. These checks do not establish physical phone acceptance. See the delivery report for remote and fresh-clone results.
- Finish the owner?s current phone checklist before starting additional release work. Windows packaging remains on hold.
