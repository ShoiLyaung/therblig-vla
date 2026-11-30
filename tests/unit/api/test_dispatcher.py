import pytest


def test_read_operations(validated_dispatch):
    _, health = validated_dispatch("GET", "/v1/health")
    assert health["profiles"] == ["core-execution"]
    _, cards = validated_dispatch("GET", "/v1/capabilities")
    assert len(cards) == 5
    assert {c["capability_id"] for c in cards} == {
        "tvla." + t
        for t in (
            "locate_candidates",
            "acquire_object",
            "move_payload",
            "stage_for_next_use",
            "release_to_support",
        )
    }
    _, lookup = validated_dispatch(
        "GET",
        "/v1/invocations/missing",
        query=[("body_id", "g1-inspire"), ("resource_ids", "W"), ("resource_ids", "RH")],
    )
    assert lookup["status"] == "ABSENT"
    assert [r["resource_id"] for r in lookup["core_evidence"]["resources"]] == ["W", "RH"]


def test_mutations(validated_dispatch, invocation_factory):
    inv = invocation_factory()
    reply, admission = validated_dispatch("POST", "/v1/executions", body=inv)
    assert reply.status == 200
    eid = admission["execution_id"]
    _, lookup = validated_dispatch("GET", "/v1/invocations/" + inv["invocation_id"])
    assert lookup["status"] == "ADMITTED"
    assert lookup["execution_id"] == eid
    path = "/v1/executions/" + eid
    assert validated_dispatch("GET", path)[1]["state"] == "ADMITTED"
    req = {"execution_id": eid, "protocol_version": "1.0.0", "idempotency_key": "key"}
    assert validated_dispatch("POST", path + "/cancel", body=req)[0].status == 400
    assert (
        validated_dispatch(
            "POST",
            path + "/cancel",
            body={**req, "execution_id": "other"},
            headers={"Idempotency-Key": "key"},
        )[0].status
        == 400
    )
    assert (
        validated_dispatch("POST", path + "/cancel", body=req, headers={"idempotency-key": "key"})[1][
            "cancel"
        ]["state"]
        == "ACCEPTED"
    )
    assert validated_dispatch("POST", "/v1/executions", body={**inv, "attempt": 2})[0].status == 409


@pytest.mark.parametrize(
    ("method", "path", "kwargs", "status"),
    [
        ("GET", "/v1/executions/missing", {}, 404),
        ("POST", "/v1/executions", {"body": b"{"}, 400),
        ("POST", "/v1/executions", {"body": b'{"task_id":"x","task_id":"y"}'}, 400),
        ("POST", "/v1/executions", {"body": b"{}", "headers": {"Content-Type": "text/plain"}}, 415),
        ("GET", "/v1/invocations/a", {"query": [("body_id", "x"), ("body_id", "y")]}, 400),
        ("GET", "/v1/invocations/a%20b", {}, 400),
        ("GET", "/v1/no-such-route", {}, 404),
    ],
)
def test_problem_responses(validated_dispatch, method, path, kwargs, status):
    reply, doc = validated_dispatch(method, path, **kwargs)
    assert reply.status == doc["status"] == status


def test_unavailable_ledger(runtime, validated_dispatch):
    runtime.ledger.close()
    reply, _ = validated_dispatch("GET", "/v1/invocations/missing")
    assert reply.status == 503


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("POST", "/v1/no-such-route", {}),
        ("POST", "/v1/no-such-route", {"body": b"{", "headers": {"Content-Type": "bad"}}),
        ("GET", "/v1/invocations/bad%20id/extra", {}),
        ("GET", "/unknown", {"query": [("body_id", "")]}),
        ("GET", "/unknown", {"headers": {"Foo": "a", "foo": "b"}}),
        ("POST", "/v1/executions/bad%/other", {}),
    ],
)
def test_unknown_route_precedes_validation(validated_dispatch, method, path, kwargs):
    reply, doc = validated_dispatch(method, path, **kwargs)
    assert reply.status == 404
    assert doc["reason_code"] == "transport/unknown_route"
