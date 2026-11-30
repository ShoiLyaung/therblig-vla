from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from .clock import Stamp


class S0Refusal(ValueError):
    """Controller refused an entire operation without granting partial authority."""


@dataclass(frozen=True, slots=True)
class Reservation:
    leases: tuple[dict, ...]


@dataclass(frozen=True, slots=True)
class Activation:
    started_at: Stamp
    safety_profile: str


@dataclass(frozen=True, slots=True)
class ActionChunk:
    execution_id: str
    controller_epoch: int
    sequence: int
    grants: tuple[tuple[str, int], ...]
    targets: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True)
class ChunkReceipt:
    chunk: ActionChunk
    accepted_at: Stamp


@dataclass(frozen=True, slots=True)
class Settlement:
    record: dict
    dispositions: tuple[dict, ...]
    controller_epoch: int
    protection_epoch: int


class SceneHook(Protocol):
    def on_chunk(self, eid: str, capability_id: str, params: Mapping, chunk: ActionChunk) -> None: ...

    def measured_hold(self, resource_id: str) -> bool: ...


class ExitIntent(Protocol):
    def to_contract(self) -> Mapping: ...


class S0Port(Protocol):
    def preflight(
        self,
        inv: Mapping,
        *,
        object_ref: tuple[str, str] | None = None,
        handoff_modes: Mapping[str, str] | None = None,
    ) -> str | None: ...
    def reserve(
        self,
        eid: str,
        inv: Mapping,
        *,
        object_ref: tuple[str, str] | None = None,
        handoff_modes: Mapping[str, str] | None = None,
    ) -> Reservation: ...
    def activate(self, eid: str) -> Activation: ...
    def apply(self, chunk: ActionChunk) -> ChunkReceipt: ...
    def fence(self, eid: str) -> None: ...
    def settle(self, eid: str, intent: Mapping[str, ExitIntent | Mapping]) -> Settlement: ...
    def controller_record(self, record_id: str) -> dict | None: ...
    def maintained_tokens(self) -> Mapping[str, str]: ...
    def chunk_log(self) -> tuple[ChunkReceipt, ...]: ...
    def evidence(self, *, body_id: str | None = None, resource_ids: Sequence[str] = ()) -> dict: ...
