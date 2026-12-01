import os
from http.client import HTTPMessage
from io import BytesIO
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import pytest

from therblig_vla.api.wsgi import make_wsgi_app
from therblig_vla.protocol import jcs_bytes, parse_wire_json


@pytest.fixture
def call_http(http_endpoint, validators):
    base, token = http_endpoint

    def call(op, path, *, body=None, headers=None, authenticated=True, status=200):
        request_headers = {"Authorization": f"Bearer {token}"} if authenticated else {}
        if body is not None:
            request_headers["Content-Type"] = "application/json"
        request = Request(base + path, data=body, headers=request_headers | (headers or {}))
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            doc = parse_wire_json(response.read())
            validators.validate_reply(op, response.status, response.headers["Content-Type"], doc)
            assert response.status == status, doc
            if status >= 400:
                assert doc["status"] == status
            if status == 401:
                assert response.headers["WWW-Authenticate"] == "Bearer"
            return doc

    return call


def test_http_lifecycle(call_http, runtime, invocation_factory, publication):
    assert call_http("getHealth", "/v1/health")["profiles"] == ["core-execution"]
    assert call_http("listCapabilities", "/v1/capabilities") == [item.card for item in publication.cards]
    inv = invocation_factory(identity="slash/percent%2F%")
    receipt = call_http("createExecution", "/v1/executions", body=jcs_bytes(inv))
    assert receipt["status"] == "ADMITTED"
    eid = receipt["execution_id"]
    path = "/v1/executions/" + quote(eid, safe="")
    assert runtime.step()
    assert runtime.step()
    assert call_http("getExecution", path)["state"] == "RUNNING"
    cancel = {"protocol_version": "1.0.0", "execution_id": eid, "idempotency_key": "cancel.one"}
    stopped = call_http(
        "cancelExecution", path + "/cancel", body=jcs_bytes(cancel), headers={"Idempotency-Key": "cancel.one"}
    )
    assert (stopped["state"], stopped["cancel"]["state"]) == ("STOPPING", "ACCEPTED")
    assert runtime.step()
    final = call_http("getExecution", path)
    assert (final["state"], final["cancel"]["state"]) == ("CANCELED", "COMPLETED")
    found = call_http("lookupInvocation", "/v1/invocations/" + quote(inv["invocation_id"], safe=""))
    assert (found["invocation_id"], found["execution_id"]) == (inv["invocation_id"], eid)
    absent = call_http("lookupInvocation", "/v1/invocations/missing?resource_ids=W&resource_ids=RH")
    assert absent["status"] == "ABSENT"
    assert [row["resource_id"] for row in absent["core_evidence"]["resources"]] == ["W", "RH"]


def test_http_problems(call_http, invocation_factory):
    call_http("getHealth", "/v1/health", authenticated=False, status=401)
    call_http("getExecution", "/v1/executions/missing", status=404)
    assert call_http("getHealth", "/v1/unknown", status=404)["reason_code"] == "transport/unknown_route"
    assert call_http("getHealth", "//v1/health", status=404)["reason_code"] == "transport/unknown_route"
    inv = invocation_factory()
    wire = jcs_bytes(inv)
    call_http(
        "createExecution",
        "/v1/executions",
        body=wire,
        headers={"Authorization": "Bearer wrong-token"},
        status=401,
    )
    assert call_http("lookupInvocation", "/v1/invocations/" + inv["invocation_id"])["status"] == "ABSENT"
    # A duplicate member in an otherwise valid document must fail before admission.
    for malformed in (b"{", b'{"attempt":1,' + wire[1:]):
        call_http("createExecution", "/v1/executions", body=malformed, status=400)
    eid = call_http("createExecution", "/v1/executions", body=wire)["execution_id"]
    call_http("createExecution", "/v1/executions", body=jcs_bytes({**inv, "attempt": 2}), status=409)
    cancel = {"protocol_version": "1.0.0", "execution_id": eid, "idempotency_key": "missing.header"}
    call_http("cancelExecution", f"/v1/executions/{eid}/cancel", body=jcs_bytes(cancel), status=400)


def test_http_unavailable_ledger(call_http, runtime, monkeypatch):
    import sqlite3

    def unavailable(*args):
        raise sqlite3.OperationalError("simulated unavailable ledger")

    monkeypatch.setattr(runtime.ledger, "get", unavailable)
    reply = call_http("lookupInvocation", "/v1/invocations/missing", status=503)
    assert reply["reason_code"] == "ledger/unavailable"


def test_process_headers_do_not_authorize_requests(call_http, http_endpoint, invocation_factory, monkeypatch):
    from wsgiref.simple_server import ServerHandler

    _, token = http_endpoint
    monkeypatch.setenv("HTTP_AUTHORIZATION", f"Bearer {token}")
    monkeypatch.setenv("HTTP_IDEMPOTENCY_KEY", "ambient.key")
    # wsgiref takes this snapshot at import, before pytest sets the process variables.
    monkeypatch.setattr(ServerHandler, "os_environ", os.environ.copy())
    call_http("getHealth", "/v1/health", authenticated=False, status=401)
    receipt = call_http("createExecution", "/v1/executions", body=jcs_bytes(invocation_factory()))
    eid = receipt["execution_id"]
    cancel = {"execution_id": eid, "protocol_version": "1.0.0", "idempotency_key": "ambient.key"}
    call_http("cancelExecution", f"/v1/executions/{eid}/cancel", body=jcs_bytes(cancel), status=400)
    assert call_http("getExecution", f"/v1/executions/{eid}")["cancel"]["state"] == "NONE"


@pytest.mark.parametrize(
    ("duplicate", "extra_length", "limit_delta", "status"),
    [
        (None, 0, 0, 200),
        (None, 0, -1, 413),
        (None, 1, 1, 400),
        ("Authorization", 0, 0, 401),
        ("Idempotency-Key", 0, 0, 400),
        ("Content-Type", 0, 0, 400),
        ("Content-Length", 0, 0, 400),
    ],
    ids=[
        "at-limit",
        "over-limit",
        "short-read",
        "duplicate-auth",
        "duplicate-key",
        "duplicate-type",
        "duplicate-length",
    ],
)
def test_wsgi_admission_boundary(
    runtime, publication, invocation_factory, duplicate, extra_length, limit_delta, status
):
    from wsgiref.util import setup_testing_defaults

    inv = invocation_factory()
    wire = jcs_bytes(inv)
    app = make_wsgi_app(runtime, publication, credential="test", max_body_bytes=len(wire) + limit_delta)
    headers = HTTPMessage()
    headers["Authorization"] = "Bearer test"
    headers["Idempotency-Key"] = inv["idempotency_key"]
    headers["Content-Type"] = "application/json"
    headers["Content-Length"] = str(len(wire) + extra_length)
    if duplicate:
        headers[duplicate.lower()] = headers[duplicate]
    stream = BytesIO(wire)
    environ = {
        "therblig.headers": headers,
        "therblig.raw_path": "/v1/executions",
        "REQUEST_METHOD": "POST",
        "QUERY_STRING": "",
        "wsgi.input": stream,
    }
    setup_testing_defaults(environ)
    response = {}

    def start_response(line, fields):
        response["status"] = int(line.split()[0])
        response.update(fields)

    doc = parse_wire_json(b"".join(app(environ, start_response)))
    publication.validators.validate_reply(
        "createExecution", response["status"], response["Content-Type"], doc
    )
    assert response["status"] == status
    if status == 401:
        assert response["WWW-Authenticate"] == "Bearer"
    if status == 413:
        assert stream.tell() == 0
    receipt = runtime.lookup(inv["invocation_id"], body_id=inv["body_ref"]["body_id"], resource_ids=[])
    assert parse_wire_json(receipt.body)["status"] == ("ADMITTED" if status == 200 else "ABSENT")


def test_http_unavailable_s0(call_http, runtime, invocation_factory, monkeypatch):
    inv = invocation_factory()
    eid = call_http("createExecution", "/v1/executions", body=jcs_bytes(inv))["execution_id"]

    def offline(*args, **kwargs):
        raise OSError("controller offline")

    monkeypatch.setattr(runtime.s0, "fence", offline)
    cancel = {"protocol_version": "1.0.0", "execution_id": eid, "idempotency_key": "cancel.offline"}
    reply = call_http(
        "cancelExecution",
        f"/v1/executions/{eid}/cancel",
        body=jcs_bytes(cancel),
        headers={"Idempotency-Key": cancel["idempotency_key"]},
        status=503,
    )
    assert reply["reason_code"] == "s0/unavailable"
    monkeypatch.setattr(runtime.s0, "evidence", offline)
    lookup = call_http("lookupInvocation", "/v1/invocations/" + inv["invocation_id"])
    assert (lookup["status"], lookup["execution_id"]) == ("ADMITTED", eid)
    assert lookup["core_evidence"]["availability"] == "UNAVAILABLE"
