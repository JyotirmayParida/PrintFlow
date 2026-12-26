# Phase 08.6 | Corrective engineering and stabilization

25 December 2026 • Windows 11 • Local virtual PDF output • **PASS**

## Executive summary and preservation

Both P1 failures were reproduced during the independent audit and are covered by new isolated regression tests. The six editable business values and desk name now commit together. An uncertain installation pauses new billing and provides an operator recovery form. The baseline had 323 passing backend tests. The final run passed 337. Seven Chrome scenarios and ten separate cold starts passed. The historical cause of two pre-audit browser timeouts remains unproven.

Initial HEAD was e3ded22bb2f8ff7e061e8236aea1e131bca0dc69. There were 31 modified and 12 untracked paths and no staged changes. The initial 154 files matched the audit hashes. Before edits I made runtime/stabilization/before.zip from the audit allowlist and original working files. Its 132 verified entries include all twelve untracked Phase 08 files. To recover source, extract to a separate empty folder and compare individual paths. It contains no database backup. Existing audit evidence, reference files and the development database were left alone. No commit, push, packaging, global configuration change or later phase work.

## Defect resolution matrix

Paths are relative to backend/app and frontend/src. Backend regression names refer to backend/tests/test_stabilization.py. Browser files are in frontend/tests.

| ID | Priority | Cause and prior behavior | Correction and files | Regression and status |
|---|---|---|---|---|
| D1 | P1 | JSON replacement and runtime mutation preceded SQL commit. A failed save could change prices. | services/preferences.py, api/v1/dashboard.py, models/__init__.py and 0006 persist one transaction. services/orders.py, services/pricing.py and scheduling/dispatcher.py read the database directly. | test_atomic_rates, test_race, test_upgrade_copy passed |
| D2 | P1 | Parsing malformed JSON at import prevented even health diagnostics. | main.py initializes after migration. services/preferences.py records recovery and pages/Workspace.tsx presents the operator form. | Eight test_recovery cases and interrupted import passed |
| D3 | P2 | Uncontrolled inputs kept discarded edits after refresh. | pages/Workspace.tsx separates saved and editable values, confirms discard, preserves failed saves and checks revisions. | stabilization.mjs passed, including simultaneous tabs and repeated click |
| D4 | P2 | Independent appearance selections drifted. | pages/Shell.tsx subscribes both controls to one stored preference. The system choice follows the OS media rule. | stabilization.mjs keyboard, synchronization, contrast and reload passed |
| D5 | P2 | Actual elapsed time was a static projection. | components/PrintQueue.tsx advances the server baseline with performance.now(), reconciles per entry and stops on unmount. | stabilization.mjs passed for four policies, reload and visibility |
| D6 | P3 | Initial reads preceded a second snapshot on connection. | hooks/live.ts uses the authenticated identity from page load and defers the first snapshot until socket registration or fallback. live.py registers the channel before acceptance. | Initial request counts, recovery and isolation passed |
| D7 | P3 | Current backlog and daily totals shared one heading. | api/v1/dashboard.py and pages/Workspace.tsx separate current counts, today's submissions and today's completed value. | test_calendar passed |
| D8 | P3 | A single timestamp could not identify a prior success. | hooks/useHealth.ts and components/ConnectionCard.tsx retain last success across failed checks and display the last attempt. | connection.mjs passed |
| A1 | P2 | Aging could change order without a write or a customer refresh. | live.py schedules a generic update at the next uncapped boundary. scheduling/queue.py remains authoritative. | test_boundary and stabilization.mjs passed |
| A2 | P2 | A static approval message survived subsequent states. A failed draft refresh looked like a failed submission. | components/Submission.tsx keeps a historical receipt and amount. components/Orders.tsx supplies current status. Draft refresh errors are separate. | orders, printer, live, stabilization and recovery passed |
| A3 | P3 | Customer announcements used operator wording and could cover controls. | hooks/live.ts distinguishes roles and filters duplicate packets. ui.css places phone announcements in document flow. New print hides the list during configuration. | Live browser flows and source review complete. Screen reader hardware unverified |
| R11 | P2 | Two earlier initial navigations exceeded 18 seconds. | access.mjs checks proxied readiness, warms entry and CSS transforms, records phases and checks port release. | 10/10 fresh starts passed. Prior trigger remains open |

## Database migration and failure evidence

Revision 0006 follows 0005. The new business_preferences singleton holds a revision and six integers. Monochrome and colour prices are 0–10,000,000 paise per impression. Setup is 0–86,400,000 ms. The two impression times and aging interval are 1–86,400,000 ms. A positive revision requires every value in range. The database checks types and bounds. Strict request validation rejects invalid values and unknown fields. No existing migration was edited.

- On the first migrated startup, initialize runs under BEGIN IMMEDIATE and imports a valid sibling .preferences.json without changing it. The presence of the committed row prevents another import, including after obsolete JSON becomes malformed. A failed import commit leaves the original file and no partial row. A subsequent startup can retry.
- A fresh installation without an operator, jobs or legacy file seeds environment defaults once. An existing installation with no file could have lost customized rates. It therefore requires confirmation. Invalid, empty, incomplete, wrongly typed, negative, out-of-range and unreadable legacy input also results in revision zero. Tests used an unreadable-as-file directory for the I/O error. The original data stays private and untouched.
- With revision zero, health, access, settings and prior order records remain available. The preferences GET supplies the name and recovery revision. New quotes and new confirmations return 503. Readiness measures schema connectivity independently. An authenticated operator can restore billing through Settings with a complete verified set of values.
- The preferences GET reads the name and rates in one snapshot. PUT uses the existing writer reservation, stores both and increments the revision. Two saves against the same revision yielded one success and one 409. Older clients omitting revision retain serialized last-write behavior. The dispatcher, quoting and confirmation read values from their transaction. There is no separate delayed rate cache to publish. The existing after-commit hook invalidates projections and publishes desk.updated.
- Failure injection flushed SQL then raised OSError before commit. PUT returned 503. GET retained the previous name and values. The scheduler model stayed unchanged. A fresh Python process deliberately configured with a 999 paise default read the original committed values. A new quotation still used 200 paise. No desk.updated event was emitted.
- A later valid save moved monochrome to 300 paise and the timing to 1,250 ms. Exactly one settings event was observed. A stale quote was rejected with 409, a new quote used 300 and the earlier confirmed job retained 200. Restart returned the successful settings. The upgrade-copy test migrated a disposable SQLite backup of 0005 to 0006, preserved its desk and left the source copy at 0005.

### Safe recovery

1. Stop the servers. Keep a private consistent backup of the database, sidecars, associated document storage and any neighboring preferences file. Avoid mixing backups from different installations.
2. Upgrade with scripts\migrate.cmd, start the backend and check health and readiness. If storage initialization failed, restore write access and restart.
3. Sign in locally and open Settings. If billing is paused, confirm the desk name and all six values against a reliable shop record. Enter and save them. Never guess prices. Editing JSON alone cannot override a committed recovery marker.
4. Refresh, restart and compare with a synthetic quote. Review historical prices independently. Resume automatic operation only after verification.
5. Repeated terminal write failures can keep a job in PROCESSING. Check that the original supervisor exited and restore storage before restarting. Recovery marks abandoned work FAILED. Review the output before explicit retry. Never reset the database or manually replay an uncertain print.

## Queue, receipts and reporting

The initial synthetic browser experiment used a 14-second interval and two real approvals several seconds apart. The engine changed from 2,1 to 1,2. The customer still showed the newer job first at projected position 1 and the overview made no new queue read. An initial attempt to change an event timestamp was rejected by the immutable history constraint. The reproduction used elapsed time instead. That protection remains intact.

The deterministic test used NORMAL at 0 s and HIGH at 10 s, interval 60 s. The observed orders were 2,1 at 59.999 s, 1,2 at 60 s, 2,1 at 70 s and 1,2 at 120 s. Earlier entry wins ties. The shared timer sends queue.updated without job data, with a 500 ms minimum delay to coalesce nearby changes. Viewers retrieve only authorized data. The browser saw the overview and customer projection change together while a second customer's order list remained empty. The one-second elapsed display tick makes no HTTP request. Visibility and reconnect trigger authoritative synchronization. The simulated projection excludes active work and future arrivals.

A successful submission now shows a receipt, order link and original financial amount. The live status card handles subsequent events. Chrome verified double confirmation, a failed follow-up draft request, cancellation, approval, processing events, READY, failure, retry, session expiry and reconnect. The repeated draft/quote pair resolves to its original job. For an ambiguous response, inspect My orders before uploading again. The client preserves the submitted amount even if draft refresh fails. The mobile toast stays in document flow. The notification log and status region remain available.

Reports use the shop computer's local calendar and UTC storage. Pending, queued and ready are current workload across dates. Submitted today uses creation time. Completed value today sums pricing snapshots by completion date. Status and mode distributions describe the current state of orders submitted in the selected range. Completed count, value, impressions and successful-attempt timings follow completion dates, including subsequently expired output. Completed value is independent of payment collection. The midnight fixture covered a prior-day submission retried and completed today, a cancellation, an expired order and an empty period.

## Initial request comparison

| Operator page | Identity | Orders | Queue | Report |
|---|---:|---:|---:|---:|
| Overview, before → after | 2 → 1 | 2 → 1 | 2 → 1 | 2 → 1 |
| Orders, before → after | 2 → 1 | 2 → 1 | 2 → 1 | 0 → 0 |

Initial API GETs exclude document navigation, setup status, CSRF and socket handshakes. An early counter included the HTML route ending in /orders. The API logs separated it from the two original JSON reads. The final assertion filters API paths. Authentication still takes place on page load and the socket validates the session separately. Reconnect rechecks identity and CSRF, retrieves missed state and stops fallback polling. The hook avoids refresh requests while offline.

## Browser cold starts

Each --cold run used a new database, backend and Vite processes, fresh optimizer directory and new Chrome session. Each exercised the affected initial navigation through registration, sign-in and first live connection. Full order submission ran separately with --orders. All values are milliseconds. Startup excludes migrations. Ready measures the proxied readiness request, assets covers explicit transforms of the entry and two stylesheets, and navigation includes remaining browser resources. Setup measures time to form visibility after navigation. Identity starts on sign-in. Socket measures identity response to Live. Teardown checks both ports by rebinding after shutdown.

| Run | Startup | Ready | Assets | Navigation | Setup | Identity | Socket | Teardown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|1|4233|372|454|8463|609|450|286|831|
|2|3439|294|315|1244|496|403|247|695|
|3|3720|313|304|687|536|454|269|627|
|4|3160|322|301|1078|518|472|267|656|
|5|3825|253|582|886|523|448|274|652|
|6|3281|336|286|557|484|418|246|592|
|7|4009|317|343|1187|577|436|291|705|
|8|4331|378|434|1236|514|449|319|677|
|9|3830|331|304|916|503|412|274|642|
|10|3735|328|297|1143|516|446|276|702|

10/10 passed with the original 18-second timeout. Some other checks overlapped these runs. The earlier test began navigation after the listener bound without verifying the proxy or initial transforms. The new checks remove that uncertainty. No definitive explanation for the two historical timeouts was established.

## Regression evidence and unresolved risks

| Check | Final result |
|---|---|
| Backend | 337 passed in 262.40 seconds, zero failures, errors or skips. Baseline 323, increase 14 |
| Ruff | Lint passed, 66 files formatted |
| uv | Offline lock check resolved 41 packages, 40 installed packages compatible |
| Alembic | Fresh database reached 0006 head, no metadata drift. Upgrade copy, repeated startup, failed import and migration cycle passed |
| Frontend | TypeScript strict compilation, ESLint and production build passed. Existing npm allow-scripts configuration warning remains |
| --orders | Registration, login, QR, joining, invalid PDF and range handling, copies, price, submission, approval, customer isolation and cancellation passed |
| --printer | Six mono pages in order 1,2,3,1,2,3 (47,386 bytes), nine colour pages in order 2,5,8 repeated three times (4,326 bytes), forced failure and explicit retry passed |
| --queue | Four policies, manual dispatch, automatic mode, pause, download and three distinct completions passed |
| --live | Created, approved, processing and ready frames, scoped notifications, tab change, offline recovery, reload and seven widths passed |
| --connection --recovery | Health attempt and success timestamps, timeout, retry, interrupted server, fallback, stale packets, expiry, reconnect and sign-out passed |
| --stabilization | Request counts, unsaved edits, conflict, rejected save, double click, secondary refresh failure, idle projections and timers passed. Keyboard and OS theme switching passed. Main ink on paper contrast was 14.24 to 1 dark and 17.85 to 1 light in desktop and mobile Chrome |
| --lan --queue --launcher | Compiled laptop-only Windows launcher passed. Decoded QR matched selected customer origin and credential. Operator denial, CSRF, synthetic PDF workflow, download and three completions passed |
| Reference | Isolated copy ran test_api.py under .venv-reference. Mono and colour passed. All ten original SHA-256 hashes matched |

The full suite includes authentication, pricing, concurrency, persistence, scheduler, worker interruption, failed publication, active-worker protection and restart. The new repeated-write test observed one successful approval and a competing 409. READY and both subsequent FAILED writes were deliberately rejected. No output remained, duplicate dispatch returned 409 and active ownership prevented recovery. Simulating a departed owner allowed one FAILED recovery. The existing process test separately checks a real child exiting. Persistent write failure can require stopping the original process and restarting after storage repair. No automatic replay is attempted.

Earlier attempts are relevant to interpretation. The first full run passed 336 cases and failed one new fixture because it dated an approval in the future. Both timestamps were moved into the past and a successful priority update is now asserted. An offline refresh caused a Chrome console error and was corrected. A hot reload interrupted a queue run. A port collision required serial browser execution. The original test timeout and console assertions remain enforced. The focused browser helper initially counted the Orders HTML page and misread three-digit CSS white. Both measurement defects were corrected. All named scenarios subsequently passed. Expected proxy failures occurred while the disposable backend was intentionally stopped.

Remaining limits include a single local application process, transient events, controlled synthetic-only HTTP demonstrations, unverified physical phone behavior and incomplete accessibility certification. The contrast test samples the main ink and paper colors. It does not cover every UI control. No deployment, power-loss trial or load benchmark was performed. Phase 08.7 is ready for separate review and authorization. Phase 09 remains on hold.

## File inventory relative to the checkpoint

- Added backend/app/services/preferences.py, backend/migrations/versions/0006_preferences.py, backend/tests/test_stabilization.py, frontend/tests/stabilization.mjs and this report.
- Updated backend/app/api/v1/{dashboard,orders,scheduler}.py, db/session.py, live.py, main.py, models/__init__.py, scheduling/{dispatcher,queue}.py and services/{orders,pricing}.py under backend/app.
- Updated backend/tests/test_{live,orders,printer,storage}.py for persistence, actual committed price changes and migration head checks.
- Updated frontend/src/components/{ConnectionCard,Orders,PrintQueue,Submission}.tsx, hooks/{live,useHealth}.ts, pages/{Shell,Workspace}.tsx and ui.css under frontend/src.
- Updated frontend/tests/{access,connection,orders,printer,realtime}.mjs, README.md and docs/{ANALYTICS,ARCHITECTURE,DATABASE,PROGRESS,REALTIME,SCHEDULING,SETUP,VIRTUAL_PRINTER}.md. Existing Phase 08 changes in other paths remain unstaged.

## Verification commands

Windows PowerShell from the project root with Python 3.12.12, project Node 24.24.0 and npm 11.11.0. These are the commands used for verification, with logging redirection omitted. Use a new empty directory for the prototype copy on rerun. All browser commands create temporary installations and must run serially. The laptop launcher uses the active trusted Wi-Fi adapter.

~~~powershell
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:UV_CACHE_DIR="$PWD/.uv-cache"
$env:Path="$PWD/.tools/node-lts/node_modules/node-win-x64/bin;$env:Path"
$p='.venv/Scripts/python.exe'
$s="$PWD/runtime/stabilization"
uv lock --offline --check
uv pip check
& $p -m pytest -q backend/tests/test_live.py backend/tests/test_storage.py --tb=short
& $p -m pytest backend/tests/test_stabilization.py::test_boundary -q --tb=short
& $p -m pytest -q --tb=short
& $p -m ruff check backend scripts --output-format concise
& $p -m ruff format --check backend scripts
$env:PRINTFLOW_DATABASE_PATH="$s/fresh.db"
& $p -m alembic upgrade head
& $p -m alembic current
& $p -m alembic check
Remove-Item Env:PRINTFLOW_DATABASE_PATH
.\scripts\check-frontend.cmd
cmd.exe /d /c "call scripts\select-node.cmd && cd frontend && node node_modules\typescript\bin\tsc --noEmit && node node_modules\eslint\bin\eslint.js ."
$ref="$PWD/.venv-reference/Scripts/python.exe"
Copy-Item -LiteralPath reference -Destination "$s/prototype" -Recurse
Push-Location "$s/prototype"
& $ref -E -s -B test_api.py
Pop-Location
$env:PRINTFLOW_TEST_IP=(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred -InterfaceAlias 'Wi-Fi' | Select-Object -First 1).IPAddress
Push-Location frontend
foreach ($i in 1..10) { node tests/access.mjs --cold }
node tests/access.mjs --orders
node tests/access.mjs --printer
node tests/access.mjs --queue
node tests/access.mjs --live
node tests/access.mjs --connection --recovery
node tests/access.mjs --stabilization
node tests/access.mjs --lan --queue --launcher
Pop-Location
git diff --check
git status -su
~~~

Ruff check --fix and format also ran during implementation. No packages were upgraded.

## Manual application verification after backup

Use two fresh PowerShell terminals at the project root. These commands are for the actual installation and were intentionally excluded from isolated migration tests.

~~~powershell
# Terminal 1
.\scripts\migrate.cmd
.\scripts\backend.cmd
~~~

~~~powershell
# Terminal 2
Invoke-RestMethod http://127.0.0.1:8765/api/v1/health
Invoke-RestMethod http://127.0.0.1:8765/api/v1/ready
.\scripts\frontend.cmd
~~~

Visit http://127.0.0.1:5173/operator/settings after signing in. Confirm saved values and check both appearance controls. Use a disposable installation for rate changes and failed-write testing. Verify stale quotes require review, observe a queued wait increase and inspect a virtual PDF download.

### Physical smartphone checklist, pending

1. Stop the development servers. Put both devices on a private controlled hotspot. Use only synthetic PDFs.
2. Run .\scripts\start-lan.cmd on the laptop. Confirm the customer address matches the current adapter. Open the operator UI locally and generate a fresh QR.
3. Scan with the phone. Verify the address, join and check that the phone cannot open the operator route. Keep the QR private.
4. Upload a sample, choose pages and copies and check the quotation. Confirm once. Cancel one job and approve another.
5. Observe queue aging and processing, background the phone and reconnect. Check the virtual output on the laptop. End both sessions, revoke the QR and stop the launcher.

## Student explanation

The shop name and prices share one save. If the database rejects it, the previous prices remain in force. The browser advances the elapsed clock locally. The backend decides when priority changes could affect queue order. The receipt records the submission and the order card shows what is happening now.

## Viva questions and answers

1. **Why did atomic file replacement fail to protect billing?** SQLite could still reject the separate name transaction after the file changed.
2. **Why use BEGIN IMMEDIATE?** SQLite reserves the writer before reading mutable state, serializing competing saves.
3. **What does the revision detect?** A stale form can be rejected before overwriting a newer change.
4. **Why preserve invalid JSON?** Operators may need it to reconstruct verified values. Guessing rates could misprice orders.
5. **Why retain price snapshots?** A later price update must leave the accepted amount unchanged.
6. **How is double submission handled?** The UI guards concurrent clicks. The backend resolves a consumed draft and matching quote to the original job.
7. **How can an idle queue change?** An older job gains effective priority when elapsed time crosses an aging interval.
8. **Why use a monotonic clock?** It measures elapsed time independently of calendar changes. The server supplies the initial duration.
9. **Why refresh after reconnect?** Notifications are transient and a client may miss state changes while offline.
10. **Why avoid automatic retry after a crash?** The previous operation may have finished before the final database write. Explicit review reduces duplicate output risk.
