from dataclasses import replace
from functools import partial

import pytest

from therblig_vla.environments import ActionChunk, S0Refusal


def reserve(s0, eid, inv):
    # These A01 controller vectors exercise a handoff of the first grounded cup.
    cup = inv["targets"][0]
    modes = {b["resource_id"]: "RETENTION" for b in inv["bindings"] if b["access"] in ("TAKEOVER", "DEPEND")}
    return s0.reserve(eid, inv, object_ref=(cup["scene_id"], cup["entity_id"]), handoff_modes=modes)


def acquire(s0, make):
    reserve(s0, "a", make())
    s0.activate("a")
    s0.settle("a", {"hand": {"disposition": "KEEP_MAINTAINED", "mode_class": "RETENTION"}})
    return s0.maintained_tokens()["RH"]


def test_atomic_and_idempotent(s0, invocation_factory):
    inv = invocation_factory()
    inv["bindings"][-1]["resource_id"] = "bad"
    with pytest.raises(S0Refusal, match="resource"):
        reserve(s0, "a", inv)
    assert not any(r["active_claims"] for r in s0.evidence()["resources"])
    inv = invocation_factory()
    first = reserve(s0, "a", inv)
    assert reserve(s0, "a", inv) == first
    first.leases[0]["generation"] = -1
    assert reserve(s0, "a", inv).leases[0]["generation"] > 0
    with pytest.raises(S0Refusal, match="replay_conflict"):
        reserve(s0, "a", dict(inv, attempt=2))


@pytest.mark.parametrize("boundary", ["reserve", "activate"])
@pytest.mark.parametrize("issue", ["epoch", "past", "other_domain", "uncertain"])
def test_checks_at_both_boundaries(s0, clock, invocation_factory, issue, boundary, monkeypatch):
    inv = invocation_factory()
    if boundary == "activate":
        reserve(s0, "a", inv)
    else:
        assert all(not r["active_claims"] for r in s0.evidence()["resources"])
    if issue == "epoch":
        s0.protection_epoch += 1
    elif issue == "past":
        clock.advance(900_000_000)
    else:
        change = {"clock_domain": "other"} if issue == "other_domain" else {"uncertainty_ms": 1000}
        now = replace(clock.now(), **change)
        monkeypatch.setattr(clock, "now", lambda: now)
    reason = "s0/protection_epoch" if issue == "epoch" else "s0/start_deadline"
    operation = partial(reserve, s0, "a", inv) if boundary == "reserve" else partial(s0.activate, "a")
    with pytest.raises(S0Refusal, match=rf"^{reason}$"):
        operation()
    assert not s0.settle("a", {}).record["activated"]


@pytest.mark.parametrize("token", [None, "wrong"])
def test_dependency_without_matching_token(s0, invocation_factory, token):
    acquire(s0, invocation_factory)
    with pytest.raises(S0Refusal, match="handoff"):
        reserve(s0, "c", invocation_factory("carry", token=token))
    assert s0.evidence(resource_ids=["RH"])["resources"][0]["active_claims"] == []


def test_takeover_and_two_dependents(s0, invocation_factory, validators):
    token = acquire(s0, invocation_factory)

    # Only hand claims are needed to exercise concurrent dependencies at the controller port.
    def hand(phase):
        inv = invocation_factory(phase, token=token)
        return dict(inv, bindings=[b for b in inv["bindings"] if b["role"] == "hand"])

    for eid in ("c", "s"):
        reserve(s0, eid, hand("carry"))
        s0.activate(eid)
    with pytest.raises(S0Refusal, match="conflict"):
        reserve(s0, "r", hand("release"))
    for eid in ("s", "c"):
        settlement = s0.settle(eid, {"hand": {"disposition": "KEEP_MAINTAINED", "mode_class": "RETENTION"}})
        assert settlement.dispositions[0]["maintained_token"] == token
        assert s0.settle(eid, {}) == settlement
        record = settlement.record
        validators.validate_schema(
            "result.schema.json#/properties/evidence/properties/controller_summary", record
        )
        record["stable"] = False
        assert s0.controller_record(record["record_id"])["stable"]
    reserve(s0, "r", hand("release"))
    assert s0.maintained_tokens()["RH"] == token
    with pytest.raises(S0Refusal, match="conflict"):
        reserve(s0, "late", hand("carry"))
    s0.activate("r")
    assert "RH" not in s0.maintained_tokens()
    s0.settle("r", {})
    with pytest.raises(S0Refusal, match="handoff"):
        reserve(s0, "repeat", hand("carry"))


def test_chunk_all_or_nothing(s0, invocation_factory, card_body):
    token = acquire(s0, invocation_factory)
    leases = reserve(s0, "c", invocation_factory("carry", token=token)).leases
    s0.activate("c")
    grants = tuple((r["resource_id"], r["generation"]) for r in leases if r["access"] == "DRIVE")
    chunk = ActionChunk("c", s0.controller_epoch, 1, grants, ((card_body.resources["W"]["axes"][0], 0.0),))
    for invalid in [
        replace(chunk, sequence=0),
        replace(chunk, controller_epoch=0),
        replace(chunk, grants=grants[:1]),
        replace(chunk, grants=((grants[0][0], 0), grants[1])),
        replace(chunk, targets=(("unknown_axis", 0.0),)),
        replace(chunk, targets=(*chunk.targets, (card_body.resources["RH"]["axes"][0], 0.0))),
    ]:
        with pytest.raises(S0Refusal):
            s0.apply(invalid)
        assert s0.chunk_log() == ()
    receipt = s0.apply(chunk)
    with pytest.raises(S0Refusal, match="sequence"):
        s0.apply(chunk)
    assert s0.chunk_log() == (receipt,)
    s0.fence("c")
    with pytest.raises(S0Refusal, match="inactive"):
        s0.apply(replace(chunk, sequence=2))


def test_unactivated_takeover_cancel_preserves_hold(s0, invocation_factory):
    token = acquire(s0, invocation_factory)
    reserve(s0, "r", invocation_factory("release", token=token))
    s0.fence("r")
    settled = s0.settle("r", {})
    assert not settled.record["activated"]
    assert next(d for d in settled.dispositions if d["resource_id"] == "RH")["maintained_token"] == token


def test_scene_measurement_survives_cancel(body_wire, clock, invocation_factory, card_body, catalog):
    from therblig_vla.environments import InMemoryS0
    from therblig_vla.semantics import CardSelection, project_state_left

    class Scene:
        held = False

        def on_chunk(self, eid, capability_id, params, chunk):
            self.held = True

        def measured_hold(self, rid):
            return self.held and rid == "RH"

    scene = Scene()
    s0 = InMemoryS0(body_wire, clock, scene=scene)
    inv = invocation_factory()
    leases = reserve(s0, "a", inv).leases
    s0.activate("a")
    chunk = ActionChunk(
        "a",
        3,
        1,
        tuple((r["resource_id"], r["generation"]) for r in leases if r["access"] == "DRIVE"),
        ((card_body.resources["RH"]["axes"][0], 0.0),),
    )
    with pytest.raises(S0Refusal, match="axis"):
        s0.apply(replace(chunk, targets=(("absent", 0.0),)))
    assert not scene.held
    s0.apply(chunk)
    assert scene.held
    s0.fence("a")
    canceled = s0.settle("a", {})
    token = next(d for d in canceled.dispositions if d["resource_id"] == "RH")["maintained_token"]
    reserve(s0, "r", invocation_factory("release", token=token))
    s0.activate("r")
    s0.fence("r")
    # An activated takeover consumes the old token even when subsequently canceled.
    assert s0.settle("r", {}).record["activated"]
    assert s0.maintained_tokens()["RH"] != token
    reserve(s0, "s", invocation_factory("stage", token=s0.maintained_tokens()["RH"]))
    s0.activate("s")
    intent = project_state_left(
        catalog, CardSelection("stage_for_next_use", "ATOMIC", frozenset({"external_alignment"})), card_body
    )
    s0.settle("s", {entry.role: entry for entry in intent})
    assert "RH" in s0.maintained_tokens()


@pytest.mark.parametrize("boundary", ["reserve", "activate"])
def test_takeover_deadline_after_measurement(s0, invocation_factory, clock, boundary):
    from types import SimpleNamespace

    token = acquire(s0, invocation_factory)
    release = invocation_factory("release", token=token)
    if boundary == "activate":
        reserve(s0, "r", release)
    else:
        assert all(not r["active_claims"] for r in s0.evidence()["resources"])

    def slow_measurement(_):
        clock.advance(release["start_deadline"]["t"] - clock.now().t)
        return True

    s0.scene = SimpleNamespace(measured_hold=slow_measurement)
    operation = partial(reserve, s0, "r", release) if boundary == "reserve" else partial(s0.activate, "r")
    with pytest.raises(S0Refusal, match=r"^s0/start_deadline$"):
        operation()
    assert s0.maintained_tokens()["RH"] == token
    assert not s0.settle("r", {}).record["activated"]


def test_observer_preserves_writer_generation(s0, invocation_factory):
    inv = invocation_factory()
    writer = reserve(s0, "writer", inv)
    s0.activate("writer")
    generation = next(r["generation"] for r in writer.leases if r["resource_id"] == "RA")
    reader = dict(inv, bindings=[{"role": "arm", "resource_id": "RA", "access": "OBSERVE"}])
    reserve(s0, "reader", reader)
    s0.activate("reader")
    row = s0.settle("reader", {}).record["resources"][0]
    assert (row["final_owner"], row["final_generation"]) == ("writer", generation)
    assert s0.evidence(resource_ids=["RA"])["resources"][0]["owner"] == "writer"


def test_observer_preserves_maintained_token(s0, invocation_factory):
    from types import SimpleNamespace

    token = acquire(s0, invocation_factory)
    reader = dict(invocation_factory(), bindings=[{"role": "hand", "resource_id": "RH", "access": "OBSERVE"}])
    reserve(s0, "reader", reader)
    s0.activate("reader")
    s0.scene = SimpleNamespace(measured_hold=lambda _: False)
    settled = s0.settle("reader", {})
    assert s0.maintained_tokens()["RH"] == token
    held = next(r for r in s0.controller_record("terminal.a")["resources"] if r["resource_id"] == "RH")
    row = settled.record["resources"][0]
    assert row["disposition"] == "RELEASED"
    assert (row["final_generation"], row["final_owner"]) == (held["final_generation"], held["final_owner"])


def test_takeover_uses_checked_activation_stamp(s0, invocation_factory, clock, monkeypatch):
    from itertools import chain, repeat

    token = acquire(s0, invocation_factory)
    inv = invocation_factory("release", token=token)
    reserve(s0, "r", inv)
    now = clock.now()
    deadline = inv["start_deadline"]["t"]
    samples = chain([now], repeat(replace(now, t=deadline)))
    monkeypatch.setattr(clock, "now", lambda: next(samples))
    try:
        started = s0.activate("r").started_at
    except S0Refusal as exc:
        if str(exc) != "s0/start_deadline":
            raise
        assert s0.maintained_tokens()["RH"] == token
    else:
        assert started.t < deadline
        assert "RH" not in s0.maintained_tokens()


def test_observer_does_not_advance_idle_owner_generation(s0, invocation_factory):
    inv = invocation_factory()
    reserve(s0, "writer", inv)
    s0.activate("writer")
    written = s0.settle("writer", {}).record["resources"]
    expected = next(row for row in written if row["resource_id"] == "RA")
    reader = dict(inv, bindings=[{"role": "arm", "resource_id": "RA", "access": "OBSERVE"}])
    for eid in ("reader1", "reader2"):
        reserve(s0, eid, reader)
        s0.activate(eid)
        row = s0.settle(eid, {}).record["resources"][0]
        assert (row["final_owner"], row["final_generation"]) == (
            expected["final_owner"],
            expected["final_generation"],
        )


def test_pose_hold_dependency_requires_no_grasp_measurement(s0, invocation_factory):
    from types import SimpleNamespace

    def unexpected_measurement(rid):
        pytest.fail(f"grasp measurement requested for pose hold on {rid}")

    s0.scene = SimpleNamespace(measured_hold=unexpected_measurement, on_chunk=lambda *_: None)
    inv = invocation_factory()
    target = (inv["targets"][0]["scene_id"], inv["params"]["target_id"])
    arm = next(b for b in inv["bindings"] if b["role"] == "arm")
    s0.reserve("pose", dict(inv, bindings=[arm]), object_ref=target)
    s0.activate("pose")
    s0.settle("pose", {"arm": {"mode_class": "POSE_HOLD", "disposition": "KEEP_MAINTAINED"}})
    token = s0.maintained_tokens()["RA"]
    inv = dict(
        inv,
        handoff_refs=[token],
        bindings=[{**arm, "access": "DEPEND"}, {"role": "waist", "resource_id": "W", "access": "DRIVE"}],
    )
    leases = s0.reserve("follow", inv, object_ref=target, handoff_modes={"RA": "POSE_HOLD"}).leases
    s0.activate("follow")
    waist = next(row for row in leases if row["resource_id"] == "W")
    chunk = ActionChunk(
        "follow", waist["controller_epoch"], 1, (("W", waist["generation"]),), (("waist_yaw", 0.0),)
    )
    assert s0.apply(chunk).chunk == chunk
    s0.settle("follow", {"arm": {"mode_class": "POSE_HOLD", "disposition": "KEEP_MAINTAINED"}})
    assert s0.maintained_tokens()["RA"] == token
