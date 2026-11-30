"""Nanosecond clocks; bounds are comparable only in a known clock domain."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from threading import Lock
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Stamp:
    t: int
    clock_domain: str
    uncertainty_ms: int | None = None


@dataclass(frozen=True, slots=True)
class Interval:
    lower: int
    upper: int


class Clock(Protocol):
    def now(self) -> Stamp: ...

    def bounds(self, stamp: Stamp, domain: str) -> Interval | None: ...


def from_wire(value: Mapping) -> Stamp:
    return Stamp(value["t"], value["clock_domain"], value.get("uncertainty_ms"))


def to_wire(stamp: Stamp) -> dict:
    result = {"t": stamp.t, "clock_domain": stamp.clock_domain}
    if stamp.uncertainty_ms is not None:
        result["uncertainty_ms"] = stamp.uncertainty_ms
    return result


class ManualClock:
    def __init__(self, start: Stamp):
        self._now = start
        self._lock = Lock()

    def now(self) -> Stamp:
        with self._lock:
            return self._now

    def advance(self, ns: int) -> None:
        if ns < 0:
            raise ValueError("clock cannot rewind")
        with self._lock:
            self._now = replace(self._now, t=self._now.t + ns)

    def bounds(self, stamp: Stamp, domain: str) -> Interval | None:
        if stamp.clock_domain != domain:
            return None
        delta = (stamp.uncertainty_ms or 0) * 1_000_000
        return Interval(stamp.t - delta, stamp.t + delta)


def definitely_before(a: Stamp, b: Stamp, clock: Clock) -> bool | None:
    left, right = clock.bounds(a, b.clock_domain), clock.bounds(b, b.clock_domain)
    if left is None or right is None:
        return None
    return left.upper < right.lower
