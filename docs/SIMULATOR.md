# Discrete-event simulator

Run from PowerShell at the project root. No server, database, documents or
physical printer are involved. Each command emits one JSON line per policy.

```powershell
.\.venv\Scripts\python.exe -m backend.app.scheduling.simulator
.\.venv\Scripts\python.exe -m backend.app.scheduling.simulator docs\aging-example.json
.\.venv\Scripts\python.exe -m pytest backend/tests/test_policy.py -q
```

A workload file contains a jobs array and optional model object. Times are
integer milliseconds. Each job needs a unique positive integer id, arrival
at or after zero and pages (1 to 20). Defaults are copies 1, mode mono and
priority NORMAL. A positive duration overrides the estimator. Valid modes are
mono and colour. The optional model accepts setup_ms, mono_ms, colour_ms and
aging_ms. Defaults match the application defaults. The standalone CLI reads
only the supplied file and uses no application .env overrides.

## Model and metrics

The [simulator](../backend/app/scheduling/simulator.py) uses the same
[selection function](../backend/app/scheduling/policy.py) as Print Next.
It does not mutate the input. The ordered runs array gives execution order.

```text
clock = 0
while work remains
    clock = max(clock, earliest remaining arrival)
    job = choose among arrived jobs at clock
    start = clock
    clock += job service time
    record job, start, completion and delays
    remove job
```

One non-preemptive printer performs one service per job. Clock jumps include
initial and intermediate idle periods. The observation window starts at 0
and ends at the final completion. Standalone metrics use this window.
Production projections start at the current timestamp and use only projected
start offsets. They never feed epoch timestamps into simulation metrics.

| Quantity | Formula |
| --- | --- |
| Waiting | start minus arrival |
| Response | first start minus arrival, equal to waiting in this model |
| Turnaround | completion minus arrival |
| Means | sum of each quantity divided by job count |
| Maximum wait | largest wait |
| Makespan | last completion minus zero |
| Throughput | completed jobs times 1000 divided by makespan in ms |
| Utilization | sum of service times divided by makespan, as a fraction |

The empty workload returns zero for every metric. Start, finish and service
use integer arithmetic. Means and ratios can be fractional. For example,
arrival at 2 s with 9 s service, arrival at 2.5 s with 3 s service and
arrival at 20 s with 3 s service lead to idle 0-2, work 2-14, idle 14-20,
work 20-23. Utilization is 15/23. The short second job cannot preempt the first.

## Hand verification

A through D correspond to IDs 1 through 4. All arrive at zero. At 3 seconds
per monochrome impression and zero setup, A takes 20 x 2 x 3 = 120 seconds,
B takes 6 seconds, C takes 30 seconds and D takes 12 seconds.

```text
Gantt charts (seconds, intervals shown symbolically)
FCFS   0 | A | 120 | B | 126 | C | 156 | D | 168
SJF    0 | B |   6 | D |  18 | C |  48 | A | 168
```

| Metric | FCFS | SJF |
| --- | --- | --- |
| Execution order | A B C D | B D C A |
| Waits in execution order, s | 0, 120, 126, 156 | 0, 6, 18, 48 |
| Mean wait and response, s | 402 / 4 = 100.5 | 72 / 4 = 18 |
| Maximum wait, s | 156 | 48 |
| Mean turnaround, s | 570 / 4 = 142.5 | 240 / 4 = 60 |
| Makespan, s | 168 | 168 |
| Utilization | 100% | 100% |
| Throughput | 4/168 jobs/s | 4/168 jobs/s |

SJF reduces mean waiting by 82.5 seconds for this particular workload.
Job A waits 48 seconds longer. This example cannot establish general
performance. For the separate six-page then three-page example, the two
waits are 0 and 18 seconds under FCFS, or 0 and 9 under SJF. Means are
9 and 4.5 seconds respectively.

## Independent aging example

In [the example file](aging-example.json) urgent job 1 occupies 0-180 s.
Low job 2 waits from zero. Urgent job 3 arrives at 170 s. Pure priority
gives 1,3,2 and job 2 waits 183 seconds. Aging gives 1,2,3 because job 2
reaches effective URGENT at 180 seconds and wins the arrival tie-break.
The test suite also checks immediately before, at and after each threshold,
mixed modes, identical arrivals, immutable input and deterministic reruns.

Repeated scans cost O(n squared) time and O(n) space. No wall-clock sleeps,
physical measurements or empirical benchmark claims are involved. See
[Scheduling](SCHEDULING.md) for the live dispatcher and its limitations.
