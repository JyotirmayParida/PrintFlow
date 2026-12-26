# Scheduling and automatic dispatch

The operator can print a specific approved order in manual mode, use Print
Next for one policy decision, or explicitly resume automatic processing.
The printer remains non-preemptive. Pause lets an active claim finish.
Automatic mode includes eligible future approvals until paused or restarted.
Logging out ends the operator session. Pause first to stop automatic work.

## Strategy and estimator

[policy.py](../backend/app/scheduling/policy.py) implements a small functional
Strategy pattern. Immutable descriptors hold arrival, id, selected page count,
copies, mode and base priority. The policy maps to a primary key function.
All strategies share an ascending arrival and numeric identifier tie break.
Both the [dispatcher](../backend/app/scheduling/dispatcher.py) and
[simulator](SIMULATOR.md) call choose.

| Policy | Smallest key wins |
| --- | --- |
| FCFS | arrival, id |
| SJF | service, arrival, id |
| PRIORITY | negative base priority, arrival, id |
| AGING | negative effective priority, arrival, id |

```text
impressions = selected pages * copies
service = setup_ms + impressions * mode_ms
wait = max(0, current_ms - entry_ms)
bonus = floor(wait / aging_ms)
effective = min(3, base + bonus)
winner = minimum policy key among eligible arrived jobs
```

Setup defaults to 0 ms, mono to 3000 ms, colour to 6000 ms and aging to
60000 ms. All values except setup must be positive. The upper bound per
setting is one day. Use PRINTFLOW_SETUP_MS, PRINTFLOW_MONO_MS,
PRINTFLOW_COLOUR_MS and PRINTFLOW_AGING_MS in .env and restart.
These are simulated physical service assumptions. They neither change price
nor slow the PDF worker. Historical pricing stays attached to the order.

LOW=0, NORMAL=1, HIGH=2, URGENT=3. Only the operator can change eligible
queued jobs. A priority_changed event records the old and new values with
the unchanged status. Entry is the latest approved or retried event time,
falling back to approved_at for legacy jobs. Retry retains original approval.
Times are compared at millisecond precision. A low job rises to 1, 2 and 3
at 60, 120 and 180 seconds. Its stored priority stays 0.

FCFS can hold short orders behind a long order. Continual shorter arrivals
can starve a long job under pure SJF. Strict priority can do the same to low
orders. Aging prevents unbounded bypass once a job reaches the cap, provided
there are finitely many earlier arrivals, finite service times, continuous
eligible status, a progressing clock and continued policy-driven dispatch.
Pauses, expiration, manual choices and policy changes invalidate that argument.

## Eligibility and projections

[queue.py](../backend/app/scheduling/queue.py) joins the active desk's tickets
and approved QUEUED jobs. It checks deadline, absence of a worker or attempt,
retry bounds, draft and document ownership, source metadata, file existence
and size, canonical selection, configured output page limit and snapshot
consistency. Missing or invalid candidates are skipped and counted. They can
be cancelled and otherwise expire. A same-size modification is detected by
the worker supervisor's SHA-256 verification outside the claim transaction.
That attempt fails and the next candidate can proceed. Failed orders never
retry automatically. Explicit retry still needs eligible input and has a
three-retry cap.

Current rank sorts all candidates at the same instant. Projected position
uses a virtual clock to advance after each simulated service, recalculating
aging each time. Wait equals the sum of projected service ahead. Projections
assume the current set stays eligible and exclude active work, future arrivals,
failure, manual intervention and pause duration. They are not deadlines.
The customer receives only position, number waiting ahead, projected wait
and an active flag for their own eligible orders. Ticket ownership remains
mandatory. Other order details and priorities stay private.

## Concurrency

```mermaid
flowchart TD
  O[Operator] --> M[Manual or Print Next]
  O --> A[Resume automatic]
  A --> W[Event-driven dispatcher]
  M --> R[BEGIN IMMEDIATE]
  W --> R
  R --> B{Mode allowed and printer free?}
  B -->|No| X[Conflict or wait]
  B -->|Yes| S[Validate and select]
  S --> C[Commit PROCESSING and attempt]
  C --> P[Existing isolated PDF worker]
  P --> F[Commit READY or FAILED]
  F --> W
```

A single event-driven thread per application sleeps until approval, retry,
settings or priority change, mode change or worker completion. It also
backs off after unexpected storage errors. There is no timed busy loop on
an empty queue. One local application process per database is supported.
A shutdown gate serializes claim submission and close. SQLite's writer
reservation protects policy, mode, selection and global busy check through
the claim. Cancellation, priority, policy and pause mutations use the same
database reservation. Whichever transaction commits first determines what
the next one sees. A selected job is rechecked by the lifecycle service.
Eligibility is recomputed on each dispatch. The transaction ends before
the child starts. Attempt, owner and optimistic version fence completion.
Manual and Print Next requests conflict with automatic mode or a busy
printer. An empty Print Next returns 409. Restart clears automatic mode and
preserves the selected policy. Interrupted claims use Phase 06 recovery.

## Operator routes

All paths below start with /api/v1/operator. Loopback, operator session and
existing mutation Origin and CSRF checks apply. Use the desktop UI.

| Method | Path | Input or result |
| --- | --- | --- |
| GET | /queue | Policy, mode, model, active ID, skipped count and projected items |
| GET | /scheduler/settings | Current policy, mode and timing assumptions |
| PUT | /scheduler/settings | `{"policy":"SJF"}` |
| PATCH | /orders/{id}/priority | `{"priority":"HIGH"}` |
| POST | /queue/print-next | 202 with claimed order and PROCESSING |
| POST | /queue/resume | Enable automatic processing |
| POST | /queue/pause | Return to manual mode |
| GET | /scheduler/metrics | Completed attempts with real queue and virtual processing durations |
| POST | /orders/{id}/print | Existing explicit selection in manual mode |

The metrics endpoint reconstructs queue wait from entry to PROCESSING and
virtual processing duration from PROCESSING to READY or FAILED, including
validation and publication overhead. Recovered interruptions have unknown
duration. Neither measure is the simulated service estimate. Simulation
metrics use only the independent virtual clock.

## Complexity and limitations

For n eligible descriptors all four strategies calculate a key in O(1)
and select in O(n) time with O(1) extra selection space. Materializing the
candidate set costs O(n) space plus database and file stat operations over
all queued candidates. The correlated event lookup uses job history, so
database work also depends on event count. A snapshot sort costs O(n log n).
Re-scanning after each projected completion costs O(n squared) time and
O(n) space for every policy. Metrics scan the desk history with storage
proportional to the number of attempts. This is appropriate for the small
single-desk demonstration. Large benchmarks, simultaneous multi-server
operation and live push updates are outside this phase.

## Browser demonstration

The --queue test uses a disposable backend with a 100 ms aging interval to
show promotion without minute-long waits. It verifies effective URGENT while
the base selector remains NORMAL. The usual interval is 60 seconds. See
[Setup](SETUP.md) and [LAN setup](LAN_SETUP.md) for commands.

## Phase 08 queue page

Use /operator/queue. The table and expandable timeline represent the eligible snapshot.
Actual wait starts with server elapsed milliseconds and advances locally with a
monotonic clock until the queue entry disappears. Aging schedules a generic queue
notification for the next uncapped priority boundary. Reconnect and visibility
restoration refresh authoritative snapshots.
The dashboard reports actual virtual rendering separately. Queue changes invalidate cached
projections on commit. Display snapshots can be shared for 500 ms. Dispatch always performs
its own eligibility check. See [Live updates](REALTIME.md). Automatic sign-out offers
pause or continuation. Successful pause allows the active job to finish.
