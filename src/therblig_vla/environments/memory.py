"""Process-local deterministic S0 arbitration and independently readable controller history."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
from math import isfinite
from threading import RLock
from uuid import uuid4

from ..protocol.canonical import sha256_digest
from .clock import Clock, definitely_before, from_wire, to_wire
from .port import (
    ActionChunk,
    Activation,
    ChunkReceipt,
    ExitIntent,
    Reservation,
    S0Refusal,
    SceneHook,
    Settlement,
)

WRITE = frozenset({"DRIVE", "TAKEOVER"})


@dataclass(frozen=True, slots=True)
class Token:
    value: str
    generation: int
    controller_epoch: int
    mode: str
    target: tuple[str, str] | None


class InMemoryS0:
    def __init__(
        self,
        body: Mapping,
        clock: Clock,
        *,
        scene: SceneHook | None = None,
        controller_epoch: int = 3,
        protection_epoch: int = 3,
    ):
        self.clock, self.scene = clock, scene
        self.controller_epoch, self.protection_epoch = controller_epoch, protection_epoch
        self._body_ref = {k: body[k] for k in ("body_id", "profile_revision")}
        self._resources = {r["resource_id"]: deepcopy(r) for r in body["resources"]}
        self._profiles = {p["profile_id"]: p["mode_class"] for p in body["s0_profiles"]}
        self._source = {"id": "s0.memory", "boot_id": str(uuid4())}
        self._lock = RLock()
        self._generation = 1
        self._final_generations = dict.fromkeys(self._resources, self._generation)
        self._tokens: dict[str, Token] = {}
        self._claims = {rid: {} for rid in self._resources}
        self._invocations = {}
        self._handoff_modes = {}
        self._object_refs = {}
        self._digests = {}
        self._history: dict[str, Reservation] = {}
        self._activated: dict[str, Activation] = {}
        self._fenced: set[str] = set()
        self._settled: dict[str, Settlement] = {}
        self._records = {}
        self._sequences = {}
        self._chunks: list[ChunkReceipt] = []

    def _writer(self, rid):
        return next(
            (c for eid, c in self._claims[rid].items() if eid in self._activated and c["access"] in WRITE),
            None,
        )

    def _hold_valid(self, rid, mode):
        if mode == "RETENTION" and self._resources[rid]["kind"] == "END_EFFECTOR" and self.scene is not None:
            return self.scene.measured_hold(rid)
        return True

    def _handoff_valid(self, inv, rid, target, modes):
        token = self._tokens.get(rid)
        return (
            token is not None
            and token.controller_epoch == self.controller_epoch
            and token.value in inv.get("handoff_refs", ())
            and target is not None
            and token.target == target
            and token.mode == modes.get(rid)
            and self._hold_valid(rid, token.mode)
        )

    @staticmethod
    def _lease_expiry(inv):
        deadline = from_wire(inv["start_deadline"])
        return replace(deadline, t=deadline.t + inv["timeout"]["max_runtime_ms"] * 1_000_000)

    def _check(self, inv, target, modes, eid=None):
        if inv["body_ref"] != self._body_ref or inv["safety"]["profile_id"] not in self._profiles:
            return "s0/body"
        if inv["safety"]["expected_protection_epoch"] != self.protection_epoch:
            return "s0/protection_epoch"
        if self._lease_expiry(inv).t > 2**53 - 1:
            return "s0/time_range"
        if target is not None and sum((t["scene_id"], t["entity_id"]) == target for t in inv["targets"]) != 1:
            return "s0/target"
        seen = set()
        for b in inv["bindings"]:
            rid, access = b["resource_id"], b["access"]
            if rid not in self._resources or rid in seen:
                return "s0/resource"
            seen.add(rid)
            others = {c["access"] for owner, c in self._claims[rid].items() if owner != eid}
            token = self._tokens.get(rid)
            if token and token.controller_epoch != self.controller_epoch:
                return "s0/stale_hold"
            if access in ("DEPEND", "TAKEOVER") and not self._handoff_valid(inv, rid, target, modes):
                return "s0/handoff"
            if (access == "DRIVE" and token) or (access in WRITE and others - {"OBSERVE"}):
                return "s0/conflict"
            if access in {"DEPEND", "MAINTAINED"} and others & WRITE:
                return "s0/conflict"
            if access not in WRITE | {"DEPEND", "MAINTAINED", "OBSERVE"}:
                return "s0/access"
        if not definitely_before(self.clock.now(), from_wire(inv["start_deadline"]), self.clock):
            return "s0/start_deadline"
        return None

    def preflight(
        self,
        inv: Mapping,
        *,
        object_ref: tuple[str, str] | None = None,
        handoff_modes: Mapping[str, str] | None = None,
    ) -> str | None:
        with self._lock:
            return self._check(inv, object_ref, handoff_modes or {})

    def reserve(
        self,
        eid: str,
        inv: Mapping,
        *,
        object_ref: tuple[str, str] | None = None,
        handoff_modes: Mapping[str, str] | None = None,
    ) -> Reservation:
        inv = deepcopy(inv)
        modes = dict(handoff_modes or {})
        digest = sha256_digest([inv, object_ref, modes])
        with self._lock:
            if eid in self._history:
                if self._digests[eid] != digest:
                    raise S0Refusal("s0/replay_conflict")
                return deepcopy(self._history[eid])
            if eid in self._fenced or eid in self._settled:
                raise S0Refusal("s0/fenced")
            if reason := self._check(inv, object_ref, modes):
                raise S0Refusal(reason)
            expiry = self._lease_expiry(inv)
            self._generation += 1
            leases = tuple(
                dict(
                    b,
                    execution_id=eid,
                    controller_epoch=self.controller_epoch,
                    generation=self._generation,
                    expires_at=to_wire(expiry),
                )
                for b in inv["bindings"]
            )
            for lease in leases:
                self._claims[lease["resource_id"]][eid] = lease
            self._digests[eid], self._invocations[eid] = digest, inv
            self._handoff_modes[eid] = modes
            self._object_refs[eid] = object_ref
            self._history[eid] = Reservation(leases)
            return deepcopy(self._history[eid])

    def activate(self, eid: str) -> Activation:
        with self._lock:
            if eid in self._fenced or eid in self._settled or eid not in self._history:
                raise S0Refusal("s0/fenced")
            if eid in self._activated:
                return self._activated[eid]
            inv = self._invocations[eid]
            if reason := self._check(inv, self._object_refs[eid], self._handoff_modes[eid], eid):
                raise S0Refusal(reason)
            leases = self._history[eid].leases
            if any(row["controller_epoch"] != self.controller_epoch for row in leases):
                raise S0Refusal("s0/controller_epoch")
            started = self.clock.now()
            if not definitely_before(started, from_wire(inv["start_deadline"]), self.clock):
                raise S0Refusal("s0/start_deadline")
            for row in leases:
                if row["access"] == "TAKEOVER":
                    del self._tokens[row["resource_id"]]
            self._activated[eid] = Activation(started, inv["safety"]["profile_id"])
            return self._activated[eid]

    def apply(self, chunk: ActionChunk) -> ChunkReceipt:
        with self._lock:
            eid = chunk.execution_id
            if eid not in self._activated or eid in self._fenced or eid in self._settled:
                raise S0Refusal("s0/inactive")
            inv = self._invocations[eid]
            now = self.clock.now()
            if (
                chunk.controller_epoch != self.controller_epoch
                or inv["safety"]["expected_protection_epoch"] != self.protection_epoch
            ):
                raise S0Refusal("s0/epoch")
            started = self._activated[eid].started_at
            limit = replace(started, t=started.t + inv["timeout"]["max_runtime_ms"] * 1_000_000)
            if not definitely_before(now, limit, self.clock):
                raise S0Refusal("s0/expired")
            grants = {}
            allowed = set()
            for row in self._history[eid].leases:
                rid, access = row["resource_id"], row["access"]
                if row["controller_epoch"] != chunk.controller_epoch or not definitely_before(
                    now, from_wire(row["expires_at"]), self.clock
                ):
                    raise S0Refusal("s0/stale_grant")
                if access == "DEPEND" and not self._handoff_valid(
                    inv, rid, self._object_refs[eid], self._handoff_modes[eid]
                ):
                    raise S0Refusal("s0/dependency_lost")
                if access in WRITE:
                    grants[rid] = row["generation"]
                    allowed.update(self._resources[rid]["axes"])
            if not grants or len(chunk.grants) != len(grants) or dict(chunk.grants) != grants:
                raise S0Refusal("s0/grant_set")
            if type(chunk.sequence) is not int or chunk.sequence <= self._sequences.get(eid, 0):
                raise S0Refusal("s0/sequence")
            axes = {axis for axis, _ in chunk.targets}
            if (
                not axes
                or len(axes) != len(chunk.targets)
                or not axes <= allowed
                or not all(type(v) in (float, int) and isfinite(v) for _, v in chunk.targets)
            ):
                raise S0Refusal("s0/axis")
            if self.scene is not None:
                self.scene.on_chunk(
                    eid, inv["capability_ref"]["capability_id"], deepcopy(inv["params"]), chunk
                )
            receipt = ChunkReceipt(chunk, now)
            self._sequences[eid] = chunk.sequence
            self._chunks.append(receipt)
            return receipt

    def fence(self, eid: str) -> None:
        with self._lock:
            self._fenced.add(eid)

    def settle(self, eid: str, intent: Mapping[str, ExitIntent | Mapping]) -> Settlement:
        with self._lock:
            if eid in self._settled:
                return deepcopy(self._settled[eid])
            ref = "terminal." + eid
            history, dispositions = [], []
            leases = self._history.get(eid, Reservation(())).leases
            exits = {
                role: entry if isinstance(entry, Mapping) else entry.to_contract()
                for role, entry in intent.items()
            }
            # A canceled execution has no successful-exit intent. A measured retained payload
            # still belongs to S0, including one taken over before the first release chunk.
            modes = {}
            for row in leases:
                rid = row["resource_id"]
                existing = self._tokens.get(rid)
                if row["access"] == "OBSERVE":
                    modes[rid] = existing.mode if existing else None
                    continue
                exit_row = exits.get(row["role"], {})
                mode = existing.mode if existing else None
                if eid in self._activated and row["access"] in WRITE | {"MAINTAINED"}:
                    if exit_row.get("disposition") == "KEEP_MAINTAINED":
                        mode = exit_row["mode_class"]
                    elif self._resources[rid]["kind"] == "END_EFFECTOR" and (
                        self.scene is not None
                        or (not exits and row["access"] == "TAKEOVER" and eid not in self._sequences)
                    ):
                        mode = "RETENTION"
                modes[rid] = mode if mode and self._hold_valid(rid, mode) else None

            for row in leases:
                rid = row["resource_id"]
                mode = modes[rid]
                token = self._tokens.get(rid)
                if mode is None:
                    self._tokens.pop(rid, None)
                    token = None
                elif token is None:
                    self._generation += 1
                    token = Token(
                        f"tok.{self._source['boot_id']}.{rid}.{self._generation}",
                        self._generation,
                        row["controller_epoch"],
                        mode,
                        self._object_refs[eid],
                    )
                    self._tokens[rid] = token
                shared = {"resource_id": rid, "final_owner": "s0.local", "disposition": "RELEASED"}
                if token and row["access"] != "OBSERVE":
                    shared.update(disposition="MAINTAINED", maintained_token=token.value)
                final_generation = token.generation if token else row["generation"]
                if row["access"] == "OBSERVE":
                    final_generation = self._final_generations[rid]
                    if writer := self._writer(rid):
                        shared["final_owner"] = writer["execution_id"]
                        final_generation = writer["generation"]
                else:
                    self._final_generations[rid] = final_generation
                grant = {k: row[k] for k in ("access", "generation", "controller_epoch")}
                history.append(
                    {
                        **shared,
                        "grants": [grant],
                        "final_generation": final_generation,
                    }
                )
                dispositions.append({**shared, "s0_record_ref": ref})
                del self._claims[rid][eid]
            record = {
                "record_id": ref,
                "body_id": self._body_ref["body_id"],
                "execution_id": eid,
                "source": dict(self._source),
                "captured_at": to_wire(self.clock.now()),
                "summary": "Settled by in-memory controller",
                "activated": eid in self._activated,
                "resources": history,
                "stable": True,
                "state_ref": "state." + eid,
            }
            self._records[ref] = record
            self._settled[eid] = Settlement(
                record, tuple(dispositions), self.controller_epoch, self.protection_epoch
            )
            return deepcopy(self._settled[eid])

    def evidence(self, *, body_id: str | None = None, resource_ids: Sequence[str] = ()) -> dict:
        with self._lock:
            now = to_wire(self.clock.now())
            if body_id not in (None, self._body_ref["body_id"]) or set(resource_ids) - self._resources.keys():
                return {"availability": "UNAVAILABLE", "reason_code": "s0/unknown_scope", "checked_at": now}
            scope = dict.fromkeys(resource_ids or self._resources)
            if any(
                rid in self._tokens and self._tokens[rid].controller_epoch != self.controller_epoch
                for rid in scope
            ):
                return {"availability": "UNAVAILABLE", "reason_code": "s0/stale_hold", "checked_at": now}
            rows = []
            for rid in scope:
                claims = self._claims[rid]
                token = self._tokens.get(rid)
                claim = self._writer(rid)
                writer = claim["execution_id"] if claim else None
                mode = token.mode if token else "HOLD"
                if writer is not None:
                    mode = self._profiles[self._activated[writer].safety_profile]
                rows.append(
                    {
                        "resource_id": rid,
                        "owner": writer or "s0.local",
                        "mode_class": mode,
                        "stable": "TRUE",
                        "active_claims": [
                            {k: c[k] for k in ("execution_id", "access", "generation")}
                            for c in claims.values()
                        ],
                        "dependent_execution_ids": [
                            eid for eid, c in claims.items() if c["access"] == "DEPEND"
                        ],
                        "protection_ids": [],
                    }
                )
            return {
                "availability": "AVAILABLE",
                "body_ref": dict(self._body_ref),
                "source": dict(self._source),
                "captured_at": now,
                "controller_epoch": self.controller_epoch,
                "protection_epoch": self.protection_epoch,
                "boot_fenced": False,
                "measured_state_ref": f"state.current.{self._generation}",
                "resources": rows,
            }

    def controller_record(self, record_id: str) -> dict | None:
        with self._lock:
            return deepcopy(self._records.get(record_id))

    def maintained_tokens(self) -> Mapping[str, str]:
        with self._lock:
            return {rid: token.value for rid, token in self._tokens.items()}

    def chunk_log(self) -> tuple[ChunkReceipt, ...]:
        with self._lock:
            return tuple(self._chunks)
