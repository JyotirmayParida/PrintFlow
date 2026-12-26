"""Run with python -m backend.app.scheduling.simulator [optional-workload.json]."""

import json
from argparse import ArgumentParser
from dataclasses import asdict, dataclass
from pathlib import Path

from .policy import Job, Model, Policy, Priority, choose, integer


@dataclass(frozen=True)
class Run:
    id: int
    start_ms: int
    end_ms: int
    wait_ms: int
    turnaround_ms: int
    response_ms: int


DEFAULT = Model()


def simulate(jobs, policy, model=DEFAULT, start=0):
    integer(start, 0)
    remaining = {j.id: j for j in jobs}
    if len(remaining) != len(jobs):
        raise ValueError("Duplicate job identifier")
    runs = []
    now = start
    while remaining:
        now = max(now, min(j.arrival for j in remaining.values()))
        job = choose(remaining.values(), policy, now, model)
        end = now + job.service(model)
        wait = now - job.arrival
        runs.append(Run(job.id, now, end, wait, end - job.arrival, wait))
        del remaining[job.id]
        now = end
    return runs


def metrics(runs):
    elapsed = runs[-1].end_ms if runs else 0
    busy = sum(r.end_ms - r.start_ms for r in runs)
    mean_wait = sum(r.wait_ms for r in runs) / (len(runs) or 1)
    return dict(
        completed=len(runs),
        makespan_ms=elapsed,
        busy_ms=busy,
        mean_wait_ms=mean_wait,
        max_wait_ms=max((r.wait_ms for r in runs), default=0),
        mean_turnaround_ms=sum(r.turnaround_ms for r in runs) / (len(runs) or 1),
        mean_response_ms=mean_wait,
        throughput_per_second=len(runs) * 1000 / (elapsed or 1),
        utilization=busy / (elapsed or 1),
    )


def example():
    return [Job(1, 0, 20, 2), Job(2, 0, 2), Job(3, 0, 10), Job(4, 0, 4)]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("workload", nargs="?", type=Path)
    args = parser.parse_args()
    jobs, model = example(), Model()
    if args.workload:
        data = json.loads(args.workload.read_text(encoding="utf8"))
        model = Model(**data.get("model", {}))
        jobs = [
            Job(**(row | {"priority": Priority[row.get("priority", "NORMAL")]}))
            for row in data["jobs"]
        ]
    for policy in Policy:
        runs = simulate(jobs, policy, model)
        print(
            json.dumps(dict(policy=policy, runs=list(map(asdict, runs)), metrics=metrics(runs)))
        )


if __name__ == "__main__":
    main()
