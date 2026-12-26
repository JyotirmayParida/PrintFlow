# PrintFlow 08.7 | Campus desk UI review

25 December 2026 · Ready for independent review · Phase 09 on hold

## Preservation and local setup

The starting tree at e3ded22 included 44 modified and 17 untracked files. The private checkpoint at `runtime/private-08.7/before.zip` has 149 entries including the loose sources, migration, instructions and locks. ZIP integrity and content checks passed. It excludes runtime state and the unchanged reference prototype. Preserve this archive separately from the sanitized review copy.

With the application stopped, the configured SQLite file at `runtime/data/printflow.db` was at 0005. A SQLite backup at `runtime/private-08.7/db-backup/printflow.db` restored successfully into memory. After `scripts\migrate.cmd`, the database reported 0006. Integrity and foreign key checks passed. Row digests matched for all 12 pre-existing data tables, including account, desk and orders. No data reset, new migration or backend change was needed.

**Billing requires operator verification.** The configured installation had no legacy preferences file. At startup the existing recovery path requires verified mono and colour prices, both service times, printer setup time and aging interval in Settings. Confirm the values with the desk before saving. A healthy database alone cannot authorize new quotes. No real rates were supplied or guessed. All UI tests used separate disposable installations.

## Design decisions

The previous desktop mixed today's completed value with open work. The customer view had a crowded horizontal tracker, the timeline gave very short jobs extra width, and operators had to enter paise and milliseconds. Changes build on the existing React shell, local Inter fonts, Lucide icons, PrintFlow mark, routes and WebSocket cache.

- Shared CSS tokens and rules cover navy text, teal actions, surfaces, status colours, spacing, type, corners, shadow, focus, hover, disabled feedback and reduced motion. Light, dark and system themes share controls.
- Setup and login keep the existing credential policy and add password visibility and guidance. The compact sidebar uses a modal navigation dialog, focus return, Escape dismissal and scroll locking.
- Overview separates the four current counts from today's submissions, completions and completed order value. The operator computer's calendar date defines the request. Completed value says nothing about payment collection. Recent orders, active work and scheduling links stay together.
- Orders retain filters, sorting, pagination, approval, retry and output actions. Narrow layouts use cards. The detail drawer exposes full names, pricing, activity and actions. QR Manager reserves a white square during loading and explains local versus LAN joining. System Status separates the latest attempt from the last success and offers retry.
- Queue uses the server's projected sequence. FCFS favours arrival order, SJF short work, priority urgent work and aging increases the effective priority of waiting jobs. Actual elapsed time, simulated service and projected delay have separate labels. Timeline weights are duration in milliseconds without artificial minimums. Tiny spans can disappear below one pixel, so the list gives exact intervals and job identities. Analytics shows measured PDF render time separately.
- Analytics keeps submission-day and completion-day scopes separate. Labelled zero-based bars show daily volume, completed value, present status and print mode. Exact amounts and counts remain available as text. No synthetic trends, tracking services or additional chart dependencies.
- The phone flow separates New print from My orders, keeps the ticket compact and guides PDF selection, page ranges, copies, quote and confirmation. Confirmed price belongs to the historical receipt. Live tracking handles queue movement, cancellation and failure separately. Customer notifications sit in document flow to avoid covering actions.
- Preferences is extracted from Workspace. Decimal digits are padded and shifted before integer conversion. Two price digits and three time digits are supported after the decimal. An unchanged form disables save. Refresh, rejected writes, concurrent edits and billing recovery retain operator control. The backend remains authoritative for prices, dispatch and revisions.

## Verification

| Check | Result |
| --- | --- |
| Python | 337 passed in 200.77 s. Ruff lint and format passed on 66 files. Offline lock check resolved 41 packages, uv checked 40 installed packages. Disposable Alembic upgrade and check passed. |
| Frontend | Strict TypeScript, ESLint and production build passed. Existing npm user setting allow-scripts produced a warning. No configuration or dependency change. |
| Output size | Whole dist, uncompressed, 528,315 → 541,833 bytes (+13,518, 2.56%). JS 277,781 → 284,191. CSS 29,501 → 36,609. Local font and static assets unchanged. These are disk sizes, not network timings. |
| Initial reads | One each for identity, orders, queue and report on Overview. Three on Orders, which skips report. |
| --orders | Invalid PDF and range, overlapping range, quotation, approval, cancellation, distinct tickets and customer history passed. |
| --printer | Generated PDF pages 1,2,3 twice and 2,5,8 three times. Verified downloads, failure and controlled retry. |
| --queue | All four policies, manual next, automatic dispatch, pause and three distinct completions passed. |
| --live | Customer isolation, event updates, status, receipt, proportional timeline, disconnect, recovery and reload passed. A duplicate Live label initially broke a selector. The rerun targets the connection indicator. |
| --connection --recovery | Repeated events, interruption, fallback, reconnect, polling stop and session expiry passed. |
| --stabilization | Read counts, appearance, rejected and competing saves, duplicate submission protection, elapsed clocks and aging passed. |
| --lan --queue --launcher | Laptop test using existing launcher, QR decoding, separate origins, customer reload, operator denial, CSRF rejection and dispatch passed. |
| --polish | Health check held in flight, disabled refresh, injected 403 and successful retry. Empty report, customer tabs, unit conversion, long names, focus and boundaries passed. |
| --stress | 12 queued jobs, eleven 1 ms weights and one 86,400,000 ms weight. Checked sequence, 683 × 384 reflow and 2× CSS zoom at 1366 × 768 on queue and customer pages. |
| Prototype | Mono and colour passed on a disposable copy with the reference environment. All ten original SHA-256 values match the earlier audit. |

Settings persisted ₹99,999.99 and ₹0.01 as 9,999,999 and 1 paise. Times of 0.001, 6.125, 0 and 60.005 seconds returned 1, 6125, 0 and 60005 ms. All six fields matched on reload. Extra precision, a negative time and a price over the limit were rejected. A large quote displayed ₹299999.97. Test values are synthetic.

| CSS viewport | Overview and customer history | Settings and quote | Compact keyboard menu |
| --- | --- | --- | --- |
| 320 × 568 | Pass | Pass | Pass |
| 360 × 800 | Pass | Pass | Pass |
| 390 × 844 | Pass | Pass | Pass |
| 412 × 915 | Pass | Pass | Pass |
| 768 × 1024 | Pass | Pass | Pass |
| 1024 × 768 | Pass | Pass | Desktop layout |
| 1366 × 768 | Pass | Pass | Desktop layout |
| 1536 × 864 | Pass | Pass | Desktop layout |
| 1920 × 1080 | Pass | Pass | Desktop layout |

Chrome checked document overflow on all four views and control boundaries on Settings and the quote with reduced motion emulated, a long shop name and a 111-character filename. Keyboard checks included Enter, Tab containment, Escape, opening the drawer and focus restoration after both dismissal methods at 320 px. Target is WCAG 2.2 AA. No formal conformance, screen-reader audit, native toolbar zoom test, cross-browser guarantee or physical phone result is claimed.

## Reproduction

Run these from the project root in PowerShell. Use the disposable database procedure from the stabilization report for migration checks. The browser harness creates separate synthetic installations. Keep ports free and use the LAN scenario only on a controlled network.

```powershell
uv lock --offline --check
uv pip check
.\.venv\Scripts\python.exe -m pytest -q --tb=short
.\.venv\Scripts\ruff.exe check backend scripts
.\.venv\Scripts\ruff.exe format --check backend scripts
.\scripts\check-frontend.cmd
$env:Path="$PWD\.tools\node-lts\node_modules\node-win-x64\bin;$env:Path"
Push-Location frontend
foreach ($case in 'orders','printer','queue','live','stabilization','polish','stress') {
  node tests/access.mjs "--$case"
}
node tests/access.mjs --connection --recovery
$env:PRINTFLOW_TEST_IP=(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred -InterfaceAlias 'Wi-Fi' | Select-Object -First 1).IPAddress
node tests/access.mjs --lan --queue --launcher
Pop-Location
```

## Review files and manual phone check

In `runtime/ui-review-08.7`, compare **PrintFlow-Before-After-08.7.png** (08.6 left and 08.7 right) with **PrintFlow-Desktop-Review-08.7.png** and **PrintFlow-Mobile-Review-08.7.png**. The before and after folders contain full-size captures from comparable synthetic runs. Separate scenarios use different example documents and timestamps. Navy masks hide sensitive fields. The health-error image uses an injected failure. The source ZIP excludes reference PDFs and local tools. Browser tests require the original read-only sample fixtures alongside the source.

1. For local development run `.\scripts\backend.cmd` and `.\scripts\frontend.cmd` in separate terminals. Open http://127.0.0.1:5173/operator and verify Settings. Stop both with Ctrl+C before LAN mode.
2. Connect laptop and phone to a trusted private network. Run `.\scripts\start-lan.cmd` at the root. Open http://127.0.0.1:8765/operator on the laptop. Verify the selected network and generate or rotate the QR. HTTP is unencrypted. Use synthetic documents only.
3. Check the displayed customer origin with /join on the phone, then scan the live code. Confirm shop, ticket and expiry. Check portrait layout, dark appearance and touch controls. Loopback belongs to the device opening it.
4. Upload a sample, try an invalid range, correct it, review the quote and confirm once. Approve on the laptop. Verify queued, processing and ready updates, then inspect the virtual PDF page order. Check the receipt after a refresh and reconnect.
5. Cancel a second pending order. End the customer session, rotate the code, verify the old code cannot join and sign out. Stop the server. No physical printing is involved.

Independent review is next. Packaging remains on hold.
