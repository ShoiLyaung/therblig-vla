from socket import socket

import pytest

from therblig_vla.protocol import parse_wire_json

pytestmark = pytest.mark.e2e


def test_http_error_reply_and_connection_failure(http_endpoint, contracts_dir, validators):
    from policy_harness.contracts.operations import Operations
    from policy_harness.contracts.registry import ContractRegistry
    from policy_harness.s1.port import TransportIOError

    from .transport import HttpTransport

    request = Operations(ContractRegistry.load(contracts_dir)).prepare("getExecution", path={"id": "missing"})
    reply = HttpTransport(*http_endpoint).exchange(request)
    doc = parse_wire_json(reply.body)
    validators.validate_reply(request.op, reply.status, reply.media_type, doc)
    assert (reply.status, doc["reason_code"]) == (404, "transport/unknown_execution")

    # Reserve the port without listening. No other server can take it between bind and connect.
    with socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        host, port = reserved.getsockname()
        disconnected = HttpTransport(f"http://{host}:{port}", http_endpoint[1])
        with pytest.raises(TransportIOError):
            disconnected.exchange(request)
