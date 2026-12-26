from dataclasses import FrozenInstanceError

import pytest

from backend.app.scheduling.policy import Job, Model, Policy, choose
from backend.app.scheduling.policy import Priority as P
from backend.app.scheduling.simulator import example, metrics, simulate


@pytest.mark.parametrize(
    ("policy", "order", "wait", "avg", "turn"),
    [
        ("FCFS", [1, 2, 3, 4], [0, 120, 126, 156], 100.5, 142.5),
        ("SJF", [2, 4, 3, 1], [0, 6, 18, 48], 18, 60),
    ],
)
def test_reference(policy, order, wait, avg, turn):
    jobs = example()
    runs = simulate(jobs, policy)
    assert [r.id for r in runs] == order
    assert [r.wait_ms for r in runs] == [w * 1000 for w in wait]
    assert all(r.response_ms == r.wait_ms for r in runs)
    assert metrics(runs) == dict(
        completed=4,
        makespan_ms=168000,
        busy_ms=168000,
        mean_wait_ms=avg * 1000,
        mean_response_ms=avg * 1000,
        max_wait_ms=max(wait) * 1000,
        mean_turnaround_ms=turn * 1000,
        throughput_per_second=4 / 168,
        utilization=1,
    )
    assert jobs == example() and simulate(jobs, policy) == runs


def test_pair():
    jobs = [Job(1, 0, 6), Job(2, 0, 3)]
    assert [metrics(simulate(jobs, p))["mean_wait_ms"] for p in ("FCFS", "SJF")] == [9000, 4500]


@pytest.mark.parametrize("policy", list(Policy))
def test_ties(policy):
    jobs = [Job(2, 1, 2), Job(3, 0, 2), Job(1, 1, 2)]
    assert [r.id for r in simulate(jobs, policy)] == [3, 1, 2]
    assert not any(metrics(simulate([], policy)).values())
    assert choose(jobs, policy, -1, Model()) is None


@pytest.mark.parametrize(
    ("seconds", "level"),
    [
        (0, 0),
        (59999, 0),
        (60000, 1),
        (60001, 1),
        (119999, 1),
        (120000, 2),
        (120001, 2),
        (179999, 2),
        (180000, 3),
        (180001, 3),
        (9999999, 3),
    ],
)
def test_boundaries(seconds, level):
    job = Job(1, 100, 2, priority=P.LOW)
    assert job.effective(100 + seconds, Model()) == level
    assert job.effective(0, Model()) == P.LOW
    assert job.priority == P.LOW
    with pytest.raises(FrozenInstanceError):
        job.priority = P.HIGH


def test_starvation():
    jobs = [
        Job(1, 0, 1, priority=P.URGENT, duration=180000),
        Job(2, 0, 1, priority=P.LOW),
        Job(3, 170000, 1, priority=P.URGENT),
    ]
    assert [r.id for r in simulate(jobs, "PRIORITY")] == [1, 3, 2]
    assert [r.id for r in simulate(jobs, "AGING")] == [1, 2, 3]


def test_non_preemption_and_idle():
    jobs = [Job(1, 2000, 3), Job(2, 2500, 1), Job(3, 20000, 1)]
    runs = simulate(jobs, "SJF")
    assert [(r.id, r.start_ms, r.end_ms) for r in runs] == [
        (1, 2000, 11000),
        (2, 11000, 14000),
        (3, 20000, 23000),
    ]
    assert metrics(runs)["utilization"] == 15 / 23
    assert runs[1].wait_ms == 8500


def test_model():
    model = Model(500, 2000, 6000)
    jobs = [Job(1, 0, 1, 2, "colour"), Job(2, 0, 3)]
    assert jobs[0].service(model) == 12500
    assert choose(jobs, "SJF", 0, model) == jobs[1]
    assert metrics(simulate(jobs[:1], "FCFS", model))["max_wait_ms"] == 0


@pytest.mark.parametrize(
    "params",
    [
        {"aging_ms": 0},
        {"mono_ms": 0},
        {"colour_ms": -1},
        {"setup_ms": -1},
        {"aging_ms": 0.5},
        {"mono_ms": True},
    ],
)
def test_bad_model(params):
    with pytest.raises(ValueError):
        Model(**params)


def test_invalid_jobs():
    with pytest.raises(ValueError):
        simulate([Job(1, 0, 1)] * 2, "SJF")
    with pytest.raises(ValueError):
        Job(1, 0, 1, duration=0)


def test_projection_advances_clock():
    jobs = [
        Job(1, 0, 1, priority=P.URGENT, duration=180000),
        Job(2, 0, 1, priority=P.LOW),
        Job(3, 0, 1, priority=P.HIGH),
    ]
    assert choose(jobs[1:], "AGING", 0, Model()).id == 3
    assert [r.id for r in simulate(jobs, "AGING")] == [1, 2, 3]
