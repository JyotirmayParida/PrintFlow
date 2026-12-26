"""Deterministic non-preemptive scheduling in integer milliseconds."""

from dataclasses import dataclass
from enum import IntEnum, StrEnum


class Priority(IntEnum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    URGENT = 3


class Policy(StrEnum):
    FCFS = "FCFS"
    SJF = "SJF"
    PRIORITY = "PRIORITY"
    AGING = "AGING"


def integer(value, minimum, maximum=2**63 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Invalid integer or out of bounds")


@dataclass(frozen=True, slots=True)
class Model:
    setup_ms: int = 0
    mono_ms: int = 3000
    colour_ms: int = 6000
    aging_ms: int = 60000

    def __post_init__(self):
        integer(self.setup_ms, 0, 86400000)
        for n in (self.mono_ms, self.colour_ms, self.aging_ms):
            integer(n, 1, 86400000)


@dataclass(frozen=True, slots=True)
class Job:
    id: int
    arrival: int
    pages: int
    copies: int = 1
    mode: str = "mono"
    priority: Priority = Priority.NORMAL
    duration: int | None = None

    def __post_init__(self):
        integer(self.id, 1)
        integer(self.arrival, 0)
        integer(self.pages, 1, 20)
        integer(self.copies, 1, 5)
        if self.mode not in ("mono", "colour") or not isinstance(self.priority, Priority):
            raise ValueError("Invalid mode or priority")
        if self.duration is not None:
            integer(self.duration, 1)

    def service(self, model):
        rate = model.mono_ms if self.mode == "mono" else model.colour_ms
        return self.duration or model.setup_ms + self.pages * self.copies * rate

    def effective(self, now, model):
        bonus = max(0, now - self.arrival) // model.aging_ms
        return Priority(min(Priority.URGENT, self.priority + bonus))


# Strategies supply the primary key. All four share the same stable tie break.
STRATEGIES = {
    Policy.FCFS: lambda j, t, m: 0,
    Policy.SJF: lambda j, t, m: j.service(m),
    Policy.PRIORITY: lambda j, t, m: -j.priority,
    Policy.AGING: lambda j, t, m: -j.effective(t, m),
}


def ranking(policy, now, model):
    primary = STRATEGIES[Policy(policy)]
    return lambda j: (primary(j, now, model), j.arrival, j.id)


def choose(jobs, policy, now, model):
    return min(
        (j for j in jobs if j.arrival <= now), key=ranking(policy, now, model), default=None
    )
