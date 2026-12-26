# Live updates

One FastAPI process owns the dispatcher, renderer supervisor and connection hub.
The authoritative source is still SQLite through authenticated HTTP.

```mermaid
sequenceDiagram
  participant C as Customer
  participant S as API and hub
  participant D as SQLite
  participant O as Operator
  C->>S: GET customer/csrf with cookie
  C->>S: Upgrade customer/ws with pf.v1 and proof
  S->>D: Check ticket, desk and session
  S-->>C: Accept pf.v1
  O->>S: POST approve with CSRF
  S->>D: Status and audit event
  D-->>S: Commit
  S-->>C: order.approved
  S-->>O: order.approved
  C->>S: GET customer/orders
  S-->>C: Owned rows and projection
```

## Boundary

Connect to /api/v1/operator/ws or /api/v1/customer/ws over the page's ws or wss
origin. Cookies keep their existing paths. The second offered protocol carries
csrf. followed by the role, nonce and session-bound CSRF digest from the HTTP bootstrap.
Only pf.v1 is negotiated. Credentials never belong in the query. Do not log handshake headers.
The server checks the actual peer, host, exact Origin, role, session, account or ticket,
expiry and active desk. The LAN launcher also checks the bound address, selected subnet
and laptop-only flag. Keep proxy headers disabled and Vite on loopback. Production requires
TLS. Incoming application messages close the connection. Mutations still require HTTP CSRF.

The server revalidates before sends and on ten-second idle heartbeats. Session changes
can trigger an immediate recheck. A revoked session closes with 4401 after acceptance.
GET checks never extend operator activity. Disconnected readers unregister in finally.
Uvicorn closes connections during shutdown. Background supervisors stop before engine disposal.

## Example envelope

```json
{"v":1,"id":"a0138ce5abc74b0fb0f21eae2fb2e290","type":"order.ready","revision":42,"utc":"2026-12-24T10:00:00+00:00"}
```

Revisions increase per process. A new connection starts a new client watermark.
Order creation, approval, requeue, processing, completion, failure, cancellation,
expiry and priority updates reach the desk and owning ticket. Other tickets receive
generic queue.updated when rankings may change. QR changes stay at the desk.
Scheduler changes invalidate customer projections. Desk changes can refresh both roles.
There are no order identifiers, private names, tickets, PDF bytes or filesystem paths in frames.

SQLAlchemy after_flush collects a transaction-local set. Rollback discards it.
After commit schedules delivery via call_soon_threadsafe. Each client has 32 pending
slots. Overflow collapses to a refresh signal. Sends time out after three seconds.
A per-desk projection is shared for at most 500 ms and cleared on relevant commits.
Only authorized, owner-filtered projections are returned to customers.

## Recovery

```mermaid
sequenceDiagram
  participant UI
  participant API
  API--xUI: Connection lost
  UI->>API: Poll every five seconds while online
  UI->>API: Recheck identity and fetch fresh proof
  UI->>API: Reconnect
  API-->>UI: Accepted
  UI->>API: Stop fallback and fetch snapshots
```

The hook coalesces bursts over 110 ms, ignores duplicate identifiers and older revisions,
and discards stale HTTP responses after dependency changes. It checks for 25 seconds
of silence every five seconds. Reconnect uses exponential backoff with jitter capped at
30 seconds. Offline suspends retries. Visibility restoration refreshes data. A failed
identity check ends the session. No durable message replay is required. Notifications
are transient and the latest server snapshot wins. The first snapshot follows socket registration or entry into fallback. The desk
hub schedules a generic queue update at the next aging boundary. QR checks watch
the network. Neither is a substitute for a live session.
