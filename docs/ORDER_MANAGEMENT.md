# Order management

```mermaid
sequenceDiagram
  participant C as Customer
  participant A as FastAPI
  participant D as SQLite
  participant O as Operator
  C->>A: Upload PDF
  A->>D: Create private draft only
  C->>A: Select pages, mode and copies
  A->>D: Replace draft quotation
  A-->>C: Price and expiry
  C->>A: Confirm draft and revision
  A->>D: Atomic job, document, price, event and consumption
  A-->>C: Pending order
  O->>A: Review and approve
  A->>D: Queue and extend input retention
  C->>A: Refresh own orders
  A-->>C: Queued
```

## API

All routes use /api/v1 and the existing role cookies. Every mutation requires
a matching Origin and role-specific X-CSRF-Token. The operator additionally
requires a loopback peer. The service derives ownership from the current server
session. Neither ticket numbers nor draft identifiers alone provide access.

| Method | Route | Operation |
| --- | --- | --- |
| GET, POST | /customer/drafts | Active drafts and limits, or bounded raw PDF upload |
| GET, DELETE | /customer/drafts/{draft_id} | Read metadata or remove unconfirmed input |
| POST | /customer/quotes | Validate preferences and replace quotation |
| POST | /customer/orders | Explicitly confirm latest revision |
| GET | /customer/orders | Own ticket's orders |
| GET | /customer/orders/{id} | Own order details |
| POST | /customer/orders/{id}/cancel | Cancel own pending order |
| GET | /operator/orders | Desk orders, counts and filters |
| GET | /operator/orders/{id} | Desk order details |
| POST | /operator/orders/{id}/approve | Approve pending order |
| POST | /operator/orders/{id}/cancel | Cancel pending, queued or failed job |

List parameters are page (starts at 1), limit (1–50, default 10) and optional
status such as PENDING or QUEUED. Results include items, total, pending and
queued. Counts cover all orders in the authorized scope. Details include
the quoted breakdown, display name, ticket number, order_id, status and UTC
created_at. Use manual refresh to see changes.

Example POST /api/v1/customer/orders

```json
{"draft_id":"0123456789abcdef0123456789abcdef","quote_id":"abcdef0123456789abcdef0123456789"}
```

Example 200 response

```json
{"order_id":1,"ticket_number":"PF-EXAMPLE","display_name":"Lecture notes.pdf",
 "status":"PENDING","created_at":"2026-12-23T16:16:00Z","source_page_count":3,
 "selected_pages":[1,2,3],"selected_page_count":3,"copies":2,"print_mode":"mono",
 "unit_price_paise":200,"impressions":6,"total_amount_paise":1200,"currency":"INR"}
```

## Atomicity and retention

BEGIN IMMEDIATE serializes confirmation. After ownership, expiry, document and
price checks, the Phase 03 service creates a pending job, immutable price and
submission event. The same transaction registers the input and marks the draft
consumed with a unique job reference. Any failure rolls these changes back.
A repeat with the same revision returns the existing order and current status.
A different revision returns 409. No filesystem move occurs in this transaction.

Customer cancellation is limited to pending jobs. The operator approves a
pending job into QUEUED or cancels through the shared state machine. Neither
approval nor cancellation renders a PDF. Sessions and jobs have separate clocks.
Expiry of a customer session removes access without cancelling an order. A new
ticket cannot recover a prior ticket's orders.

Startup and a 60-second periodic task expire stale unconfirmed drafts, pending
jobs after 30 minutes, and abandoned queued jobs after 24 hours from approval.
Failed jobs use the remaining job deadline. The normal request path also checks
deadlines. Expiration transitions use the lifecycle service. PROCESSING is
protected. Eligible cancelled or expired input files are removed only after
terminal state is committed. A failed unlink leaves deletion metadata unset so
a later pass can retry. Cleanup replaces the display name after successful
deletion and retains pricing and history. A crash between publication and commit
is handled by private orphan reconciliation. Output retention is covered below.

See [PDF intake](DOCUMENT_PROCESSING.md), [Pricing](PRICING.md) and
[Database](DATABASE.md). The current implementation uses one local server
process. There is no payment gateway or public download.

## Phase 06 desk actions

The operator may select a QUEUED job, confirm Print PDF and receive 202.
A busy printer returns 409. READY offers a private attachment for 30 minutes
by default. FAILED can be returned to QUEUED explicitly up to three times
while valid input remains. Retry never starts printing or changes pricing.
The operator must select Print PDF again. Customer access ends with the
ticket session. Customers see safe status text and cannot download outputs.
See [Printer API and examples](VIRTUAL_PRINTER.md).

## Phase 07 queue

Customer orders default to NORMAL. The desk can change priority only while
eligible and queued. Customers see their own projected positions, count ahead
and simulated delay. Only the operator can select a policy or start and pause
automatic processing. Explicit retry re-enters the queue and may be picked
up immediately while automatic dispatch is enabled. See [Scheduling](SCHEDULING.md).
