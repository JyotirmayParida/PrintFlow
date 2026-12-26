# PrintFlow | Developer handoff and project history

**26 December 2026 · Jyotirmay Parida · Through Phase 08.8A**

PrintFlow lets a customer scan a print desk’s QR code, submit a PDF from a phone, review a price and track the order. A laptop operator approves jobs and schedules a virtual printer that produces a downloadable PDF. The project demonstrates scheduling, transactions and real-time updates without a physical printer or paid hosting.

**Resume here.** Phase 08.8A is partial. The last Windows report recorded database revision 0006, billing paused pending operator confirmation, and a physical phone test still to do. Check the current installation before assuming those conditions still apply. Packaging has been assessed only. The owner requested a GitHub checkpoint before further implementation.

**08.8B verification, 26 December 2026.** The source owner supplied this handoff. The original installation now has valid committed preferences at schema 0006, verified read-only. No rates or accounts travel with this checkout. Full Samsung acceptance A-E still needs owner evidence. See [Contributor setup](../CONTRIBUTING.md) and [Architecture](ARCHITECTURE.md).

**Evidence key.** The owner excerpts and the independent 08.8 conversion counts are attributed to the supplied account. The original conversation and independent test runner are outside this repository. The intermediate instructions below are reconstructed briefs. All twelve appended texts were compared with [the original prompts](../prompts). The dated [development log](PROGRESS.md) records earlier runs.

[Phase record](#phase-record) · [Conversation](#conversation-and-decisions) · [Run the project](#run-the-project) · [Acceptance](#finish-physical-acceptance) · [Prompt archive](#original-phase-briefs)

## Phase record

The results below come from development reports and review of the supplied source. Test counts refer to individual runs and must not be added together.

| Phase | Plan | Work performed | Outcome |
|---|---|---|---|
| 01 · Environment | Reproduce the prototype on Windows safely | Isolated Python 3.12 and the reference environment, selected local Node 24, checked ports, Git and SQLite | Prototype mono and colour passed. Ten reference files preserved. |
| 02 · Foundation | Connect UI and API | Built React/TypeScript frontend and FastAPI health page with retry and connection feedback | Browser could display backend state and recover when it returned. |
| 03 · Storage | Persist jobs safely | Added SQLite, SQLAlchemy, Alembic, UTC events, integer paise, lifecycle rules and atomic claims | Migration, restart and competing claims tested on disposable data. |
| 04 · Access | Separate operator and customer privileges | Added single-operator setup, sign-in, session protection, QR rotation and anonymous customer tickets | Customer and operator workflows tested. Customers see their own orders. |
| 05 · Orders | Quote before committing a job | Validated PDFs, stored temporary drafts, parsed ranges, priced copies and guarded duplicate confirmation | Server calculates totals and preserves confirmed prices. |
| 06 · Virtual printer | Demonstrate printing without hardware | Added isolated PDF workers, page selection, copies, grayscale, colour, output publication and retry | Downloaded PDFs checked for page sequence and colour. |
| 06.5 · Phone access | Resolve a failed phone scan | Replaced the phone’s loopback destination with a selected laptop LAN origin, serving built UI and API together | A real phone submitted a six-page colour job for ₹60. Both devices showed Pending. |
| 07 · Scheduling | Compare four non-preemptive policies | Added FCFS, shortest job first, priority, priority with aging, manual and automatic dispatch and a simulator | Deterministic examples and dispatch tested. Formal experiments remain in Phase 11. |
| 08 · Interface | Make the desk and customer flow usable live | Built dashboard, queue, QR Manager, analytics, settings, themes, WebSockets and reconnect handling | 323 backend tests reported. An independent review followed. |
| 08.5 / 08.5B · Audit | Review before packaging | Reviewed source and screenshots, injected failure on an isolated database, checked scheduling and receipts | A failed save could change prices. Invalid preferences could prevent startup. Packaging paused. |
| 08.6 · Stabilization | Repair consistency and recovery | Moved editable rates and timing into SQLite, added revisions, recovery, live aging updates, elapsed timers and separate receipt/status | 337 backend tests, seven browser scenarios and ten cold starts passed. Cause of two earlier timeouts remains uncertain. |
| 08.7 · Usability | Improve desktop and mobile workflows | Migrated the development database from 0005 to 0006 after backup. Added rupee/second inputs, proportional timeline, mobile progress and keyboard navigation | All 12 prior table digests matched. 337 backend tests and nine browser scenarios reported. Missing legacy rates required verification. |
| 08.8 · Independent review | Check the revised interface and packaging risks | Compared screenshot sheets, reviewed workers and ran 60,006 conversion round trips plus 24 rejection checks | Conditional acceptance. The launcher and workers still depend on development paths. |
| 08.8A · Local acceptance | Prepare a real phone demonstration | Created a 153-file source checkpoint and a synthetic three-page PDF. Verified local routes, database integrity, isolated outputs and 64 targeted tests | Local checks passed. Billing confirmation and tests A–E remain open. |

### Archival checkpoint and intermediate briefs

The original local history covers 01-02 (eebbea2), 03 (56a0b47), 04 (5df03e4), 05 (f0b73db), 06 and 06.5 (3aea7a4), and 07 (e3ded22). Those IDs identify local history only. Personal author metadata and workstation details in the original history required a separate clean publication root. The owner retains the original branch and Git bundle.

The following is a reconstruction of scope, separate from the stored numbered prompts.

- 06.5 addressed phone loopback and network isolation. See [LAN procedure](LAN_SETUP.md).
- 08.5 audited failures and scope before release work. 08.6 corrected the transactional and timing issues. See [stabilization evidence](PHASE-08.6-STABILIZATION.md).
- 08.7 refined units, layout and keyboard controls. 08.8 independently reviewed that result and identified worker deployment risks. See [UI verification](PHASE-08.7-UI-REFINEMENT.md).
- 08.8A prepared the real device checks below. 08.8B preserves the source, screens sensitive material, documents bootstrap and authorizes this private GitHub checkpoint only. Reproduce with synthetic inputs before accepting handover.

### Planned work

| Phase | Intended outcome | Evidence still needed |
|---|---|---|
| 09 · Windows release | Portable Windows folder with a launcher, compiled UI, private runtime, workers and migrations | Clean machine, offline restart, paths with spaces, port conflicts, safe shutdown and no developer toolchain dependency |
| 10 · QA | Reproducible end-to-end and recovery suite | Clean installation, concurrency, bad PDFs, expiration, network interruption and actual device checks |
| 11 · Experiments | Reproducible comparisons of the four scheduling policies | Identical seeded jobs, sample sizes, CSV, mean and maximum wait, turnaround and fairness analysis |
| 12 · Submission | College report, demo, diagrams, viva preparation and résumé evidence | Fresh-copy verification, documented limits and reproducible results |

## Conversation and decisions

This is a project-only reconstruction from the available conversation, phase briefs and reports. Quoted owner excerpts are preserved as supplied. The surrounding dialogue and later Codex instructions are summaries. Missing turns have not been invented. Local addresses, account details, QR credentials and personal document names are omitted. The complete original numbered briefs are appended below.

### 1. Why this project exists

**Jyotirmay** — “I want to build this as a college project and also for my resume”

**Jyotirmay** — “Individual project, don't have access to any physical printer”

**ChatGPT’s guidance** — Keep the project feasible for one student. Make the result observable through a real generated PDF. Use a private local network, a local database and free development tools. Keep simulated printer time separate from measured rendering time.

**Codex work** — Preserve the original prototype as a reference. Develop the new application in its own environment. Verify page order, copies and grayscale through output inspection. A successful order submission alone is insufficient evidence of printing.

### 2. How the owner wanted to work

**Jyotirmay** — “I want to build this project completely using codex , so prepare a proper working setup from start to end  and then give structured prompts accordingly one by one”

**Jyotirmay** — “Will i run codex on powershell , just asking?”

**Workflow** — The owner ran Codex locally on Windows and returned reports or screenshots for review. ChatGPT prepared one bounded task at a time. Codex inspected the existing workspace, implemented the stage, tested it, documented failures and stopped for review. The terminal and editor were interfaces to the same working directory. Preserve this rhythm when another person takes over.

**Codex work** — Read AGENTS.md and docs/PROGRESS.md first. Keep changes scoped, preserve existing work, use disposable test installations and explain decisions at student level. The current owner request authorizes a GitHub checkpoint. It does not authorize packaging or deployment.

### 3. Why phone scanning initially failed

**Jyotirmay** — “After phase 6 when I am scanning qr it is showing this on phone”

**Jyotirmay** — “I am on my mobile network and have connected laptop with my mobile Hotspot”

**Diagnosis** — The QR opened 127.0.0.1 on the phone. That address refers to the phone itself. The laptop dashboard could work while the phone received a connection refusal.

**Codex instructions** — Serve the compiled customer UI and API on port 8765 using the selected private laptop address. Keep operator access on loopback. Generate a new QR after network changes. Keep unencrypted HTTP limited to synthetic PDFs on a trusted network.

**Result** — The phone and laptop displayed the same pending order. This proved connectivity and submission for that build. Approval through READY on the current phone build still needs evidence.

### 4. Why packaging was postponed

**Jyotirmay** — “before moving to phase 9 shall we check upon the project and review it once”

**ChatGPT’s guidance** — Freeze feature work and inspect the implementation, screenshots and test evidence. Look for behavior that the passing suite missed. The audit reproduced a 503 response after the rate file had changed, even though the desk name rolled back. A malformed preferences file could also prevent startup.

**Codex instructions for 08.6** — Commit the desk name and six business values in one transaction. Import valid legacy preferences once. Preserve damaged input, keep diagnostics accessible and pause billing when rates cannot be trusted. Inject commit failure and verify the old rate through GET, a new process and a fresh quote. Reject stale edits and quotations while keeping historical prices.

**Result** — The injected failure preserved ₹2.00. A later valid change to ₹3.00 affected new quotes only. One competing save succeeded and the other received HTTP 409 when both used the same revision. The measured initial GET count across Overview and Orders fell from 14 to 7. This figure excludes authentication handshakes and other network traffic.

### 5. How queue and receipt bugs were identified

**Review** — A cancelled order still had a static approval message. An aging queue could reorder without a database write. At a 60-second interval, a NORMAL job arriving at zero and a HIGH job arriving at ten seconds changed order from 2→1 to 1→2 at 60 seconds and back at 70 seconds.

**Codex instructions** — Keep the receipt as evidence of the original amount. Read current status from the live order. Advance elapsed time locally from a server baseline. Notify clients at aging boundaries and fetch authorized projections. Preserve reconnect synchronization and session isolation.

**Result** — Browser tests covered cancellation, approval, processing, failure, retry, refresh failure after submission and recovery. Queue updates reached the customer and overview without disclosing another ticket’s jobs.

### 6. What changed during product polish

**ChatGPT’s instructions for 08.7** — Preserve the visual identity. Make prices and timings understandable, use exact decimal conversion, separate current workload from daily activity, show proportional simulated durations, simplify mobile controls and verify responsive layouts. Back up and migrate the existing database before testing the installation.

**Jyotirmay** — “where can i find those five required files”

**Review exchange** — The owner supplied the desktop, mobile and comparison sheets plus a source archive and technical report. The review found the principal usability issues addressed. The remaining deployment concern was how the two PDF subprocesses would run without the development interpreter and its packages.

### 7. Where the conversation stopped

**Jyotirmay** — “what should i do now”

**ChatGPT’s instructions for 08.8A** — Verify the existing database without resetting it. Prepare a sample PDF and trusted LAN launcher, leave billing confirmation to the operator, list real device tests and inspect packaging dependencies without building an executable.

**Outcome** — The installed database reached 0006. Missing preferences triggered revision-zero recovery. Two old ready outputs expired as scheduled while their order history remained. A previously running process or network address may no longer be valid.

**Latest owner decision** — Preserve the work on GitHub and leave enough context for a partner before moving ahead. Do not assume the remote exists or the phone checks have passed. Record the verified GitHub branch and commit in the delivery message.

## Run the project

Start from the repository root on Windows 11. Read AGENTS.md, README.md, docs/SETUP.md and docs/PROGRESS.md. Follow the fresh-machine setup in docs/SETUP.md, including uv, Python 3.12, the local Node toolchain and locked frontend dependencies. The reviewed scripts/select-node.cmd expects local Node 24.24.0 and npm 11.11.0 under .tools/node-lts and .tools/npm-pinned respectively. If npm works interactively but the script fails, compare those exact paths and versions. Do not change the system Python or Anaconda.

A source clone excludes the original operator account, runtime database, documents and secrets. Create a new demo operator. Before upgrading an existing installation, stop its servers and take a consistent SQLite backup with matching preferences and document storage. Keep it private.

~~~powershell
# Prepared checkout, from the project root
.\scripts\migrate.cmd
.\.venv\Scripts\python.exe -m alembic current
.\scripts\backend.cmd
~~~

In a second PowerShell terminal run `.\scripts\frontend.cmd`. Open [local operator](http://127.0.0.1:5173/operator). Check [health](http://127.0.0.1:8765/api/v1/health) and [database readiness](http://127.0.0.1:8765/api/v1/ready). Both can succeed while billing is paused. Stop both servers with Ctrl+C before LAN mode.

~~~powershell
# Run checks separately, with test ports free
.\scripts\test-backend.cmd
.\scripts\check-frontend.cmd
.\.venv\Scripts\python.exe -m backend.app.scheduling.simulator
~~~

Some browser tests expect reference/sample.pdf and prototype files. Verify that the fixture is present and synthetic before running. If absent, document and restore the required safe fixture from the approved project materials. Never substitute a customer upload. See docs/PHASE-08.6-STABILIZATION.md and docs/PHASE-08.7-UI-REFINEMENT.md for test scope and limits.

### Source map and invariants

| Question | Start here | Preserve |
|---|---|---|
| Where is billing restored? | backend/app/services/preferences.py, backend/app/api/v1/dashboard.py, frontend/src/components/Preferences.tsx | Revision zero pauses new billing. Prices are integer paise and timings are milliseconds. |
| How does an order move? | backend/app/services/orders.py, job_service.py in the same directory, docs/ORDER_MANAGEMENT.md | Pending → Queued → Processing → Ready. Cancellation, failure, explicit retry and expiry follow server rules. Never blindly replay uncertain output. |
| Who schedules? | backend/app/scheduling/policy.py, queue.py, dispatcher.py and simulator.py | Backend owns rank and projections. Preserve deterministic ties and atomic claims. |
| How do updates arrive? | backend/app/live.py, frontend/src/hooks/live.ts | WebSockets signal changes. Refresh authorized state after reconnect. |
| What needs packaging work? | backend/app/services/storage.py, pdf_probe.py, virtual_printer.py, rendering.py, backend/lan.py, scripts/start-lan.cmd | Keep worker isolation and Windows Job Objects. Resolve runtime paths, bundle native dependencies and migrations, build frontend once and keep data writable outside the install folder. |

**Performance claim.** For four simultaneous simulated jobs lasting 120, 6, 30 and 12 seconds, mean wait was 100.5 seconds under FCFS and 18 seconds under SJF. The 82.09% reduction applies only to that example. It does not establish hardware speed or fairness under sustained arrivals.

## Finish physical acceptance

1. Use a trusted private hotspot or Wi-Fi. Run `.\scripts\start-lan.cmd`. Open [operator on the laptop](http://127.0.0.1:8765/operator). Use the current launcher address for the phone.
2. If billing is paused, have the owner verify all six values in Settings. Proposed simulation values are ₹2 mono, ₹10 colour, 3 and 6 seconds per impression, 0 seconds setup and 60 seconds aging. Save and reload. Preserve existing verified values. Adjust expected totals if different.
3. Transfer the synthetic three-page PrintFlow-Sample.pdf from the original installation’s runtime/demo-08.8 directory or recreate a labelled three-page colour sample. Generate a fresh QR. Keep it private.
4. Run the following checks. Record date, build, device, browser, actual outcome and redacted evidence for each. Check that the phone cannot access operator functions.

| Test | Action | Expected result at proposed rates | Last recorded state |
|---|---|---|---|
| A | All pages, mono, two copies, approve and print | ₹12 and six grayscale pages in order 1,2,3,1,2,3 | Worker passed, phone pending |
| B | Pages 1 and 3, colour, two copies, approve and print | ₹40 and four colour pages in order 1,3,1,3 | Worker passed, phone pending |
| C | Cancel while pending | Both clients show cancelled, no output | Phone pending |
| D | Background the phone, change status, return | Current status appears after synchronization | Phone pending |
| E | Rotate QR, try the previous code in a fresh session | Old code cannot join | Phone pending |

### First instruction for a new partner’s Codex session

> Read AGENTS.md, docs/PROGRESS.md and this handoff. Inspect the checkout, lockfiles, current revision and local setup. Separate previously reported results from checks you execute. Reproduce the existing app with synthetic data, report any missing prerequisites, and guide me through outstanding 08.8A checks. Preserve user data and leave Phase 09 untouched until the owner approves it. Update the progress log with evidence and stop.

## Original phase briefs

These are the numbered prompt files from the Phase 08.7 source archive, reproduced as historical records. They are not instructions to run all phases. The detailed corrective and acceptance prompts above are condensed. The proposed portable runtime extends the original Phase 09 launcher brief. Later GitHub authorization applies to this checkpoint only.


### 01-environment.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Audit the workspace and prepare a reproducible Windows environment. Confirm the root and Git boundary. Check Git, uv, Python 3.12, Node LTS and npm including npm.cmd, and ports 8765 and 5173. Report exact versions and paths without secrets. Use uv to provision Python 3.12 if available and create or reuse a compatible .venv without touching Anaconda. If Git is available and no parent repository exists, initialize a local repository. Verify .gitignore, including runtime data and future lockfile tracking. Compare reference/requirements.txt with available releases. Install reference dependencies in an isolated environment and run reference/test_api.py from reference/ on a free port 18765. If pins cannot resolve, record the issue and test a compatible set outside reference/. Record setup, commands and blockers in docs/SETUP.md. Confirm reference/ is unchanged. No application code yet.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 02-foundation.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Scaffold backend/ and frontend/ with the agreed stack. Create a Python project with a locked environment and a Vite React TypeScript app with npm lockfile. Include a FastAPI health endpoint, a minimal typed UI displaying actual service health, local development proxy, test configuration and documented run commands. Avoid port 8080. Run a health integration test, TypeScript check, lint and production build. Verify the browser connects if available.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 03-storage.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Define SQLite migrations, SQLAlchemy models and services for one desk, anonymous customer tickets, jobs, pricing snapshot, timestamps, temporary file references and transition history. Use integer paise and UTC. Model Pending, Queued, Processing, Ready, Failed, Cancelled and Expired. Protect transitions atomically, handle restarts and keep files outside static directories. Test migration, restart, illegal transitions and competing claims against disposable databases.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 04-access.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Implement first-run operator setup on loopback only, password hashing using a maintained library, session cookies, CSRF checks, logout and operator authorization. Keep desk routes loopback-only. Generate a rotating QR for the customer URL using the laptop LAN IPv4 with override. Use separate unguessable scoped customer tokens, no sensitive request logging, and no public file listing. Test wrong role, revoked QR, cross-ticket access and direct output access. Document trusted LAN limitations.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 05-orders.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Build the PDF intake and quote API. Validate actual readable PDF content, reject encrypted, malformed, excessive size or dimensions, enforce 5 MiB, 20 pages, 1–5 copies and valid page ranges. Support grayscale at ₹2 and colour at ₹10 per selected page per copy. Quote before confirmation, recompute server-side, prevent duplicate confirmation and expire abandoned uploads. Test file limits, invalid ranges, forged totals, retries and the three-page sample costing ₹12 for two grayscale copies.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 06-virtual-printer.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Build a bounded local PDF rendering worker using PyMuPDF. Preserve selected page order, collate copies, apply actual grayscale or colour, limit memory and execution time, and keep output private. Provide a guarded operator download and cleanup after 30 minutes including startup cleanup. Ensure partial failures and crashes do not double-process jobs. Test 3 pages x 2 copies = 6 pages, grayscale pixel equality, colour preservation, selection, expiry, access and failure recovery. Document raster quality limitations.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 07-scheduling.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Implement server-side non-preemptive FCFS by approval time and SJF by selected pages times copies, with deterministic ties. Add a separate priority policy with aging and an operator-controlled Print next action. Ensure concurrent requests cannot claim the same job or run two workers on one virtual printer. Build a deterministic simulator with staggered arrivals, idle gaps and per-job waits. Verify the simultaneous 6-page then 3-page case at 3 seconds per page yields mean waits of 9 and 4.5 seconds. Test starvation mitigation and distinguish simulated time from actual rendering time.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 08-interfaces.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Build original responsive customer and operator interfaces using the real APIs. Customer flow covers upload, settings, quote, confirmation, ticket and status. Desk covers setup, login, QR, review, approve, cancel, policy choice, Print next, retry failed jobs, download and logout. Add authorized WebSocket status updates with reconnect and polling fallback. Show clear loading, error, expired and empty states. Test keyboard navigation, 390px phone and laptop layouts, two simultaneous customers, reconnects and status isolation. Use browser tests where possible.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 09-windows-release.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Build a Windows start.bat plus documented setup and stop commands. Use uv and npm lockfiles, build React and serve it from FastAPI on a single origin at port 8765. Handle spaces in paths, missing prerequisites, port conflicts, failures and restarts. Default to loopback with an explicit trusted-LAN demo option. Never change firewall rules automatically. Check that the QR targets the current network, admin stays on loopback, and subsequent offline starts work after setup. Provide a same-laptop fallback. Run clean-install and restart checks where supported. Clearly label Windows and phone tests requiring actual devices.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 10-verification.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Create and run a reproducible verification suite using pytest and Playwright with isolated fixtures. Cover customer to operator to output, bad uploads, concurrent approvals, repeated clicks, authorization, cancellation, refresh, expiry and restart. Run the frontend build, type checks and lint. Record exact results in docs/TESTING.md. Add a short manual Windows and Android checklist including QR scan, firewall, hotspot isolation and output inspection. Fix observed defects. Do not mark manual checks passed without evidence.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 11-experiments.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Run the simulator on reproducible seeded workloads including mixed sizes, bursts and long jobs. Keep the workload identical across policies. Export aggregate CSV and a readable comparison of mean wait, maximum wait and turnaround with assumptions, sample sizes and units. Include a worked example and a fairness discussion. Verify results independently on a small hand-computed case. Write docs/EXPERIMENTS.md. Never call simulation outcomes measured hardware performance.

Follow the verification and reporting instructions in AGENTS.md.

~~~

### 12-submission.md

~~~text
Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Audit a fresh project copy without runtime files. Re-run checks and produce README, architecture and ER diagrams in Mermaid, API overview, setup and troubleshooting, 3-minute demo script, 10 viva questions with answers, limitations and two evidence-based resume bullets. Distinguish completed work, measured results, simulation and unverified hardware. Prepare a local source ZIP with lockfiles and a synthetic sample, excluding secrets, personal documents, virtual environments, node_modules, reference code and runtime data. Check the ZIP extracts and all required assets are included. Report remaining issues. Do not push or publish.

Follow the verification and reporting instructions in AGENTS.md.

~~~
