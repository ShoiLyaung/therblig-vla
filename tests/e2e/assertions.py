from collections import Counter

from policy_harness.contracts.operations import Valid
from policy_harness.evidence import historical_join, live_brief_evidence

from therblig_vla.protocol import parse_wire_json
from therblig_vla.semantics import InvocationBinding, bind_invocation


def assert_running(rig, inv, execution):
    assert execution["invocation_id"] == inv["invocation_id"]
    assert execution["state"] == "RUNNING"
    assert execution["leases"]
    evidence = rig.s0.evidence(
        body_id=inv["body_ref"]["body_id"], resource_ids=[b["resource_id"] for b in inv["bindings"]]
    )
    assert execution["core_evidence"] == evidence
    body = rig.authority.body_evidence(inv["body_ref"]["body_id"])
    claims = Counter(
        (row["resource_id"], c["execution_id"], c["access"], c["generation"])
        for row in body["resources"]
        for c in row["active_claims"]
        if c["execution_id"] == execution["execution_id"]
    )
    leases = Counter(
        (r["resource_id"], r["execution_id"], r["access"], r["generation"]) for r in execution["leases"]
    )
    assert leases == claims
    assert all(count == 1 for count in leases.values())
    assert live_brief_evidence(inv, execution, rig.clock, rig.driver.verifier.age_ms)


def assert_successful_path(rig, phases):
    view = rig.task_view()
    assert view["state"] == "SUCCESS"
    assert not view["fences"]
    events = rig.trace()
    sends = [r for r in events if r["kind"] == "create_send"]
    assert [s["data"]["plan_node_id"] for s in sends] == list(phases)
    creates = [x for x in rig.wire.exchanges if x.request.op == "createExecution"]
    assert [parse_wire_json(x.request.body) for x in creates] == [s["data"] for s in sends]
    assert all(isinstance(x.decoded, Valid) for x in rig.wire.exchanges if x.delivered is x.original)
    briefs = [r for r in events if r["kind"] == "brief_delivery"]
    assert [r["data"] for r in briefs] == rig.sink.messages
    terminal = {
        r["data"]["execution_id"]: r["data"]
        for r in events
        if r["kind"] == "execution_read" and "result" in r["data"]
    }
    assert len(terminal) == len(phases)
    assert Counter(eid for eid, _, _ in rig.s0.activations) == dict.fromkeys(terminal, 1)

    body = rig.publication.body
    token = None
    for send, exchange in zip(sends, creates, strict=True):
        inv = send["data"]
        phase, iid = inv["plan_node_id"], inv["invocation_id"]
        admission = parse_wire_json(exchange.original.body)
        assert admission["invocation_id"] == iid
        assert admission["status"] == "ADMITTED"
        eid = admission["execution_id"]
        doc = terminal[eid]
        assert doc["state"] == doc["result"]["terminal_state"] == "SUCCEEDED"
        assert doc["invocation_id"] == iid
        assert historical_join(doc, rig.authority)
        messages = [r for r in briefs if r["data"]["phase"]["invocation_id"] == iid]
        first, last = messages[0], messages[-1]
        assert "operation" not in first["data"]
        assert last["data"]["operation"] == "END"
        first_end = next(r for r in messages if r["data"].get("operation") == "END")
        assert first["seq"] < send["seq"] < first_end["seq"]
        assert any(
            send["seq"] < r["seq"] < first_end["seq"]
            and "operation" not in r["data"]
            and r["data"]["phase"].get("execution_id") == eid
            for r in messages
        )

        sel = rig.selections[phase]
        tracks = bind_invocation(
            rig.publication.catalog,
            InvocationBinding(sel["template"], sel["side"], frozenset(sel["features"])),
        ).tracks
        card = rig.cards[inv["capability_ref"]["capability_id"]]
        roles = {r["role"] for r in card["semantics"]["resources"]}
        bindings = {(b["resource_id"], b["role"], b["access"]) for b in inv["bindings"]}
        assert bindings == {(t.track, t.role, t.access.value) for t in tracks if t.role in roles}
        chunks = [r.chunk for r in rig.s0.chunk_log() if r.chunk.execution_id == eid]
        axes = {axis for chunk in chunks for axis, _ in chunk.targets}
        if phase == "find":
            assert not chunks
        if phase in ("approach", "withdraw"):
            assert bindings == {("RA", "arm", "DRIVE"), ("E", "camera", "OBSERVE")}
            assert "handoff_refs" not in inv
        if phase == "carry":
            assert {("W", "waist", "DRIVE"), ("L", "support", "MAINTAINED")} <= bindings
            assert set(body.resources["W"]["axes"]) <= axes
        dispositions = {d["resource_id"]: d for d in doc["result"]["resource_dispositions"]}
        if phase == "acquire":
            hand = dispositions["RH"]
            assert hand["disposition"] == "MAINTAINED"
            token = hand["maintained_token"]
        if phase in ("carry", "stage"):
            assert ("RH", "hand", "DEPEND") in bindings
            assert token in inv["handoff_refs"]
            hand = dispositions["RH"]
            assert (hand["disposition"], hand["maintained_token"]) == ("MAINTAINED", token)
            assert axes.isdisjoint(body.resources["RH"]["axes"])
            assert axes.isdisjoint(body.resources["L"]["axes"])
        if phase == "release":
            assert {("RA", "arm", "DRIVE"), ("RH", "hand", "TAKEOVER")} <= bindings
            assert token in inv["handoff_refs"]
            assert dispositions["RH"]["disposition"] == "RELEASED"
            assert "maintained_token" not in dispositions["RH"]
            assert [
                e
                for e, before, after in rig.s0.activations
                if before.get("RH") == token and "RH" not in after
            ] == [eid]

    assert "RH" not in rig.s0.maintained_tokens()
    assert rig.s0.scene.locations["cup.red"] == "shelf"
    assert rig.s0.scene.held is None
    assert [v["verdict"] for v in view["effects"]] == ["SUCCESS"] * (len(phases) + 1)
    assert [v["subject_ref"] for v in view["effects"]] == [
        *({"kind": "EXECUTION", "id": parse_wire_json(x.original.body)["execution_id"]} for x in creates),
        {"kind": "TASK_REVISION", "id": rig.task},
    ]
    goal = view["effects"][-1]["predicates"][0]
    assert goal["predicate"]["id"] == "sim/supported@1"
    assert goal["evidence_refs"]
    assert set(goal["evidence_refs"]).isdisjoint(view["effects"][-2]["predicates"][0]["evidence_refs"])
