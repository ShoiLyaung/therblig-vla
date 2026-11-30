from therblig_vla.runtime import historical_join


def test_a01_hold_chain(runtime, validated_dispatch, invocation_factory, s0, card_body):
    token = None
    for phase in ("acquire", "carry", "stage", "release"):
        inv = invocation_factory(phase, token=token)
        reply, receipt = validated_dispatch("POST", "/v1/executions", body=inv)
        assert reply.status == 200
        assert receipt["status"] == "ADMITTED", receipt
        eid = receipt["execution_id"]
        assert runtime.step()
        assert runtime.step()
        if phase == "release":
            assert "RH" not in s0.maintained_tokens()
        for _ in range(4):
            if not runtime.step():
                break
        else:
            raise AssertionError(f"{phase} did not settle within its scripted step budget")
        _, doc = validated_dispatch("GET", "/v1/executions/" + eid)
        assert doc["state"] == "SUCCEEDED"
        assert historical_join(doc, s0)
        result = doc["result"]
        runtime.validators.validate_schema("result.schema.json", result)
        hand = next(r for r in result["resource_dispositions"] if r["resource_id"] == "RH")
        binding = next(b for b in inv["bindings"] if b["resource_id"] == "RH")
        if phase == "acquire":
            token = hand["maintained_token"]
            assert binding["access"] == "DRIVE"
            assert hand["disposition"] == "MAINTAINED"
        elif phase in ("carry", "stage"):
            assert binding["access"] == "DEPEND"
            assert inv["handoff_refs"] == [token]
            assert hand["disposition"] == "MAINTAINED"
            assert hand["maintained_token"] == token
        else:
            assert binding["access"] == "TAKEOVER"
            assert inv["handoff_refs"] == [token]
            assert hand["disposition"] == "RELEASED"
            assert "maintained_token" not in hand
        axes = {axis for r in s0.chunk_log() if r.chunk.execution_id == eid for axis, _ in r.chunk.targets}
        expected_axes = {
            axis
            for b in inv["bindings"]
            if b["access"] in ("DRIVE", "TAKEOVER")
            for axis in card_body.resources[b["resource_id"]]["axes"]
        }
        assert axes == expected_axes
        if phase in ("carry", "stage"):
            assert not axes.intersection(card_body.resources["RH"]["axes"])
        if phase == "carry":
            assert set(card_body.resources["W"]["axes"]) <= axes
        if phase != "release":
            assert s0.maintained_tokens()["RH"] == token
    assert "RH" not in s0.maintained_tokens()
    _, rejected = validated_dispatch(
        "POST", "/v1/executions", body=invocation_factory("carry", identity="stale", token=token)
    )
    assert rejected["status"] == "REJECTED"
    assert not runtime.step()


def test_carry_preserves_intrinsic_balance(runtime, s0, validated_dispatch, invocation_factory):
    from types import SimpleNamespace

    measured = []

    def hand_only(rid):
        measured.append(rid)
        return rid == "RH"

    s0.scene = SimpleNamespace(on_chunk=lambda *_: None, measured_hold=hand_only)
    token = None
    for phase in ("acquire", "carry"):
        _, receipt = validated_dispatch("POST", "/v1/executions", body=invocation_factory(phase, token=token))
        assert receipt["status"] == "ADMITTED"
        for _ in range(4):
            assert runtime.step()
        _, doc = validated_dispatch("GET", "/v1/executions/" + receipt["execution_id"])
        assert doc["state"] == "SUCCEEDED"
        token = s0.maintained_tokens()["RH"]
    support = next(r for r in doc["result"]["resource_dispositions"] if r["resource_id"] == "L")
    assert support["disposition"] == "MAINTAINED"
    assert s0.evidence(resource_ids=["L"])["resources"][0]["mode_class"] == "BALANCE"
    assert set(measured) == {"RH"}
