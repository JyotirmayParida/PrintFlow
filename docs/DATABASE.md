# PrintFlow storage and job lifecycle

Phase 03 uses synchronous SQLAlchemy with SQLite on one Windows machine. A local
file provides persistence without a database service. SQLite permits one writer
at a time, which fits a single desk with short transactions. The default is
`runtime/data/printflow.db`. The root setting `PRINTFLOW_DATABASE_PATH` accepts
a private file path. Relative paths resolve from the repository root. Paths
under frontend or reference are rejected. Keep the database on a local drive.

## Schema at revision 0001

The initial [migration](../backend/migrations/versions/0001_initial.py) is the
DDL authority. [Models](../backend/app/models/__init__.py) define ORM mappings.
Every entity has an integer primary key id and a required DATETIME created_at.
The following lists the remaining columns. A question mark means nullable.
Integers store counts, IDs, flags and paise. Times use DATETIME. Text uses VARCHAR.

| Table | Remaining columns |
| --- | --- |
| print_desks | name, is_active, updated_at |
| customer_tickets | desk_id FK, ticket_number UNIQUE, expires_at |
| print_jobs | ticket_id FK, status, print_mode, source_page_count, selected_page_count, page_selection?, copies, priority, approved_at?, processing_started_at?, completed_at?, expires_at, updated_at, retry_count, failure_reason?, worker_pid?, version |
| documents | job_id FK, document_type, storage_key UNIQUE, file_size_bytes, mime_type, page_count, expires_at, deleted_at? |
| pricing_snapshots | job_id FK UNIQUE, unit_price_paise, billable_pages, copies, total_amount_paise, currency |
| job_events | job_id FK, previous_status?, new_status, event_type, reason?, actor_type |

Alembic owns an additional alembic_version table with version_num as its key.

```mermaid
erDiagram
  PRINT_DESKS ||--o{ CUSTOMER_TICKETS : issues
  CUSTOMER_TICKETS ||--o{ PRINT_JOBS : contains
  PRINT_JOBS ||--o{ DOCUMENTS : references
  PRINT_JOBS ||--o| PRICING_SNAPSHOTS : quotes
  PRINT_JOBS ||--o{ JOB_EVENTS : records
  PRINT_DESKS {
    int id PK
    string name
    boolean is_active
  }
  CUSTOMER_TICKETS {
    int id PK
    int desk_id FK
    string ticket_number UK
    datetime expires_at
  }
  PRINT_JOBS {
    int id PK
    int ticket_id FK
    string status
    int version
    int worker_pid
  }
  DOCUMENTS {
    int id PK
    int job_id FK
    string storage_key UK
    string document_type
  }
  PRICING_SNAPSHOTS {
    int id PK
    int job_id FK,UK
    int total_amount_paise
  }
  JOB_EVENTS {
    int id PK
    int job_id FK
    string previous_status
    string new_status
  }
```

- The migration inserts one active PrintFlow desk. A partial unique index
  permits at most one active row and multiple inactive ones.
- Tickets use unique anonymous display numbers of 1–32 trimmed characters.
  A ticket number confers no access rights. Each FK references its parent's id.
  Foreign keys are enabled on every connection. Deleting a referenced parent fails.
- Jobs have mono or colour mode, 1–20 source pages, 1 to source count selected
  pages, 1–5 copies, nonnegative priority and 0–3 retries. SQLite checks integer
  storage for counts. The page selection field is reserved for a later range parser.
- Submission validates an active desk and ticket lifetime. The service inserts
  the pending job, its submitted event and one snapshot together. The internal
  caller supplies the unit price. Total paise equals unit paise times selected
  pages times copies. SQLite enforces integer amounts, nonnegative rates, INR,
  the formula and one snapshot at most. A trigger requires matching copies
  and pages when transitioning to QUEUED. Rate changes cannot rewrite a snapshot.
- Documents permit one input and one output per job. The unique key is 32
  lowercase hexadecimal characters. It carries no path. Input allows 1–20
  pages, output 1–100 and size is nonnegative. PDF bytes stay in private runtime storage.
- SQLite triggers reject updates and deletes to history and prices. The service
  emits fixed event types, actor categories and reason codes. No free-form
  user data, tokens or file contents enter events. A submission has no previous status.
- The UTC type converts aware datetimes to timezone-free UTC for SQLite and
  restores UTC on read. Naive Python timestamps are rejected. Expiry follows creation.
- Indexes cover ticket number, desk and ticket FKs, (status, approved_at),
  job and document expiry, (job_id, id) for history and unique keys.
  Status alone uses the leading column of the queue index.

## Allowed transitions

```mermaid
stateDiagram-v2
  [*] --> PENDING
  PENDING --> QUEUED : approve
  PENDING --> CANCELLED
  PENDING --> EXPIRED
  QUEUED --> PROCESSING : claim
  QUEUED --> CANCELLED
  QUEUED --> EXPIRED
  PROCESSING --> READY
  PROCESSING --> FAILED : failure or confirmed interruption
  FAILED --> QUEUED : explicit retry
  FAILED --> CANCELLED
  FAILED --> EXPIRED
  READY --> EXPIRED
  CANCELLED --> [*]
  EXPIRED --> [*]
```

Only these twelve state changes are accepted. Both terminal states reject
all further changes. A deadline blocks approval, retry and claim. Expiration
is an explicit transition, with no periodic expiry task yet. Completion
records its time. Retry keeps the original approval time and failure history,
clears the current failure and attempt start, and increments retry_count.
The initial policy allows three retries beyond the first attempt.
Use approve, claim and retry for distinct intents. Approval requires PENDING
even if a delayed duplicate arrives after failure.

## Transactions and recovery

[Job service](../backend/app/services/job_service.py) operations open a fresh
session and use BEGIN IMMEDIATE before reading. The SQLite writer reservation
serializes competing claims. The second caller rereads the committed state and
rejects a job already claimed. SQLAlchemy also checks the row version on update.
A failure inserting an event rolls the job change back. No rendering or external
work belongs inside this transaction. Sessions close after success or failure.

Alembic enables persistent WAL mode. Readers can continue while a writer works.
The five-second busy timeout limits waiting. Lock exhaustion may still raise
an error. Keep the WAL and SHM sidecars private. Use SQLite's backup facility or
an offline consistent backup. Copying an open database file alone can miss writes.

A claim stores the current worker process ID. Only its process can finish the
attempt. At application startup, a migrated database is checked for PROCESSING
jobs. On Windows, the service opens a synchronization handle and checks for exit
without waiting or signalling the worker. A confirmed exit changes the job to
FAILED with worker_interrupted and a recovered event in the same transaction.
Running and inaccessible processes are left alone. Recovery is idempotent.
Review the prior result before retrying. An interrupted operation might already
have produced output. There is no automatic replay.

Ownership assumes one host. PID reuse can delay recovery, and a stalled thread
inside a live process needs operator review. Recovery runs at startup only.
If storage is unavailable during startup, restore it and restart the API.
Use the service for all writes. Raw SQL can bypass application transition
rules. Triggers are migration-managed and require separate tests beyond Alembic
metadata comparison. No public job-management routes exist.

## Migration and verification

Run from the repository root with the project environment installed.

```powershell
.\scripts\migrate.cmd
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
.\scripts\test-backend.cmd
```

The script upgrades to head and prints the revision. It can be repeated.
The application never creates tables on startup. GET /api/v1/ready checks the
revision and queries all mapped columns without reading customer rows. Missing
or inaccessible schema returns 503. GET /api/v1/health remains independent.
Update the expected revision in db/session.py when introducing a new migration.

For a destructive migration rehearsal use only the disposable pytest fixture.
It performs upgrade, downgrade to base and re-upgrade in a temporary directory.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_storage.py::test_migration_cycle -q
```

## Phase 04 extension at revision 0002

[Revision 0002](../backend/migrations/versions/0002_access.py) adds four tables.
The original six tables, triggers, desk and existing rows remain in place. All
new rows inherit id and UTC created_at. Phase 04 readiness required 0002 and all
mapped columns. Credential rows share a unique 64-character digest, indexed
expires_at later than creation, and nullable revoked_at.

| Table | Additional columns and rules |
| --- | --- |
| operators | id constrained to 1, desk_id FK to print_desks, username, password_hash, is_active, updated_at, nullable last_login_at |
| operator_sessions | operator_id indexed FK to operators, last_activity_at |
| desk_qrs | desk_id FK to print_desks, one unrevoked QR per desk via partial unique index |
| customer_sessions | ticket_id unique FK to customer_tickets, unique join_digest for concurrent duplicate submissions |

Setup, rotation and ticket creation each use a short SQLite write transaction.
A real 0001 fixture with a ticket, job, price and event was upgraded, downgraded
to 0001 and upgraded again. The original rows and immutable event trigger
survived. Never downgrade a live installation. It would remove access records.

## Phase 05 extension at revision 0003

[Revision 0003](../backend/migrations/versions/0003_drafts.py) adds upload_drafts
as the eleventh application table. Readiness checks the current head and mapped
columns. No changes to earlier migrations or immutable history triggers.

```mermaid
erDiagram
  customer_tickets ||--o{ upload_drafts : owns
  upload_drafts |o--o| print_jobs : confirms
  print_jobs ||--o{ documents : registers
  print_jobs ||--|| pricing_snapshots : freezes
  print_jobs ||--|{ job_events : records
```

The internal id and UTC created_at accompany a unique draft_id, ticket_id FK,
unique 32-character lowercase hex storage_key, checksum, display_name, positive
file_size_bytes, source_page_count (1 to 20) and expires_at after creation.
The owner index covers ticket_id, consumed_at and expires_at. Expiry is also
indexed independently. Optional quote_id (unique), quote JSON and quote_expires_at
hold the current review. The quote cannot outlive its draft. The unique
confirmed_job_id FK and consumed_at must both be present or both absent.
The consumed row provides the retry lookup. The document reuses the private
file, so confirmation requires only one SQLite transaction. See
[Order management](ORDER_MANAGEMENT.md) for cleanup and rollback.

## Revision 0004

[Migration](../backend/migrations/versions/0004_printer.py) adds nullable
print_jobs.attempt and documents.checksum. The former identifies a single
processing claim. The latter records a published output SHA-256 digest.
Existing inputs continue using upload_drafts.checksum. The original eleven
tables and all existing rows, prices, triggers and events remain in place.
Phase 06 readiness required 0004. Only disposable databases are downgraded in tests.

Inside BEGIN IMMEDIATE the claim checks all PROCESSING rows before marking
the chosen queued order. Publication compares the attempt, supervisor PID,
status and optimistic version. The original unique (job_id, document_type)
constraint prevents duplicate output records. Recovery additionally compares
Windows process creation time to processing_started_at for tagged jobs to
detect a reused PID. Failure does not schedule another attempt.

## Revision 0005

[Migration](../backend/migrations/versions/0005_scheduler.py) adds scheduler,
the twelfth application table. Singleton id 1 stores a constrained policy
(FCFS, SJF, PRIORITY or AGING) and a boolean automatic flag. Readiness checks
the revision, mapped columns and singleton row. The selected policy survives
restart. Startup resets automatic to false. Earlier priority zero on pending,
queued and failed jobs is backfilled to NORMAL (1). Existing immutable
prices, ownership, documents and authentication are unchanged.

The latest approved or retried event is the persisted queue-entry timestamp.
Priority changes append an operator event with unchanged status. Per-attempt
wait and virtual processing durations are derived from history. See
[Scheduling](SCHEDULING.md) for transactions and [Simulator](SIMULATOR.md)
for independent virtual time.

## Revision 0006

The business_preferences table contains the single desk's revision and six integer
rate and timing fields. Revision zero marks recovery with no usable prices. A positive
revision requires all six values in range. New databases start with no row until
application startup. An immediate transaction imports the legacy file or records
the need for recovery. Subsequent saves update this row and print_desks together.
See [Stabilization](PHASE-08.6-STABILIZATION.md). Never downgrade a live installation
to recover rates. Downgrade drops the new table.
