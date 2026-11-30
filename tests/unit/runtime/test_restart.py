import json

import pytest

from therblig_vla.environments import InMemoryS0
from therblig_vla.protocol import jcs_bytes
from therblig_vla.runtime import IdSource, Runtime, SqliteLedger


@pytest.mark.parametrize("steps", [0, 2, 4])
def test_restart_replay_and_isolation(
    publication, policies, body_wire, clock, tmp_path, invocation_factory, steps
):
    path = tmp_path / "durable.sqlite"
    raw = jcs_bytes(invocation_factory())

    def boot():
        ledger = SqliteLedger.open(path)
        return Runtime(publication, InMemoryS0(body_wire, clock), policies, clock, ledger, ids=IdSource())

    first = boot()
    try:
        receipt = first.create(raw, header_key=None)
        eid = json.loads(receipt.body)["execution_id"]
        for _ in range(steps):
            assert first.step()
        previous = json.loads(first.get(eid).body)
        coverage = json.loads(first.lookup("missing", body_id=None, resource_ids=[]).body)[
            "ledger_covered_from"
        ]
    finally:
        first.ledger.close()
    clock.advance(10_000_000)
    second = boot()
    try:
        assert second.create(raw, header_key=None) == receipt
        assert not second.step()
        lookup = json.loads(second.lookup("inv.acquire", body_id=None, resource_ids=[]).body)
        assert lookup["execution_id"] == eid
        assert lookup["ledger_covered_from"] == coverage
        doc = json.loads(second.get(eid).body)
        assert doc["revision"] == previous["revision"]
        if steps < 4:
            assert doc["core_evidence"]["availability"] == "UNAVAILABLE"
            other = second.create(jcs_bytes(invocation_factory(identity="another")), header_key=None)
            assert json.loads(other.body)["reason_code"] == "admission/isolated"
            assert not second.step()
        else:
            assert doc["result"] == previous["result"]
    finally:
        second.ledger.close()


def test_restart_remembers_last_resource_disposition(
    publication, policies, body_wire, clock, tmp_path, invocation_factory
):
    from contextlib import closing

    path = tmp_path / "holds.sqlite"
    with closing(SqliteLedger.open(path)) as ledger:
        first = Runtime(publication, InMemoryS0(body_wire, clock), policies, clock, ledger, ids=IdSource())
        eid = json.loads(first.create(jcs_bytes(invocation_factory()), header_key=None).body)["execution_id"]
        while first.step():
            pass
        assert json.loads(first.get(eid).body)["state"] == "SUCCEEDED"
    with closing(SqliteLedger.open(path)) as ledger:
        second = Runtime(publication, InMemoryS0(body_wire, clock), policies, clock, ledger, ids=IdSource())
        replay = json.loads(
            second.create(jcs_bytes(invocation_factory(identity="new")), header_key=None).body
        )
        assert replay["status"] == "REJECTED"
        assert replay["reason_code"] == "admission/isolated"
        for reply in (
            second.get(eid),
            second.lookup("inv.acquire", body_id=None, resource_ids=[]),
            second.lookup("unknown", body_id=body_wire["body_id"], resource_ids=["RH"]),
        ):
            assert json.loads(reply.body)["core_evidence"]["reason_code"] == "s0/isolated"
        free = second.lookup("unknown", body_id=body_wire["body_id"], resource_ids=["RA"])
        assert json.loads(free.body)["core_evidence"]["availability"] == "AVAILABLE"


def test_interrupted_registration(
    publication, policies, body_wire, clock, tmp_path, invocation_factory, monkeypatch
):
    from contextlib import closing

    path = tmp_path / "interrupted.sqlite"
    raw = jcs_bytes(invocation_factory())
    s0 = InMemoryS0(body_wire, clock)

    def interrupt(*args):
        raise SystemExit

    with closing(SqliteLedger.open(path)) as ledger:
        first = Runtime(publication, s0, policies, clock, ledger, ids=IdSource())
        monkeypatch.setattr(first, "_reason", interrupt)
        with pytest.raises(SystemExit):
            first.create(raw, header_key=None)
    with closing(SqliteLedger.open(path)) as ledger:
        second = Runtime(publication, s0, policies, clock, ledger, ids=IdSource())
        receipt = second.create(raw, header_key=None)
        doc = json.loads(receipt.body)
        assert doc["status"] == "REJECTED"
        assert doc["reason_code"] == "admission/interrupted"
        assert second.create(raw, header_key=None) == receipt
        assert (
            json.loads(second.lookup(doc["invocation_id"], body_id=None, resource_ids=[]).body)["status"]
            == doc["status"]
        )
        assert not second.step()
        assert all(not r["active_claims"] for r in s0.evidence()["resources"])


def test_cancel_receipt_survives_restart(
    publication, policies, body_wire, clock, tmp_path, invocation_factory
):
    from contextlib import closing

    path = tmp_path / "cancel.sqlite"
    with closing(SqliteLedger.open(path)) as ledger:
        first = Runtime(publication, InMemoryS0(body_wire, clock), policies, clock, ledger, ids=IdSource())
        eid = json.loads(first.create(jcs_bytes(invocation_factory()), header_key=None).body)["execution_id"]
        raw = jcs_bytes({"execution_id": eid, "idempotency_key": "one", "protocol_version": "1.0.0"})
        receipt = first.cancel(eid, raw, header_key="one")
        assert receipt.status == 200
    clock.advance(5)
    with closing(SqliteLedger.open(path)) as ledger:
        second = Runtime(publication, InMemoryS0(body_wire, clock), policies, clock, ledger, ids=IdSource())
        assert second.cancel(eid, raw, header_key="one") == receipt


def test_latest_release_clears_only_its_scope(
    publication, policies, body_wire, clock, tmp_path, invocation_factory
):
    from contextlib import closing

    path = tmp_path / "released.sqlite"
    s0 = InMemoryS0(body_wire, clock)
    with closing(SqliteLedger.open(path)) as ledger:
        engine = Runtime(publication, s0, policies, clock, ledger, ids=IdSource())
        for phase in ("acquire", "carry", "release"):
            inv = invocation_factory(phase, token=s0.maintained_tokens().get("RH"))
            receipt = json.loads(engine.create(jcs_bytes(inv), header_key=None).body)
            assert receipt["status"] == "ADMITTED"
            for _ in range(4):
                assert engine.step()
            assert json.loads(engine.get(receipt["execution_id"]).body)["state"] == "SUCCEEDED"
    with closing(SqliteLedger.open(path)) as ledger:
        engine = Runtime(publication, InMemoryS0(body_wire, clock), policies, clock, ledger, ids=IdSource())
        for rid, availability in (("RH", "AVAILABLE"), ("L", "UNAVAILABLE")):
            view = engine.lookup("unknown", body_id=body_wire["body_id"], resource_ids=[rid])
            assert json.loads(view.body)["core_evidence"]["availability"] == availability
        assert (
            json.loads(engine.create(jcs_bytes(invocation_factory(identity="next")), header_key=None).body)[
                "status"
            ]
            == "ADMITTED"
        )


def test_cancel_legacy_key_without_receipt(runtime, invocation_factory):
    from therblig_vla.protocol import sha256_digest

    eid = json.loads(runtime.create(jcs_bytes(invocation_factory()), header_key=None).body)["execution_id"]
    request = {"protocol_version": "1.0.0", "execution_id": eid, "idempotency_key": "legacy"}
    # This is all that a provider predating persisted cancel replies could have saved for this key.
    with runtime.ledger.transaction() as db:
        db.execute("INSERT INTO cancels VALUES (?,?,?)", ("legacy", eid, sha256_digest(request)))
    reply = runtime.cancel(eid, jcs_bytes(request), header_key="legacy")
    assert reply.status == 503
    assert json.loads(reply.body)["reason_code"] == "ledger/receipt_unavailable"
    changed = dict(request, reason_code="user/stop")
    assert runtime.cancel(eid, jcs_bytes(changed), header_key="legacy").status == 409
