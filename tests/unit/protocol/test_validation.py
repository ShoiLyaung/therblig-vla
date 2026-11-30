import pytest

from therblig_vla.protocol.validation import ContractViolation, WireJsonError, parse_wire_json


@pytest.mark.parametrize("raw", [b'{"a":1,"a":2}', b"[1e999]", b"NaN", b"Infinity", b"\xff", b'"\\ud800"'])
def test_parse_invalid(raw):
    with pytest.raises(WireJsonError):
        parse_wire_json(raw)


def test_locked_examples(validators):
    paths = sorted((validators.contracts.directory / "examples").glob("*.json"))
    assert len(paths) == 28
    for path in paths:
        validators.validate_schema(
            path.name.split(".")[0] + ".schema.json", validators.contracts.example(path.stem)
        )


def test_operations(validators):
    ex = validators.contracts.example
    running = ex("execution.running")
    invocation = ex("invocation.pick-red-cup")
    health = {
        "protocol_version": "1.0.0",
        "status": "ok",
        "supported_versions": ["1.0.0"],
        "profiles": ["core-execution"],
    }
    record = {"protocol_version": "1.0.0", "invocation_id": "inv", "status": "PENDING"}
    stamp = invocation["issued_at"]
    lookup = dict(record, checked_at=stamp, ledger_covered_from=stamp, core_evidence=running["core_evidence"])
    cancel = {"protocol_version": "1.0.0", "execution_id": running["execution_id"], "idempotency_key": "key"}
    for op, request, reply in [
        ("getHealth", None, health),
        ("listCapabilities", None, [ex("capability.acquire-object")]),
        ("getExecution", None, running),
        ("createExecution", invocation, record),
        ("lookupInvocation", None, lookup),
        ("cancelExecution", cancel, ex("execution.canceled-after-correction")),
    ]:
        validators.validate_request(op, request)
        validators.validate_reply(op, 200, "application/json", reply)
        validators.validate_reply(
            op, 503, "application/problem+json", {"reason_code": "transport/unavailable"}
        )
        with pytest.raises(ContractViolation):
            validators.validate_reply(op, 200, "application/json", {})
        with pytest.raises(ContractViolation):
            validators.validate_reply(op, 503, "application/problem+json", {})
    with pytest.raises(ContractViolation):
        validators.validate_reply("cancelExecution", 200, "application/json", running)


def test_local_fragment_and_contract_error_path(validators):
    from therblig_vla.protocol.validation import check_embedded_schema, validate_embedded

    schema = {
        "$defs": {"name": {"type": "string"}},
        "type": "object",
        "properties": {"name": {"$ref": "#/$defs/name"}},
    }
    check_embedded_schema(schema)
    validate_embedded(schema, {"name": "cup"})
    with pytest.raises(ContractViolation) as err:
        validate_embedded(schema, {"name": 42})
    assert err.value.json_path == "$.name"
    with pytest.raises(ContractViolation, match="unknown contract schema"):
        validators.validate_schema("https://outside.invalid/schema", {})
