"""Single-controller execution engine. Only step() drives reservation, activation and policy sessions."""

import json
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass

from ..environments.clock import Clock, to_wire
from ..environments.port import ActionChunk, S0Port, S0Refusal
from ..policies.base import Completion, PolicyContext, grounded_object_id
from ..policies.registry import PolicyRegistry
from ..protocol.canonical import jcs_bytes, sha256_digest
from ..protocol.cards import PROTOCOL_VERSION, Publication
from ..protocol.validation import ContractViolation, WireJsonError, parse_wire_json, validate_embedded
from .ids import IdSource
from .ledger import SqliteLedger
from .timing import valid_window, within_runtime

TERMINAL = frozenset({"FAILED", "CANCELED", "SUCCEEDED"})


@dataclass(frozen=True, slots=True)
class Reply:
    status: int
    media_type: str
    body: bytes


def success(value):
    return Reply(200, "application/json", jcs_bytes(value))


def problem(status, reason):
    return Reply(status, "application/problem+json", jcs_bytes({"status": status, "reason_code": reason}))


class _UnverifiedSettlement(RuntimeError):
    pass


def _confirmed_history(leases, resources):
    def identity(rid, grant):
        return rid, grant["access"], grant["controller_epoch"], grant["generation"]

    confirmed = sorted(identity(lease["resource_id"], lease) for lease in leases)
    reported = sorted(identity(row["resource_id"], grant) for row in resources for grant in row["grants"])
    return confirmed == reported


def historical_join(execution: dict, s0: S0Port) -> bool:
    result = execution["result"]
    record = result["evidence"]["controller_summary"]
    if (
        s0.controller_record(record["record_id"]) != record
        or (record["execution_id"], record["body_id"])
        != (execution["execution_id"], execution["body_ref"]["body_id"])
        or (result["body_ref"], result["execution_id"]) != (execution["body_ref"], execution["execution_id"])
        or ("started_at" in execution) != record["activated"]
        or result["terminal_state"] != execution["state"]
        or result["quiescence"]["measured_state_ref"] != record["state_ref"]
    ):
        return False
    history = {r["resource_id"]: r for r in record["resources"]}
    rows = result["resource_dispositions"]
    acquired = result["acquired_resources"]
    if not len(rows) == len(history) == len(record["resources"]) == len(acquired) == len(set(acquired)):
        return False
    if not set(acquired) == history.keys() == {d["resource_id"] for d in rows}:
        return False
    for d in rows:
        h = history[d["resource_id"]]
        if d["s0_record_ref"] != record["record_id"] or any(
            d.get(k) != h.get(k) for k in ("disposition", "final_owner", "maintained_token")
        ):
            return False
        if d["disposition"] == "TRANSFERRED" and (
            d["recipient_owner"] != h["final_owner"]
            or d["new_generation"] != h["final_generation"]
            or d["new_generation"] <= max(g["generation"] for g in h["grants"])
        ):
            return False
    return True


def _call_policy(callback, *args):
    try:
        return callback(*args)
    except Exception as exc:
        raise ValueError("policy callback failed") from exc


class Runtime:
    def __init__(
        self,
        publication: Publication,
        s0: S0Port,
        policies: PolicyRegistry,
        clock: Clock,
        ledger: SqliteLedger,
        *,
        ids: IdSource,
    ):
        self.publication, self.s0, self.policies = publication, s0, policies
        self.clock, self.ledger, self.ids = clock, ledger, ids
        self.validators = publication.validators
        self._cards = {a.card["capability_id"]: a for a in publication.cards}
        self._covered_from = json.loads(ledger.covered_from(self._now()))
        self._sessions = {}

    def _now(self):
        return to_wire(self.clock.now())

    def _request(self, op, raw):
        value = parse_wire_json(raw)
        self.validators.validate_request(op, value)
        return value

    def _evidence(self, inv):
        return self._current_scope(inv["body_ref"]["body_id"], [b["resource_id"] for b in inv["bindings"]])

    def _controller_binding(self, card, inv):
        sem = card["semantics"]
        retention = any(p["id"] == "generic/retention_valid@1" for p in sem["preconditions"])
        entity = grounded_object_id(card, inv["params"])
        target = next(
            ((t["scene_id"], t["entity_id"]) for t in inv["targets"] if t["entity_id"] == entity), None
        )
        left = {row["role"]: row.get("mode_class") for row in sem["state_left"]}
        modes = {}
        for b in inv["bindings"]:
            if b["access"] in {"DEPEND", "TAKEOVER"}:
                rid = b["resource_id"]
                mode = left.get(b["role"])
                if retention and self.publication.body.kind(rid) == "END_EFFECTOR":
                    mode = "RETENTION"
                if mode:
                    modes[rid] = mode
        return {"object_ref": target, "handoff_modes": modes}

    def _reason(self, inv, assembled):
        if inv["protocol_version"] != PROTOCOL_VERSION or assembled is None:
            return "admission/unpublished"
        card = assembled.card
        ref = inv["capability_ref"]
        if any(ref[k] != card[k] for k in ref):
            return "admission/card_revision"
        sem = card["semantics"]
        if card["interaction"] != "EXECUTION" or sem["composition"] not in ("ATOMIC", "PROVIDER_COMPOSITE"):
            return "admission/non_executable"
        template = assembled.selection.template
        if (
            template not in self.policies.templates()
            or self.policies.for_template(template).version != card["policy_version"]
        ):
            return "admission/policy_version"
        try:
            validate_embedded(card["parameter_schema"], inv["params"])
        except ContractViolation:
            return "admission/parameters"
        entities = {e["entity_id"]: e for e in inv["targets"]}
        excluded = {e["entity_id"] for e in inv.get("forbidden_targets", ())}
        grounding = sem["grounding"]
        if (
            len(entities) != len(inv["targets"])
            or entities.keys() & excluded
            or any(
                not isinstance(entity := inv["params"].get(k), str)
                or entity not in entities
                or not set(entities[entity]["grounding"]).intersection(grounding["accepted_kinds"])
                for k in grounding["target_params"]
            )
        ):
            return "admission/grounding"
        body = self.publication.body
        if body.ref != f"{inv['body_ref']['body_id']}@{inv['body_ref']['profile_revision']}":
            return "admission/body_revision"
        resources = body.resources
        expected = {r["role"]: r for r in sem["resources"]}
        bound = {}
        seen = set()
        for binding in inv["bindings"]:
            role, rid = binding["role"], binding["resource_id"]
            spec = expected.get(role)
            if (
                role in bound
                or rid in seen
                or rid not in resources
                or spec is None
                or spec["kind"] != body.kind(rid)
                or spec["access"] != binding["access"]
            ):
                return "admission/bindings"
            bound[role] = rid
            seen.add(rid)
        if any(r["required"] and role not in bound for role, r in expected.items()):
            return "admission/missing_role"
        for pred in sem["preconditions"]:
            if pred["id"] == "generic/mounted_on@1":
                child, parent = pred["args"]
                if (
                    child in bound
                    and parent in bound
                    and resources[bound[child]].get("parent_resource_id") != bound[parent]
                ):
                    return "admission/mounted_on"
        try:
            self.publication.writable_tracks(assembled.selection, inv["bindings"])
        except ValueError:
            return "admission/bindings"
        profiles = {p["profile_id"] for p in body.s0_profiles}
        required = card["body_requirements"]
        if (
            not set(required["resource_kinds"]) <= {r["kind"] for r in resources.values()}
            or not set(required["required_profiles"]) <= profiles
            or inv["safety"]["profile_id"] not in profiles.intersection(card["limits"]["safety_profiles"])
        ):
            return "admission/body_requirements"
        if not valid_window(inv, card["limits"], self.clock):
            return "admission/time_window"
        if self._isolated(inv["body_ref"]["body_id"], seen):
            return "admission/isolated"
        return self.s0.preflight(inv, **self._controller_binding(card, inv))

    def create(self, raw: bytes, *, header_key: str | None) -> Reply:
        try:
            inv = self._request("createExecution", raw)
        except (WireJsonError, ContractViolation):
            return problem(400, "transport/invalid_request")
        key, iid = inv["idempotency_key"], inv["invocation_id"]
        if header_key is not None and header_key != key:
            return problem(400, "transport/key_mismatch")
        digest = sha256_digest(inv)
        assembled = self._cards.get(inv["capability_ref"]["capability_id"])
        receipt = {"protocol_version": PROTOCOL_VERSION, "invocation_id": iid, "status": "PENDING"}
        with self.ledger.lock:
            with self.ledger.transaction() as db:
                existing = db.execute(
                    "SELECT * FROM admissions WHERE request_key=? OR invocation_id=?", (key, iid)
                ).fetchall()
                if existing:
                    row = existing[0]
                    if len(existing) != 1 or (row["request_key"], row["invocation_id"], row["digest"]) != (
                        key,
                        iid,
                        digest,
                    ):
                        return problem(409, "transport/idempotency_conflict")
                    return Reply(200, "application/json", row["receipt"])
                eid = self.ids.execution(iid)
                db.execute(
                    "INSERT INTO admissions VALUES (?,?,?,?,?,?,?)",
                    (iid, key, digest, raw, eid, assembled.wire if assembled else None, jcs_bytes(receipt)),
                )
            reason = self._reason(inv, assembled)
            with self.ledger.transaction() as db:
                if reason:
                    receipt.update(status="REJECTED", reason_code=reason)
                else:
                    receipt.update(status="ADMITTED", execution_id=eid)
                    now = self._now()
                    doc = {
                        "protocol_version": PROTOCOL_VERSION,
                        "execution_id": eid,
                        "invocation_id": iid,
                        "body_ref": inv["body_ref"],
                        "state": "ADMITTED",
                        "revision": 1,
                        "admitted_at": now,
                        "updated_at": now,
                        "leases": [],
                        "cancel": {"state": "NONE"},
                        "core_evidence": self._evidence(inv),
                    }
                    db.execute(
                        "INSERT INTO executions(execution_id,snapshot,runnable) VALUES (?,?,1)",
                        (eid, jcs_bytes(doc)),
                    )
                reply = success(receipt)
                db.execute("UPDATE admissions SET receipt=? WHERE invocation_id=?", (reply.body, iid))
            return reply

    def _isolated(self, body_id, resources):
        # A fresh process cannot re-authorize scopes of unresolved executions.
        return self.ledger.isolated_scope(body_id, resources)

    def get(self, execution_id: str) -> Reply:
        with self.ledger.lock:
            row = self.ledger.get(
                "SELECT snapshot,invocation,runnable FROM executions JOIN admissions "
                "USING(execution_id) WHERE execution_id=?",
                (execution_id,),
            )
            if row is None:
                return problem(404, "transport/unknown_execution")
            inv, doc = json.loads(row["invocation"]), json.loads(row["snapshot"])
            doc["core_evidence"] = self._current_scope(
                inv["body_ref"]["body_id"], [b["resource_id"] for b in inv["bindings"]]
            )
            return success(doc)

    def _current_scope(self, body_id, resources):
        reason = "s0/isolated"
        if not self._isolated(body_id, resources):
            try:
                return self.s0.evidence(body_id=body_id, resource_ids=resources)
            except Exception:  # The controller port may fail independently of the authoritative ledger.
                reason = "s0/unavailable"
        return {"availability": "UNAVAILABLE", "checked_at": self._now(), "reason_code": reason}

    def lookup(self, invocation_id: str, *, body_id: str | None, resource_ids: Sequence[str]) -> Reply:
        with self.ledger.lock:
            row = self.ledger.get(
                "SELECT receipt,invocation FROM admissions WHERE invocation_id=?", (invocation_id,)
            )
            if row:
                receipt, inv = json.loads(row["receipt"]), json.loads(row["invocation"])
                body_id = inv["body_ref"]["body_id"]
                resource_ids = [b["resource_id"] for b in inv["bindings"]]
            else:
                receipt = {
                    "protocol_version": PROTOCOL_VERSION,
                    "invocation_id": invocation_id,
                    "status": "ABSENT",
                }
            return success(
                dict(
                    receipt,
                    checked_at=self._now(),
                    ledger_covered_from=self._covered_from,
                    core_evidence=self._current_scope(body_id, resource_ids),
                )
            )

    def cancel(self, execution_id: str, raw: bytes, *, header_key: str | None) -> Reply:
        try:
            req = self._request("cancelExecution", raw)
        except (WireJsonError, ContractViolation):
            return problem(400, "transport/invalid_request")
        if req["protocol_version"] != PROTOCOL_VERSION:
            return problem(400, "transport/unsupported_version")
        if header_key != req["idempotency_key"] or execution_id != req["execution_id"]:
            return problem(400, "transport/cancel_mismatch")
        digest = sha256_digest(req)
        with self.ledger.transaction() as db:
            old = db.execute(
                "SELECT digest,body FROM cancels LEFT JOIN cancel_replies USING(request_key) "
                "WHERE request_key=?",
                (header_key,),
            ).fetchone()
            if old:
                if old["digest"] != digest:
                    return problem(409, "transport/idempotency_conflict")
                if old["body"] is None:
                    return problem(503, "ledger/receipt_unavailable")
                return Reply(200, "application/json", old["body"])
            row = db.execute(
                "SELECT snapshot,runnable,invocation FROM executions JOIN admissions USING(execution_id) "
                "WHERE execution_id=?",
                (execution_id,),
            ).fetchone()
            if row is None:
                return problem(404, "transport/unknown_execution")
            doc = json.loads(row["snapshot"])
            if row["runnable"] < 0:
                return problem(503, "s0/isolated")
            db.execute("INSERT INTO cancels VALUES (?,?,?)", (header_key, execution_id, digest))
            if doc["cancel"]["state"] == "NONE":
                now = self._now()
                cancel = {"requested_at": now}
                if doc["state"] in TERMINAL:
                    cancel["state"] = "TOO_LATE"
                else:
                    self.s0.fence(execution_id)
                    cancel.update(state="ACCEPTED", accepted_at=now)
                    if doc["state"] == "RUNNING":
                        doc["state"] = "STOPPING"
                doc.update(cancel=cancel, updated_at=now, revision=doc["revision"] + 1)
                db.execute(
                    "UPDATE executions SET snapshot=? WHERE execution_id=?", (jcs_bytes(doc), execution_id)
                )
            doc["core_evidence"] = self._evidence(json.loads(row["invocation"]))
            reply = success(doc)
            db.execute("INSERT INTO cancel_replies VALUES (?,?)", (header_key, reply.body))
        return reply

    def _finish(self, doc, inv, card, state, reason, completion=None):
        eid = doc["execution_id"]
        self.s0.fence(eid)
        intent = {r["role"]: r for r in card["semantics"]["state_left"]} if state == "SUCCEEDED" else {}
        settled = self.s0.settle(eid, intent)
        record = settled.record
        rows = list(settled.dispositions)
        self.validators.validate_schema(
            "result.schema.json#/properties/evidence/properties/controller_summary", record
        )
        self.validators.validate_schema("result.schema.json#/properties/resource_dispositions", rows)
        confirmed_leases = doc["leases"]
        if not _confirmed_history(confirmed_leases, record["resources"]) or (
            {d["resource_id"] for d in rows} != {lease["resource_id"] for lease in confirmed_leases}
        ):
            raise _UnverifiedSettlement("controller history differs from confirmed leases")
        if state == "SUCCEEDED":
            by_id = {b["resource_id"]: b["role"] for b in inv["bindings"]}
            for row in rows:
                desired = intent[by_id[row["resource_id"]]]["disposition"]
                expected = "MAINTAINED" if desired == "KEEP_MAINTAINED" else desired
                if row["disposition"] != expected:
                    state, reason, completion = "FAILED", "s0/exit_mismatch", None
                    break
        now = self._now()
        result = {
            "protocol_version": PROTOCOL_VERSION,
            "execution_id": eid,
            "body_ref": inv["body_ref"],
            "terminal_state": state,
            "reason_code": reason,
            "completed_at": now,
            "acquired_resources": [r["resource_id"] for r in record["resources"]],
            "effects_reported": list(completion.effects_reported) if completion else [],
            "evidence": {"observations": [], "controller_summary": record},
            "resource_dispositions": rows,
            "quiescence": {
                "controller_epoch": settled.controller_epoch,
                "protection_epoch": settled.protection_epoch,
                "measured_state_ref": record["state_ref"],
            },
        }
        if completion:
            result["outputs"] = dict(completion.outputs)
        if doc["cancel"]["state"] == "ACCEPTED":
            if record["stable"]:
                doc["cancel"].update(state="COMPLETED", completed_at=now)
            else:
                result["terminal_state"] = state = "FAILED"
        doc.update(state=state, leases=[], terminal_at=now, result=result)
        self.validators.validate_schema("result.schema.json", result)
        if not historical_join(doc, self.s0):
            raise _UnverifiedSettlement("controller settlement does not join to execution")
        self._sessions.pop(eid, None)

    def _advance(self, doc, inv, row):
        eid = doc["execution_id"]
        card = json.loads(row["card"])
        if doc["cancel"]["state"] == "ACCEPTED":
            state = "CANCELED" if "started_at" in doc else "FAILED"
            self._finish(doc, inv, card, state, "execution/canceled")
            return
        try:
            if doc["state"] == "ADMITTED":
                if not row["reserved"]:
                    if self._isolated(
                        inv["body_ref"]["body_id"], [b["resource_id"] for b in inv["bindings"]]
                    ):
                        raise S0Refusal("s0/isolated")
                    group = self.s0.reserve(eid, inv, **self._controller_binding(card, inv))
                    doc["leases"] = list(group.leases)
                    return
                activation = self.s0.activate(eid)
                doc.update(state="RUNNING", started_at=to_wire(activation.started_at))
                selection = self._cards[card["capability_id"]].selection
                ctx = PolicyContext(
                    eid,
                    selection.template,
                    card,
                    inv["params"],
                    tuple(deepcopy(doc["leases"])),
                    self.publication.writable_tracks(selection, inv["bindings"]),
                    {r: tuple(v["axes"]) for r, v in self.publication.body.resources.items()},
                )
                policy = self.policies.for_template(selection.template)
                self._sessions[eid] = _call_policy(policy.start, ctx)
                return
            if not within_runtime(doc["started_at"], inv["timeout"]["max_runtime_ms"], self.clock):
                raise S0Refusal("execution/timeout")
            live = self._evidence(inv)
            if live["availability"] != "AVAILABLE":
                raise S0Refusal(live["reason_code"])
            if (
                live["boot_fenced"]
                or any(row["controller_epoch"] != live["controller_epoch"] for row in doc["leases"])
                or live["protection_epoch"] != inv["safety"]["expected_protection_epoch"]
            ):
                raise S0Refusal("s0/protection_epoch")
            item = _call_policy(self._sessions[eid].step, live)
            if isinstance(item, ActionChunk):
                if item.execution_id != eid:
                    raise S0Refusal("s0/wrong_execution")
                self.s0.apply(item)
                return
            if not isinstance(item, Completion):
                raise ValueError("invalid policy output")
            validate_embedded(card["result_schema"], item.outputs)
            for effect in item.effects_reported:
                self.validators.validate_schema(
                    "result.schema.json#/properties/effects_reported/items", effect
                )
        except S0Refusal as exc:
            self._finish(doc, inv, card, "FAILED", str(exc))
        except (ValueError, KeyError, TypeError):
            self._finish(doc, inv, card, "FAILED", "execution/policy_error")
        else:
            self._finish(doc, inv, card, "SUCCEEDED", "execution/completed", item)

    def step(self) -> bool:
        with self.ledger.transaction() as db:
            if self.ledger.reject_pending(db):
                return True
            row = db.execute(
                "SELECT e.*,a.invocation,a.card FROM executions e JOIN admissions a "
                "USING(execution_id) WHERE e.runnable=1 ORDER BY e.rowid LIMIT 1"
            ).fetchone()
            if row is None:
                return False
            doc, inv = json.loads(row["snapshot"]), json.loads(row["invocation"])
            try:
                self._advance(doc, inv, row)
            except (_UnverifiedSettlement, ContractViolation, OSError):
                eid = doc["execution_id"]
                db.execute("UPDATE executions SET runnable=-1 WHERE execution_id=?", (eid,))
                self._sessions.pop(eid, None)
                return True
            doc.update(
                updated_at=self._now(), revision=doc["revision"] + 1, core_evidence=self._evidence(inv)
            )
            self.validators.validate_schema("execution.schema.json", doc)
            db.execute(
                "UPDATE executions SET snapshot=?,reserved=1,runnable=? WHERE execution_id=?",
                (jcs_bytes(doc), int(doc["state"] not in TERMINAL), doc["execution_id"]),
            )
            return True
