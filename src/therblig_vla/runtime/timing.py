from collections.abc import Mapping
from dataclasses import replace

from ..environments.clock import Clock, definitely_before, from_wire

NS_PER_MS = 1_000_000


def valid_window(inv: Mapping, limits: Mapping, clock: Clock) -> bool:
    issued, deadline = from_wire(inv["issued_at"]), from_wire(inv["start_deadline"])
    if issued.clock_domain != deadline.clock_domain:
        return False
    budget = inv["timeout"]
    return (
        issued.t < deadline.t
        and definitely_before(clock.now(), deadline, clock) is True
        and deadline.t <= issued.t + budget["start_within_ms"] * NS_PER_MS
        and all(budget[k] <= limits[k] for k in ("start_within_ms", "max_runtime_ms"))
    )


def within_runtime(start: Mapping, budget_ms: int, clock: Clock) -> bool:
    stamp = from_wire(start)
    return definitely_before(clock.now(), replace(stamp, t=stamp.t + budget_ms * NS_PER_MS), clock) is True
