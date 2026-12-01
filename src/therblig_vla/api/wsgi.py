"""WSGI binding for a single deployment credential and the raw HTTP request target."""

from hmac import compare_digest
from http import HTTPStatus
from urllib.parse import parse_qsl
from wsgiref.simple_server import WSGIRequestHandler

from .dispatcher import dispatch, problem


class RawTargetRequestHandler(WSGIRequestHandler):
    timeout = 5  # Local loopback binding, in seconds of socket inactivity.

    def get_environ(self):
        environ = super().get_environ()
        environ["therblig.raw_path"] = self.requestline.split()[1].partition("?")[0]
        environ["therblig.headers"] = self.headers
        return environ


def make_wsgi_app(runtime, publication, *, credential: str, max_body_bytes: int = 1024 * 1024):
    """Serve with RawTargetRequestHandler. The default 1 MiB limit is local to this binding."""
    if not credential or not credential.isascii() or any(c.isspace() for c in credential):
        raise ValueError("expected a nonempty ASCII bearer token without whitespace")
    expected = credential.encode("ascii")
    if type(max_body_bytes) is not int or max_body_bytes <= 0:
        raise ValueError("max_body_bytes must be a positive integer")

    def handle(environ):
        request_headers = environ["therblig.headers"]
        auth = request_headers.get_all("Authorization", ())
        scheme, _, token = (auth[0].strip(" \t") if len(auth) == 1 else "").partition(" ")
        if scheme.lower() != "bearer" or not compare_digest(token.encode("latin-1"), expected):
            return problem(401, "transport/unauthorized")
        fields = {}
        for name, value in request_headers.items():
            key = name.lower()
            if key in fields:
                if key in ("host", "content-length", "content-type", "idempotency-key"):
                    return problem(400, "transport/duplicate_header")
                fields[key] += "," + value
            else:
                fields[key] = value
        length_text = fields.get("content-length", "0").strip(" \t")
        if "transfer-encoding" in fields or not length_text.isascii() or not length_text.isdecimal():
            return problem(400, "transport/invalid_request")
        try:
            length = int(length_text)
            if length > max_body_bytes:
                return problem(413, "transport/body_too_large")
            query = parse_qsl(environ["QUERY_STRING"], keep_blank_values=True, errors="strict")
            body = environ["wsgi.input"].read(length) if length else None
        except TimeoutError:
            return problem(408, "transport/request_timeout")
        except (OSError, ValueError, OverflowError):
            return problem(400, "transport/invalid_request")
        if length and (body is None or len(body) != length):
            return problem(400, "transport/invalid_request")
        # Preserve wsgiref's default media type when the request omits Content-Type.
        fields.setdefault("content-type", request_headers.get_content_type())
        return dispatch(
            runtime, publication, environ["REQUEST_METHOD"], environ["therblig.raw_path"], query, fields, body
        )

    def application(environ, start_response):
        reply = handle(environ)
        status = HTTPStatus(reply.status)
        headers = [("Content-Type", reply.media_type), ("Content-Length", str(len(reply.body)))]
        if status == HTTPStatus.UNAUTHORIZED:
            headers.append(("WWW-Authenticate", "Bearer"))
        start_response(f"{status.value} {status.phrase}", headers)
        return [reply.body]

    return application
