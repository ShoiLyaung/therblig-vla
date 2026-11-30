"""The six v1 operations for a trusted in-process caller. HTTP authentication belongs to the adapter."""

import re
import sqlite3
from collections.abc import Mapping, Sequence
from urllib.parse import unquote

from ..protocol import ContractViolation, Publication
from ..protocol.cards import PROTOCOL_VERSION
from ..runtime.runtime import Reply, Runtime, problem, success

_ROUTES = (
    ("GET", r"/v1/health", "getHealth"),
    ("GET", r"/v1/capabilities", "listCapabilities"),
    ("POST", r"/v1/executions", "createExecution"),
    ("GET", r"/v1/executions/(?P<identity>[^/]+)", "getExecution"),
    ("POST", r"/v1/executions/(?P<identity>[^/]+)/cancel", "cancelExecution"),
    ("GET", r"/v1/invocations/(?P<identity>[^/]+)", "lookupInvocation"),
)


def dispatch(
    runtime: Runtime,
    publication: Publication,
    method: str,
    path: str,
    query: Sequence[tuple[str, str]],
    headers: Mapping[str, str],
    body: bytes | None,
) -> Reply:
    method = method.upper()
    for verb, pattern, name in _ROUTES:
        if method == verb and (match := re.fullmatch(pattern, path)):
            operation = name
            break
    else:
        return problem(404, "transport/unknown_route")
    normalized = {k.lower(): v for k, v in headers.items()}
    if len(normalized) != len(headers):
        return problem(400, "transport/duplicate_header")
    key = normalized.get("idempotency-key")
    if query and operation != "lookupInvocation":
        return problem(400, "transport/invalid_query")
    if verb == "POST":
        if body is None:
            return problem(400, "transport/missing_body")
        if (
            normalized.get("content-type", "application/json").partition(";")[0].strip().lower()
            != "application/json"
        ):
            return problem(415, "transport/media_type")
    elif body not in (None, b""):
        return problem(400, "transport/unexpected_body")
    try:
        if operation == "getHealth":
            return success(
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "status": "ok",
                    "supported_versions": [PROTOCOL_VERSION],
                    "profiles": ["core-execution"],
                }
            )
        if operation == "listCapabilities":
            return success([c.card for c in publication.cards])
        if key is not None:
            publication.validators.validate_schema("common.schema.json#/$defs/Id", key)
        if operation == "createExecution":
            return runtime.create(body, header_key=key)
        segment = match.group("identity")
        if re.search(r"%(?![0-9A-Fa-f]{2})", segment):
            return problem(400, "transport/invalid_path")
        identity = unquote(segment, errors="strict")
        publication.validators.validate_schema("common.schema.json#/$defs/Id", identity)
        if operation == "getExecution":
            return runtime.get(identity)
        if operation == "cancelExecution":
            return runtime.cancel(identity, body, header_key=key)
        body_id, resources = None, []
        for name, value in query:
            publication.validators.validate_schema("common.schema.json#/$defs/Id", value)
            if name == "resource_ids":
                resources.append(value)
            elif name == "body_id" and body_id is None:
                body_id = value
            else:
                return problem(400, "transport/invalid_query")
        return runtime.lookup(identity, body_id=body_id, resource_ids=resources)
    except (ContractViolation, UnicodeError):
        return problem(400, "transport/invalid_request")
    except sqlite3.Error:
        return problem(503, "ledger/unavailable")
    except OSError:
        return problem(503, "s0/unavailable")
