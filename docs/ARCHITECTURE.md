# PrintFlow application foundation

## Request flow

```text
Browser on 127.0.0.1:5173
  System Status -> ConnectionCard -> useHealth -> getHealth
  GET /api/v1/health
       |
  Vite /api proxy
       |
  Uvicorn on 127.0.0.1:8765 -> FastAPI -> v1 router -> Health JSON
```

The browser uses one origin. Vite forwards relative API requests during development.
FastAPI does not need cross-origin permissions. Both servers bind to loopback.
In trusted LAN mode backend/lan.py serves the compiled UI with FastAPI on two restricted sockets.

## Backend

- Root pyproject.toml and uv.lock define the Python environment.
- backend/app/main.py builds the app, mounts the router, enables development
  documentation and logs JSON with a route template, event and HTTP status.
  Unexpected request errors return a generic 500. The startup script omits
  Uvicorn access logs to avoid recording query strings.
- core/config.py validates the environment with Pydantic Settings.
- api/v1/health.py handles GET requests. schemas/health.py defines the response.
  models defines the six job entities and four access entities. services/job_service.py owns lifecycle changes.
- backend/tests uses pytest, AnyIO and HTTPX ASGI transport to exercise the app.

## Frontend

- frontend/src/main.tsx mounts React. pages/Shell.tsx and pages/Workspace.tsx provide the desk layout.
  components/ConnectionCard.tsx shows status and server metadata.
- hooks/useHealth.ts manages the initial request, manual refresh and retry.
  It aborts timed-out requests and discards results after cleanup.
- services/health.ts checks HTTP success and validates JSON at runtime against
  the contract in types/health.ts. Failed checks clear stale server metadata.
- Vite and the Tailwind v4 plugin compile the UI. Inter and the SVG artwork
  are served locally. tests/connection.mjs uses Playwright Core and installed Chrome.

## Contract and boundaries

`GET /api/v1/health` returns HTTP 200 with the current process environment.

```json
{"status":"healthy","application":"PrintFlow","version":"0.1.0","environment":"development"}
```

Health reports API availability at the last check. It makes no claim about
database readiness, printer hardware or queued work. There is no background polling.
The browser clock supplies the last-check time. Later phases add scheduling and customer/operator dashboards. No runtime
code imports reference. The scripts directory contains development helpers only.

## Phase 03 persistence

FastAPI owns an engine and session factory per application. db/base.py defines
UTC mapping. db/session.py configures foreign keys, timeout and request cleanup.
The readiness route uses a short session while lifecycle operations own isolated
transactions. Alembic under backend/migrations manages the schema. The lifespan
handler checks migrated storage, recovers interrupted claims and closes the
pool at shutdown. Schema upgrades run explicitly via scripts/migrate.cmd.

The job service validates submissions, stores prices in paise and appends events
atomically. Phase 05 adds role-scoped order routes. See [Database](DATABASE.md) for
the ER diagram, state machine, concurrency, recovery and test commands.

## Phase 04 access

Vite verifies its socket peer before proxying and preserves the Host header.
Uvicorn ignores proxy headers. Role-specific guards in core/access.py validate
the peer, origin, host and CSRF binding. api/v1/access.py owns HTTP handling,
schemas/access.py defines safe payloads and services/access.py owns the two
session types, login and QR exchange. Only one server process should run.
models/access.py extends the existing desk and tickets. The React AccessPage
uses services/access.ts for same-origin requests and obtains fresh CSRF values.
The existing status page still uses the original health API.
See [Authentication](AUTHENTICATION.md) and [QR onboarding](QR_ONBOARDING.md).

## Phase 05 order flow

AccessPage renders Submission for the customer and Orders for ticket or desk
history. The typed orders service sends same-origin requests with the existing
role cookies and CSRF protection. The FastAPI orders router enforces access and
bounds the upload stream. A worker thread waits for an isolated PDF probe.
Storage handles private files, pricing normalizes pages and calculates quotes,
and the order service coordinates SQLAlchemy writes through the shared job
lifecycle. The cleanup service reconciles files at startup and periodically.
Run a single backend process for the process-local upload limit.

See [PDF intake](DOCUMENT_PROCESSING.md), [Pricing](PRICING.md)
and [Order management](ORDER_MANAGEMENT.md) for boundaries and examples.

## Phase 06 virtual printer

An operator selects one approved job. The API uses virtual_printer.py to
reserve the desk in SQLite and dispatch a background supervisor. rendering.py
is a separate child interpreter with no publication or database responsibilities.
The supervisor validates the response and publishes through Storage. OrderPanel
polls during active processing and cancels the timer on unmount. A future
scheduler can supply a job ID without changing page composition.
See [Virtual printer](VIRTUAL_PRINTER.md) for the lifecycle and resource limits.

## Phase 07 scheduling

The operator queue and customer projection use the same reservation and
[policy engine](SCHEDULING.md). The dispatcher selects and claims in a
SQLite transaction. The existing supervisor executes the committed claim.
A completion callback wakes the dispatcher. The [simulator](SIMULATOR.md)
shares policy functions without importing the application or touching storage.

## Phase 08

The local root now resolves operator setup, login or overview. The previous health
card lives in System Status. The shared Shell mounts one live hook for the authenticated
role. Page-specific HTTP queries fetch reports, paginated orders and projections.
See [UI design](UI_DESIGN.md) and [Live updates](REALTIME.md). The LAN launcher enforces
the HTTP boundary and socket handshake independently. Historical metrics and cohort
rules are in [Analytics](ANALYTICS.md). No new database tables.

## Phase 08.6

Business preferences belong to the single desk. The preferences service performs a
one-time import after migrations and validates the committed singleton in the same
session as pricing and dispatch. Revision checks protect edited forms. The live hub
publishes after commit and schedules generic aging invalidations. See
[Stabilization](PHASE-08.6-STABILIZATION.md) for failure recovery.
