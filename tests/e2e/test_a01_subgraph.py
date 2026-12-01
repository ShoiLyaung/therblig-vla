from copy import deepcopy

import pytest

from therblig_vla.protocol import parse_wire_json

pytestmark = pytest.mark.e2e
PHASES = ("find", "acquire", "carry", "stage", "release")


def test_normal(make_rig):
    from policy_harness.contracts.operations import Valid
    from policy_harness.evidence import live_brief_evidence

    from .assertions import assert_running, assert_successful_path

    rig = make_rig()
    expected = {f"tvla.{rig.selections[p]['template']}" for p in PHASES}
    if not rig.publication.blocked:
        expected.add("tvla.move_unloaded")
    assert rig.cards.keys() == expected
    # After reserve the live writer claim exists but S0 still owns the resource.
    pending = "SELECT inv FROM resume_checks JOIN attempts USING(inv) WHERE node='acquire'"
    rig.until("acquire reserved, waiting for live evidence", lambda: rig.store.one(pending) is not None)
    iid = rig.store.one(pending)["inv"]
    inv = next(
        r["data"] for r in rig.trace() if r["kind"] == "create_send" and r["data"]["invocation_id"] == iid
    )
    sample = rig.wire.exchanges[-1].decoded.value
    assert sample["invocation_id"] == iid
    assert sample["state"] == "ADMITTED"
    assert sample["leases"]
    assert any(
        r["owner"] == "s0.local" and any(c["access"] == "DRIVE" for c in r["active_claims"])
        for r in sample["core_evidence"]["resources"]
    )
    assert not live_brief_evidence(inv, sample, rig.clock, rig.driver.verifier.age_ms)
    rig.until("acquire live evidence restored", lambda: rig.store.one(pending) is None)
    assert_running(rig, inv, rig.wire.exchanges[-1].decoded.value)
    rig.until("five-phase task success", lambda: rig.task_view()["state"] == "SUCCESS")
    assert_successful_path(rig, PHASES)

    # ABSENT and a durable refusal are valid ledger reads. Replay a consumed handoff with a new IID/key.
    absent = rig.client.lookup(
        "inv.never-seen", body_id=inv["body_ref"]["body_id"], resource_ids=["RH", "RA"]
    )
    assert isinstance(absent, Valid)
    assert absent.value["status"] == "ABSENT"
    carry = next(
        r["data"] for r in rig.trace() if r["kind"] == "create_send" and r["data"]["plan_node_id"] == "carry"
    )
    stale = {**carry, "invocation_id": "inv.stale-handoff", "idempotency_key": "create.stale-handoff"}
    rejected = rig.client.create(stale, key=stale["idempotency_key"])
    assert isinstance(rejected, Valid)
    assert (rejected.value["status"], rejected.value["reason_code"]) == ("REJECTED", "s0/handoff")
    assert not rig.runtime.step()


def test_tamper(make_rig):
    from policy_harness.contracts.operations import Valid
    from policy_harness.evidence import historical_join

    rig = make_rig(fault="tamper")
    rig.until("verification of altered terminal result", lambda: bool(rig.task_view()["effects"]))
    (changed,) = [x for x in rig.wire.exchanges if x.original is not x.delivered]
    first_terminal = next(
        x
        for x in rig.wire.exchanges
        if x.request.op == "getExecution" and "result" in parse_wire_json(x.original.body)
    )
    assert changed is first_terminal
    assert isinstance(changed.decoded, Valid)
    original, altered = parse_wire_json(changed.original.body), changed.decoded.value
    assert historical_join(original, rig.authority)
    assert not historical_join(altered, rig.authority)
    restored = deepcopy(altered)
    restored["result"]["evidence"]["controller_summary"]["summary"] = original["result"]["evidence"][
        "controller_summary"
    ]["summary"]
    assert restored == original
    for _ in range(4):
        rig.tick("reread quarantined execution", lambda: False)
    state = rig.task_view()
    (attempt,) = state["attempts"]
    assert state["state"] == "ACTIVE"
    assert (attempt["node"], attempt["state"], attempt["view"]) == ("find", "VERIFY", "QUARANTINED")
    assert {f["rid"] for f in state["fences"] if f["cause"] == original["execution_id"]} == set(
        original["result"]["acquired_resources"]
    )
    assert all(v["checks"]["terminated"] == v["verdict"] == "UNKNOWN" for v in state["effects"])
    events = rig.trace()
    assert [r["data"]["plan_node_id"] for r in events if r["kind"] == "create_send"] == ["find"]
    assert any(
        r["kind"] == "ledger_conflict" and r["data"]["execution_id"] == original["execution_id"]
        for r in events
    )
    later = rig.wire.exchanges[rig.wire.exchanges.index(changed) + 1 :]
    assert any(
        x.request.op == "getExecution"
        and x.decoded.value["result"] == original["result"]
        and x.decoded.value["revision"] == original["revision"]
        for x in later
    )
    assert all(x.original is x.delivered for x in later)


def test_f01(make_rig):
    from policy_harness.contracts.operations import UncertainTransport, Valid
    from policy_harness.evidence import historical_join

    from .assertions import assert_running, assert_successful_path

    rig = make_rig(fault="lost_acquire")
    rig.until(
        "reconcile unknown acquire receipt",
        lambda: (
            rig.store.one(
                "SELECT 1 FROM attempts WHERE node='acquire' AND state='RECONCILING' AND view='UNKNOWN'"
            )
            is not None
        ),
    )
    lost = rig.wire.exchanges[-1]
    inv, admitted = parse_wire_json(lost.request.body), parse_wire_json(lost.original.body)
    iid, eid = inv["invocation_id"], admitted["execution_id"]
    assert inv["plan_node_id"] == "acquire"
    assert admitted["invocation_id"] == iid
    assert isinstance(lost.decoded, UncertainTransport)
    assert (lost.decoded.status, lost.decoded.reason) == (503, "non_2xx")
    assert lost.decoded.problem == {"status": 503, "reason_code": "transport/lost"}
    assert rig.trace()[-1]["kind"] == "transport_unknown"
    assert rig.runtime.step()
    assert rig.runtime.step()
    rig.until(
        "first execution read after lookup", lambda: rig.wire.exchanges[-1].request.op == "getExecution"
    )
    lookup, read = rig.wire.exchanges[-2:]
    assert lookup.request.op == "lookupInvocation"
    assert lookup.request.path == {"invocation_id": iid}
    assert lookup.request.query == {
        "body_id": inv["body_ref"]["body_id"],
        "resource_ids": tuple(b["resource_id"] for b in inv["bindings"]),
    }
    assert isinstance(lookup.decoded, Valid)
    assert lookup.decoded.value["status"] == "ADMITTED"
    assert lookup.decoded.value["execution_id"] == read.request.path["id"] == eid
    assert_running(rig, inv, read.decoded.value)
    rig.until("task success after F01", lambda: rig.task_view()["state"] == "SUCCESS")
    assert_successful_path(rig, PHASES)
    events = rig.trace()
    acquire = [r for r in events if r["data"].get("invocation_id") == iid]
    first = {
        kind: next(r for r in acquire if r["kind"] == kind)
        for kind in ("attempt_frozen", "create_send", "transport_unknown", "lookup_read", "execution_read")
    }
    order = [r["seq"] for r in first.values()]
    assert order == sorted(order)
    assert first["lookup_read"]["data"] == lookup.decoded.value
    assert first["execution_read"]["data"] == read.decoded.value
    terminal = next(r for r in acquire if r["kind"] == "execution_read" and "result" in r["data"])
    assert historical_join(terminal["data"], rig.authority)
    verified = next(
        r for r in events if r["kind"] == "verification" and r["data"]["subject_ref"]["id"] == eid
    )
    carry = next(r for r in events if r["kind"] == "create_send" and r["data"]["plan_node_id"] == "carry")
    assert first["execution_read"]["seq"] < terminal["seq"] < verified["seq"] < carry["seq"]
    assert [x for x in rig.wire.exchanges if x.original is not x.delivered] == [lost]
