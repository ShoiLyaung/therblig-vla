import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from therblig_vla.protocol import card_digest, jcs_bytes
from therblig_vla.runtime import IdSource, Runtime


def test_concurrent_replay(runtime, s0, invocation_factory):
    inv = invocation_factory()

    def create(_):
        return runtime.create(jcs_bytes(inv), header_key=None)

    with ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(pool.map(create, range(8)))
    assert len({r.body for r in replies}) == 1
    assert json.loads(replies[0].body)["status"] == "ADMITTED"
    s0.protection_epoch += 1
    assert runtime.create(json.dumps(inv, indent=2).encode(), header_key=inv["idempotency_key"]) == replies[0]
    assert all(not r["active_claims"] for r in s0.evidence()["resources"])


@pytest.mark.parametrize("changed", ["idempotency_key", "invocation_id", "attempt", "issued_at"])
def test_conflicting_replay(runtime, invocation_factory, changed):
    inv = invocation_factory()
    runtime.create(jcs_bytes(inv), header_key=None)
    if changed == "attempt":
        inv[changed] += 1
    elif changed == "issued_at":
        inv[changed]["t"] += 1
    else:
        inv[changed] += ".other"
    assert runtime.create(jcs_bytes(inv), header_key=None).status == 409


@pytest.mark.parametrize(
    "change",
    [
        "bindings",
        "body",
        "parameters",
        "grounding",
        "forbidden",
        "epoch",
        "deadline",
        "digest",
        "profile",
        "timeout",
        "missing_role",
        "mount",
    ],
)
def test_invalid_admission(runtime, invocation_factory, s0, change):
    inv = invocation_factory()
    if change == "bindings":
        inv["bindings"][1]["access"] = "OBSERVE"
    elif change == "body":
        inv["body_ref"]["profile_revision"] = "other"
    elif change == "parameters":
        inv["params"]["extra"] = 1
    elif change == "grounding":
        inv["targets"] = []
    elif change == "forbidden":
        inv["forbidden_targets"] = inv["targets"]
    elif change == "epoch":
        inv["safety"]["expected_protection_epoch"] += 1
    elif change == "deadline":
        inv["start_deadline"]["t"] += 1
    elif change == "digest":
        inv["capability_ref"]["schema_digest"] = "sha256:" + "0" * 64
    elif change == "profile":
        inv["safety"]["profile_id"] = "absent"
    elif change == "timeout":
        inv["timeout"]["max_runtime_ms"] += 1
    elif change == "mount":
        inv["bindings"][1]["resource_id"] = "LH"
    else:
        inv["bindings"].pop()
    reply = runtime.create(jcs_bytes(inv), header_key=None)
    assert reply.status == 200
    assert json.loads(reply.body)["status"] == "REJECTED"
    assert not runtime.step()
    assert all(not r["active_claims"] for r in s0.evidence()["resources"])


@pytest.mark.parametrize("non_executable", ["EXPANDABLE", "PREDICTION"])
def test_non_executable_before_reservation(
    publication, runtime, s0, policies, clock, invocation_factory, non_executable
):
    assembled = next(c for c in publication.cards if c.selection.template == "acquire_object")
    card = assembled.card
    if non_executable == "EXPANDABLE":
        card["semantics"]["composition"] = non_executable
    else:
        card.update(interaction=non_executable, action_schema={"type": "object"})
    card["schema_digest"] = card_digest(card)
    publication.validators.validate_schema("capability.schema.json", card)
    altered = replace(publication, cards=(replace(assembled, wire=jcs_bytes(card)),))
    engine = Runtime(altered, s0, policies, clock, runtime.ledger, ids=IdSource(2))
    inv = invocation_factory()
    inv["capability_ref"]["schema_digest"] = card["schema_digest"]
    reply = engine.create(jcs_bytes(inv), header_key=None)
    assert json.loads(reply.body)["reason_code"] == "admission/non_executable"
    assert not engine.step()
    assert all(not r["active_claims"] for r in s0.evidence()["resources"])


def test_missing_handoff(runtime, invocation_factory, s0):
    inv = invocation_factory("carry", token="unmatched")
    reply = runtime.create(jcs_bytes(inv), header_key=None)
    assert json.loads(reply.body)["status"] == "REJECTED"
    assert not runtime.step()
    assert all(not r["active_claims"] for r in s0.evidence()["resources"])
    del inv["handoff_refs"]
    assert runtime.create(jcs_bytes(inv), header_key=None).status == 400


def test_header_mismatch(runtime, invocation_factory):
    reply = runtime.create(jcs_bytes(invocation_factory()), header_key="different")
    assert reply.status == 400


def test_expiry_overflow_refused_before_grants(runtime, invocation_factory, clock, s0):
    from therblig_vla.environments import S0Refusal

    inv = invocation_factory()
    max_tick = 2**53 - 1
    clock.advance(max_tick - inv["timeout"]["start_within_ms"] * 1_000_000 - clock.now().t)
    inv = invocation_factory()
    assert inv["start_deadline"]["t"] == max_tick
    reply = runtime.create(jcs_bytes(inv), header_key=None)
    receipt = json.loads(reply.body)
    assert (receipt["status"], receipt["reason_code"]) == ("REJECTED", "s0/time_range")
    assert not runtime.step()
    with pytest.raises(S0Refusal, match="time_range"):
        s0.reserve("direct", inv)
    assert not any(r["active_claims"] for r in s0.evidence()["resources"])


@pytest.mark.parametrize("change", ["scene", "mode", "controller_epoch"])
def test_handoff_checks_grounding_mode_and_epoch(runtime, s0, invocation_factory, change):
    inv = invocation_factory()
    s0.reserve("a", inv, object_ref=(inv["targets"][0]["scene_id"], inv["targets"][0]["entity_id"]))
    s0.activate("a")
    mode = "POSE_HOLD" if change == "mode" else "RETENTION"
    s0.settle("a", {"hand": {"disposition": "KEEP_MAINTAINED", "mode_class": mode}})
    call = invocation_factory("carry", token=s0.maintained_tokens()["RH"])
    if change == "scene":
        call["targets"][0]["scene_id"] = "another.scene"
    if change == "controller_epoch":
        s0.controller_epoch += 1
    reply = runtime.create(jcs_bytes(call), header_key=None)
    receipt = json.loads(reply.body)
    assert receipt["status"] == "REJECTED"
    assert receipt["reason_code"] == ("s0/stale_hold" if change == "controller_epoch" else "s0/handoff")
    assert not runtime.step()


def test_handoff_uses_pinned_grounding_parameter(
    publication, policies, s0, clock, runtime, invocation_factory
):
    # Use a different name for the object in the consumer, and put the destination first on the wire.
    acquire = invocation_factory()
    assert json.loads(runtime.create(jcs_bytes(acquire), header_key=None).body)["status"] == "ADMITTED"
    for _ in range(4):
        assert runtime.step()
    item = next(a for a in publication.cards if a.selection.template == "move_payload")
    card = json.loads(
        item.wire.decode().replace('"target_id"', '"part_id"').replace('"$.target_id"', '"$.part_id"')
    )
    card["schema_digest"] = card_digest(card)
    peer = Runtime(
        replace(publication, cards=(replace(item, wire=jcs_bytes(card)),)),
        s0,
        policies,
        clock,
        runtime.ledger,
        ids=IdSource(3),
    )
    call = invocation_factory("carry", token=s0.maintained_tokens()["RH"])
    call["params"]["part_id"] = call["params"].pop("target_id")
    call["targets"].reverse()
    call["capability_ref"]["schema_digest"] = card["schema_digest"]
    reply = peer.create(jcs_bytes(call), header_key=None)
    assert json.loads(reply.body)["status"] == "ADMITTED"
    for _ in range(4):
        assert peer.step()
    doc = json.loads(peer.get(json.loads(reply.body)["execution_id"]).body)
    assert doc["state"] == "SUCCEEDED"
    assert doc["result"]["outputs"]["entity_id"] == call["params"]["part_id"]
