from dataclasses import dataclass
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from policy_harness.contracts.operations import Operations, PreparedRequest, UncertainTransport, Valid
from policy_harness.s1.port import RawReply, TransportIOError

from therblig_vla.api import dispatch
from therblig_vla.protocol import jcs_bytes, parse_wire_json


def render(request):
    path = request.path_template.format(**{k: quote(v, safe="") for k, v in request.path.items()})
    pairs = [
        (key, item) for key, v in request.query.items() for item in (v if isinstance(v, tuple) else (v,))
    ]
    return path, pairs


class InProcessTransport:
    def __init__(self, runtime, publication):
        self.runtime, self.publication = runtime, publication

    def exchange(self, request):
        path, pairs = render(request)
        reply = dispatch(
            self.runtime, self.publication, request.method, path, pairs, request.headers, request.body
        )
        return RawReply(reply.status, reply.media_type, reply.body)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class HttpTransport:
    def __init__(self, base, credential):
        self.base, self.credential = base, credential
        self.opener = build_opener(_NoRedirect())

    def exchange(self, request):
        path, pairs = render(request)
        url = self.base + path + ("?" + urlencode(pairs) if pairs else "")
        headers = {**request.headers, "Authorization": f"Bearer {self.credential}"}
        if request.body is not None:
            headers["Content-Type"] = "application/json"
        wire = Request(url, request.body, headers, method=request.method)
        try:
            try:
                response = self.opener.open(wire, timeout=5)
            except HTTPError as error:
                response = error
            with response:
                return RawReply(response.status, response.headers.get("Content-Type", ""), response.read())
        except (OSError, HTTPException) as error:
            raise TransportIOError(str(error)) from error


class FaultInjecting:
    """One replacement, after the real provider has returned. Never advances S1."""

    def __init__(self, fault):
        self.fault = fault
        self.injected = False

    def deliver(self, request, original, document):
        if self.injected:
            return original
        if (
            self.fault == "lost_acquire"
            and request.op == "createExecution"
            and parse_wire_json(request.body)["plan_node_id"] == "acquire"
        ):
            assert document["status"] == "ADMITTED"
            self.injected = True
            return RawReply(503, "application/problem+json", b'{"status":503,"reason_code":"transport/lost"}')
        if self.fault == "tamper" and request.op == "getExecution" and "result" in document:
            document["result"]["evidence"]["controller_summary"]["summary"] += " (altered in transit)"
            self.injected = True
            return RawReply(original.status, original.media_type, jcs_bytes(document))
        return original


@dataclass
class Exchange:
    request: PreparedRequest
    original: RawReply
    delivered: RawReply
    decoded: Valid | UncertainTransport | None = None


class RecordingTransport:
    def __init__(self, transport, validators, fault):
        self.transport, self.validators = transport, validators
        self.fault = FaultInjecting(fault)
        self.exchanges = []

    def exchange(self, request):
        original = self.transport.exchange(request)
        doc = parse_wire_json(original.body)
        self.validators.validate_reply(request.op, original.status, original.media_type, doc)
        delivered = self.fault.deliver(request, original, doc)
        if delivered is not original:
            self.validators.validate_reply(
                request.op, delivered.status, delivered.media_type, parse_wire_json(delivered.body)
            )
        self.exchanges.append(Exchange(request, original, delivered))
        return delivered


class RecordingOperations(Operations):
    """Keep the result of the client's actual decode, including registry.refresh reads."""

    def __init__(self, contracts, transport):
        super().__init__(contracts)
        self.transport = transport

    def decode(self, request, raw, policy):
        exchange = self.transport.exchanges[-1]
        assert exchange.request is request
        assert exchange.delivered is raw
        exchange.decoded = super().decode(request, raw, policy)
        return exchange.decoded
