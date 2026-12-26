# Virtual PDF printer

PrintFlow creates a downloadable PDF for a local print desk. It sends nothing
to a spooler, physical printer or external service. The operator can select a job, use Print Next or opt into automatic
dispatch. See [Scheduling](SCHEDULING.md).

## Components

```mermaid
flowchart LR
  Desk[Operator browser] --> API[FastAPI operator guard]
  API --> Supervisor[Printer supervisor]
  Supervisor --> DB[(SQLite)]
  Supervisor -->|Plan and verified bytes| Child[Bounded PyMuPDF process]
  Child -->|Validated PDF and digest| Supervisor
  Supervisor --> Files[Private NTFS storage]
  Files --> API
  API -->|Authenticated attachment| Desk
```

[Orders](../backend/app/api/v1/orders.py) owns HTTP and authentication.
[Printer](../backend/app/services/virtual_printer.py) owns claims and completion.
[Renderer](../backend/app/services/rendering.py) handles page composition and
validation. Only the supervisor has publication responsibilities.

```mermaid
sequenceDiagram
  participant O as Local operator
  participant A as API
  participant D as Database
  participant W as Worker
  participant S as Private storage
  O->>A: Select queued order
  A->>D: Reserve printer and commit PROCESSING
  A-->>O: 202 Accepted
  A->>S: Read and hash owned input
  A->>W: Validated plan and source
  W->>W: Compose, reopen and inspect
  W-->>A: Digest and PDF
  A->>D: Check attempt and version under writer reservation
  A->>S: Check quota, sync temp, link output and verify
  A->>D: Commit output metadata, READY and event
  O->>A: Download
  A->>S: Open owned unexpired output and check digest
  A-->>O: Stream attachment
```

## Lifecycle and concurrency

```mermaid
stateDiagram-v2
  PENDING --> QUEUED: approve
  QUEUED --> PROCESSING: operator starts
  PROCESSING --> READY: validated publication
  PROCESSING --> FAILED: failure or interrupted owner
  FAILED --> QUEUED: explicit retry
  READY --> EXPIRED: retention elapsed
  FAILED --> EXPIRED: deadline
  QUEUED --> EXPIRED: deadline
  PENDING --> EXPIRED: deadline
  PENDING --> CANCELLED
  FAILED --> CANCELLED
  QUEUED --> CANCELLED
```

The printer checks the authenticated desk, approval and deadline inside
BEGIN IMMEDIATE. A PROCESSING row reserves the entire printer. A competing
writer sees the committed reservation and returns 409. The losing order stays
queued. The claim includes a random attempt ID and supervisor PID. The
supervisor reads the job version, checks the draft, ticket and input document,
and validates canonical selection, copies, counts and the existing INR snapshot.
It never uses today's rates to reprice a confirmed job. The database session
closes before rendering. A one-thread executor supervises a single child.

Completion checks PROCESSING, attempt, supervisor PID and row version. An old
attempt cannot finish or fail a replacement. A Windows Job Object limits the
child to one process and kills it on supervisor handle closure. The child waits
for stdin before loading the PDF library. On timeout the supervisor kills and
waits for the child before recording failure. Normal shutdown waits for bounded
work. Startup checks process exit and, for tagged claims, compares process
creation time against the claim to detect PID reuse. Inconclusive ownership
is left alone. Recovery records FAILED and never repeats a potentially finished
operation. A persistent database outage can require restoring storage and
restarting the backend for recovery.

## Rendering

The worker subtracts one from each canonical source page number. It builds one
set in document order and appends full page copies for each additional set.
For example, 2,5,8 with three copies produces 2,5,8,2,5,8,2,5,8. Independent
page objects avoid invalid page trees seen with repeated shared references.

Colour uses a fresh page and grafts visible drawing resources. The worker
compares a 36 DPI render to the source and falls back to RGB rasterization on
a mismatch. Rotated pages, annotations and links use a rendered appearance.
Interactive forms are rejected. Annotations are flattened as displayed by
MuPDF. Source catalog metadata, navigation and attachments are excluded.
The worker does not run document scripts or follow links. It rejects unexpected
actions, attachments, links and annotations in the result. This is a local
resource boundary, not a malware scanner. Unusual documents can be rejected.

Monochrome renders the visible page directly to a one-channel grayscale image
at 150 DPI by default. Rasterization preserves the displayed dimensions but
loses selectable text and may soften fine detail. Raising DPI increases memory
and can increase output size. Each page is rasterized individually. The PDF
and serialized output still consume child memory. A fresh reopen checks page
count, dimensions within 0.01 point, appearance hashes for every collated copy
and equal RGB channels in monochrome verification renders. Low-resolution
comparison is a consistency check, not a proof of visual equivalence at every zoom.

## Limits and publication

| Setting with PRINTFLOW_ prefix | Default |
| --- | ---: |
| RENDER_SECONDS | 60 |
| RENDER_MEMORY_MB | 512 MiB |
| RENDER_DPI | 150 |
| OUTPUT_PAGES | 100 |
| OUTPUT_BYTES | 104857600 |
| OUTPUT_SECONDS | 1800 |
| STORAGE_BYTES | 268435456 |

The 20-page and five-copy limits still apply. Raster dimensions are limited
to 5,000 pixels per side and 18 million pixels per page. The worker returns
at most 100 MiB of PDF data plus a SHA-256 digest over a local pipe. The
parent buffers this result separately from the child memory allowance.
Rendering has no temporary disk files. Publication checks the actual bytes
against remaining shared capacity inside the same SQLite writer reservation
used for upload and cleanup. This avoids reserving 100 MiB for every small
job. Concurrent uploads can consume capacity before publication, which can
cause a recoverable storage failure. The original 256 MiB budget is unchanged.

The parent writes and syncs a fresh opaque temp file, then atomically links
it into outputs on the same NTFS volume without overwriting an existing
file. It removes the temp name and verifies the published digest. The unique
output document, completion event and READY state commit together. Failure
removes the publication. Reconciliation removes unreferenced files after
a crash. A checksum mismatch blocks downloads. Missing or invalid source
data, invalid saved preferences and unsupported PDFs prevent retry. Transient
failures allow up to three explicit retries if input is still valid. Retry
only requeues the existing order. Automatic mode can then dispatch it.

## API

All paths below follow /api/v1/operator. Use the existing authenticated
loopback session. POST requires matching Origin and X-CSRF-Token. Send an
empty JSON object. Browser-supplied PDF paths and preferences have no role.

| Request | Example result |
| --- | --- |
| GET /printer/status | 200 `{"name":"Virtual PDF Printer","busy":false,"order_id":null,"modes":["mono","colour"]}` |
| POST /orders/17/print | 202 `{"order_id":17,"status":"PROCESSING"}` |
| GET /orders/17 | 200 order with status and operator printer metadata |
| POST /orders/17/retry | 200 existing order with status QUEUED |
| GET /orders/17/output | 200 application/pdf attachment named PrintFlow-Order-17.pdf |

Busy or invalid requests return 409. Missing access returns 401 or 403.
An expired download returns 410. Missing output can return 404.
Download verifies the digest and streams 64 KiB chunks from the same handle
with no-store caching. Repeated downloads never invoke the renderer.
On Windows an open download can defer deletion until its handle closes.

## Retention

Customer session expiry ends customer access independently of printing.
Pending jobs expire after 30 minutes. Approval sets a 24-hour deadline for
queued and failed input. Processing files are protected. Successful completion
starts a fresh 30-minute window. The next cleanup can delete the input and
replace its display name. Download checks both job and output expiration.
Startup and periodic cleanup transition READY to EXPIRED, remove output,
retry unsuccessful deletions and preserve price and event rows. Downloaded
copies outside managed storage remain with the operator.

## Measured sample runs

The following are local Windows virtual rendering measurements. The Chrome
times use persisted processing_started_at and completed_at. Worker checks
time the execute call including interpreter startup. These single measurements
depend on the machine and fixture complexity.

| Test | Output sequence or size | Seconds | PDF bytes |
| --- | --- | ---: | ---: |
| Chrome mono, INR 12 | 1,2,3,1,2,3 | 0.493 | 47,386 |
| Chrome colour, INR 90 | 2,5,8,2,5,8,2,5,8 | 0.522 | 4,326 |
| Worker colour | 1 page | 0.305 | 1,628 |
| Worker mono mixed selection | 14 pages | 0.474 | 109,712 |
| Worker colour, 20 pages x 5 | 100 pages | 0.454 | 30,525 |
| Worker mono, 20 pages x 5 | 100 pages | 0.736 | 303,679 |

## Manual demonstration

1. Follow [Setup](SETUP.md), migrate to 0006 and start both servers.
2. Open http://127.0.0.1:5173/operator, sign in and generate a QR code.
3. Open the customer link and upload a sample PDF. Confirm the quotation.
4. Refresh the desk, approve the pending order and choose Print PDF.
5. Review the mode, selected pages, copies and output count. Choose Generate PDF.
6. Wait for READY and select Download PDF. Refresh the customer page to see
   the desk status. A customer session has no output permission.
7. Reproduce both downloads using the --printer command in Setup. Check
   demonstration-artifacts/monochrome-six.pdf and demonstration-artifacts/colour-nine.pdf.
   The browser test uses disposable data, tests quota failure and requeue,
   and saves masked printer screenshots in frontend/test-results.

The fixtures in backend/tests/print_samples.py encode numbers as visible
five-bit markers. Tests decode these markers after rasterization on every
downloaded page and verify grayscale or colour pixels. No physical performance
or smartphone testing is implied.
