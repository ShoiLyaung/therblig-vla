from copy import deepcopy

import pytest

from therblig_vla.runtime import historical_join


def start(call, make):
    reply, receipt = call("POST", "/v1/executions", body=make())
    assert reply.status == 200
    assert receipt["status"] == "ADMITTED"
    return "/v1/executions/" + receipt["execution_id"]


def cancel(call, path, key):
    return call(
        "POST",
        path + "/cancel",
        headers={"Idempotency-Key": key},
        body={"protocol_version": "1.0.0", "execution_id": path.split("/")[-1], "idempotency_key": key},
    )


def test_lifecycle_read_purity(runtime, validated_dispatch, invocation_factory, s0, monkeypatch, policies):
    calls = []
    policy = policies.for_template("acquire_object")
    original = policy.start

    def start_session(ctx):
        session = original(ctx)
        step = session.step

        def counting_step(observation):
            calls.append(ctx.execution_id)
            return step(observation)

        monkeypatch.setattr(session, "step", counting_step)
        return session

    monkeypatch.setattr(policy, "start", start_session)
    path = start(validated_dispatch, invocation_factory)
    for revision, state, leases in [
        (1, "ADMITTED", False),
        (2, "ADMITTED", True),
        (3, "RUNNING", True),
        (4, "RUNNING", True),
        (5, "SUCCEEDED", False),
    ]:
        first, doc = validated_dispatch("GET", path)
        assert (doc["revision"], doc["state"], bool(doc["leases"])) == (revision, state, leases)
        counts = len(calls), len(s0.chunk_log())
        assert validated_dispatch("GET", path)[0] == first
        assert (len(calls), len(s0.chunk_log())) == counts
        if state != "SUCCEEDED":
            assert runtime.step()
    assert not runtime.step()
    assert historical_join(doc, s0)
    runtime.validators.validate_schema("result.schema.json", doc["result"])
    changed = deepcopy(doc)
    changed["result"]["evidence"]["controller_summary"]["summary"] = "tampered"
    assert not historical_join(changed, s0)
    changed = deepcopy(doc)
    changed["result"]["resource_dispositions"].pop()
    assert not historical_join(changed, s0)
    _, late = cancel(validated_dispatch, path, "late")
    assert late["cancel"]["state"] == "TOO_LATE"


@pytest.mark.parametrize("steps", [0, 1, 2, 3])
def test_cancel_merge(runtime, validated_dispatch, invocation_factory, clock, s0, steps):
    path = start(validated_dispatch, invocation_factory)
    for _ in range(steps):
        assert runtime.step()
    first, doc = cancel(validated_dispatch, path, "first")
    assert doc["cancel"]["state"] == "ACCEPTED"
    assert doc["state"] == ("STOPPING" if steps >= 2 else "ADMITTED")
    clock.advance(1)
    assert cancel(validated_dispatch, path, "first")[0] == first
    second, merged = cancel(validated_dispatch, path, "second")
    assert doc["cancel"] == merged["cancel"]
    assert runtime.step()
    _, terminal = validated_dispatch("GET", path)
    assert terminal["state"] == ("CANCELED" if steps >= 2 else "FAILED")
    assert ("started_at" in terminal) == (steps >= 2)
    assert historical_join(terminal, s0)
    for key, original in (("first", first), ("second", second)):
        assert cancel(validated_dispatch, path, key)[0] == original
    _, latest = cancel(validated_dispatch, path, "third")
    assert latest["cancel"] == terminal["cancel"]
    assert latest["cancel"]["state"] == "COMPLETED"
    assert latest["cancel"]["accepted_at"] == doc["cancel"]["accepted_at"]


def test_cancel_key_cannot_be_retargeted(validated_dispatch, invocation_factory):
    path = start(validated_dispatch, invocation_factory)
    other = start(validated_dispatch, lambda: invocation_factory(identity="other"))
    assert cancel(validated_dispatch, path, "one")[0].status == 200
    assert cancel(validated_dispatch, other, "one")[0].status == 409


def test_timeout_after_activation(runtime, validated_dispatch, invocation_factory, clock, s0):
    path = start(validated_dispatch, invocation_factory)
    assert runtime.step()
    assert runtime.step()
    clock.advance(invocation_factory()["timeout"]["max_runtime_ms"] * 1_000_000)
    assert runtime.step()
    _, doc = validated_dispatch("GET", path)
    assert doc["state"] == "FAILED"
    assert doc["result"]["reason_code"] == "execution/timeout"
    assert doc["result"]["evidence"]["controller_summary"]["activated"]
    assert historical_join(doc, s0)
    assert s0.chunk_log() == ()


def test_invalid_policy_output_cannot_succeed(
    runtime, validated_dispatch, invocation_factory, policies, monkeypatch, s0
):
    from therblig_vla.policies import Completion

    class InvalidOutput:
        def step(self, observation):
            return Completion({"undeclared": 1}, ())

    monkeypatch.setattr(policies.for_template("acquire_object"), "start", lambda ctx: InvalidOutput())
    path = start(validated_dispatch, invocation_factory)
    for _ in range(3):
        assert runtime.step()
    _, doc = validated_dispatch("GET", path)
    assert doc["state"] == "FAILED"
    assert doc["result"]["reason_code"] == "execution/policy_error"
    assert historical_join(doc, s0)
    assert not s0.maintained_tokens()


@pytest.mark.parametrize(
    "corruption", ["missing", "extra", "access", "controller_epoch", "generation", "extra_grant"]
)
def test_terminal_join_requires_confirmed_grants(
    runtime, validated_dispatch, invocation_factory, s0, monkeypatch, corruption
):
    from dataclasses import replace

    path = start(validated_dispatch, invocation_factory)
    for _ in range(3):
        assert runtime.step()
    _, before = validated_dispatch("GET", path)
    assert {r["resource_id"] for r in before["leases"]} == {"RA", "RH", "E"}
    settle = s0.settle
    authority = {}

    def inconsistent(eid, intent):
        result = settle(eid, intent)
        rows = result.record["resources"]
        dispositions = list(result.dispositions)
        if corruption == "missing":
            rows.pop()
            dispositions.pop()
        elif corruption == "extra":
            rows.append({**rows[-1], "resource_id": "LA"})
            dispositions.append({**dispositions[-1], "resource_id": "LA"})
        else:
            grant = rows[0]["grants"][0]
            if corruption == "extra_grant":
                rows[0]["grants"].append({**grant, "generation": grant["generation"] + 1})
            else:
                grant[corruption] = "OBSERVE" if corruption == "access" else grant[corruption] + 1
        authority[result.record["record_id"]] = deepcopy(result.record)
        return replace(result, dispositions=tuple(dispositions))

    monkeypatch.setattr(s0, "settle", inconsistent)
    monkeypatch.setattr(s0, "controller_record", authority.get)
    assert runtime.step()
    _, doc = validated_dispatch("GET", path)
    assert "result" not in doc
    assert doc["leases"] == before["leases"]
    assert doc["core_evidence"]["reason_code"] == "s0/isolated"
    assert not runtime.step()


@pytest.mark.parametrize("boundary", ["start", "step"])
def test_policy_exception_settles_activation(
    runtime, validated_dispatch, invocation_factory, policies, monkeypatch, s0, clock, boundary
):
    from types import SimpleNamespace

    def fail(*_):
        raise RuntimeError("backend failure")

    policy = policies.for_template("acquire_object")
    monkeypatch.setattr(
        policy, "start", fail if boundary == "start" else lambda _: SimpleNamespace(step=fail)
    )
    path = start(validated_dispatch, invocation_factory)
    assert runtime.step()
    clock.advance(10)
    expected_start = clock.now().t
    assert runtime.step()
    if boundary == "step":
        clock.advance(20)
        assert runtime.step()
    _, doc = validated_dispatch("GET", path)
    assert doc["state"] == "FAILED"
    assert doc["started_at"]["t"] == expected_start
    assert doc["result"]["reason_code"] == "execution/policy_error"
    assert historical_join(doc, s0)
    assert all(not r["active_claims"] for r in s0.evidence()["resources"])
    assert not runtime.step()


def test_cancel_does_not_read_through_get(runtime, validated_dispatch, invocation_factory, monkeypatch):
    path = start(validated_dispatch, invocation_factory)

    def forbidden_get(*_):
        pytest.fail("cancel read through get() inside its write transaction")

    monkeypatch.setattr(runtime, "get", forbidden_get)
    assert cancel(validated_dispatch, path, "key")[0].status == 200


@pytest.mark.parametrize("failure", [OSError, RuntimeError])
def test_evidence_failure_preserves_ledger_answer(
    validated_dispatch, invocation_factory, s0, monkeypatch, failure
):
    path = start(validated_dispatch, invocation_factory)

    def unavailable(**kwargs):
        raise failure("controller disconnected")

    monkeypatch.setattr(s0, "evidence", unavailable)
    for location, field, expected in [
        (path, "state", "ADMITTED"),
        ("/v1/invocations/inv.acquire", "status", "ADMITTED"),
        ("/v1/invocations/unknown", "status", "ABSENT"),
    ]:
        reply, doc = validated_dispatch("GET", location)
        assert reply.status == 200
        assert doc[field] == expected
        assert doc["core_evidence"]["availability"] == "UNAVAILABLE"
        assert doc["core_evidence"]["reason_code"] == "s0/unavailable"
