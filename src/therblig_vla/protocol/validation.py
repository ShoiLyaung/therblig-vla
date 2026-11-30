"""Closed Draft 2020-12 validators for the pinned v1 schemas and OpenAPI operations."""

import json
from functools import lru_cache
from typing import Any
from urllib.parse import urljoin

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError, ValidationError
from jsonschema_specifications import REGISTRY
from referencing import Registry, Resource
from referencing.exceptions import Unresolvable
from referencing.jsonschema import DRAFT202012

from .._yaml import load_strict
from .canonical import jcs_bytes
from .contracts import ContractsError, ContractSet


class WireJsonError(ValueError):
    pass


def parse_wire_json(raw: bytes) -> Any:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise WireJsonError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        # Also reject overflow to infinity, unpaired surrogates and unsafe JCS integers.
        jcs_bytes(value)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise WireJsonError(str(exc)) from exc
    return value


class ContractViolation(ValueError):
    def __init__(self, ref: str, json_path: str, message: str):
        self.ref, self.json_path, self.message = ref, json_path, message
        super().__init__(f"{ref} {json_path}: {message}")


def _validate(validator, ref, value):
    try:
        validator.validate(value)
    except ValidationError as exc:
        raise ContractViolation(ref, exc.json_path, exc.message) from exc
    except Unresolvable as exc:
        raise ContractViolation(ref, "$", str(exc)) from exc


@lru_cache(maxsize=128)
def _embedded_validator(raw):
    schema = json.loads(raw)
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise ContractViolation("embedded schema", exc.json_path, exc.message) from exc
    return Draft202012Validator(schema, registry=REGISTRY, format_checker=FormatChecker())


def check_embedded_schema(schema) -> None:
    """The v1 peer accepts fragment-local references in published parameter and result schemas."""
    _embedded_validator(jcs_bytes(schema))
    root = Resource.from_contents(schema, default_specification=DRAFT202012)
    resolver = Registry().resolver_with_root(root)
    todo = [(root, resolver)]
    while todo:
        resource, scope = todo.pop()
        node = resource.contents
        if isinstance(node, dict):
            for key in ("$ref", "$dynamicRef"):
                if key in node:
                    ref = node[key]
                    if not ref.startswith("#"):
                        raise ContractViolation("embedded schema", "$", f"external reference {ref}")
                    try:
                        scope.lookup(ref)
                    except Unresolvable as exc:
                        raise ContractViolation("embedded schema", "$", f"unknown reference {ref}") from exc
        todo.extend((sub, scope.in_subresource(sub)) for sub in resource.subresources())


def validate_embedded(schema, value):
    _validate(_embedded_validator(jcs_bytes(schema)), "embedded schema", value)


class Validators:
    def __init__(self, cs, registry, operations, schemas):
        self.contracts = cs
        self._registry = registry
        self._operations = operations
        self._schemas = schemas
        self._compiled = {}

    @classmethod
    def from_contracts(cls, cs: ContractSet) -> "Validators":
        if cs.lock is None:
            raise ContractsError("validators require a verified contract set")
        path = cs.directory / "openapi.yaml"
        data = path.read_bytes()
        cs.lock.check("openapi.yaml", data)
        api = load_strict(data.decode(), source=str(path))
        schemas = {}
        for name, _digest in cs.lock.files:
            if name.startswith("schemas/") and name.endswith(".schema.json"):
                document = cs.schema(name.split("/")[1].removesuffix(".schema.json"))
                schemas[name.split("/")[1]] = Resource.from_contents(document)
        base = path.as_uri()
        registry = (
            Registry()
            .combine(REGISTRY)
            .with_resources(
                (urljoin(base, "schemas/" + name), resource) for name, resource in schemas.items()
            )
        )
        # Adapted from policy-harness/tests/contract/test_openapi.py:51.
        # Resolve component *responses*, leaving schema $ref siblings intact.
        ops = {}
        for methods in api["paths"].values():
            for op in methods.values():
                if not isinstance(op, dict) or "operationId" not in op:
                    continue
                name = op["operationId"]
                bodies = {("request", "application/json"): {"type": "null"}}
                if "requestBody" in op:
                    bodies["request", "application/json"] = op["requestBody"]["content"]["application/json"][
                        "schema"
                    ]
                for status, response in op["responses"].items():
                    if "$ref" in response:
                        response = api["components"]["responses"][response["$ref"].rsplit("/", 1)[1]]
                    for media, entry in response["content"].items():
                        bodies[status, media] = entry["schema"]
                for (direction, media), schema in bodies.items():
                    ops[name, direction, media] = Draft202012Validator(
                        {"$id": base, **schema}, registry=registry, format_checker=FormatChecker()
                    )
        return cls(cs, registry, ops, schemas)

    def validate_schema(self, ref: str, value) -> None:
        if ref.partition("#")[0] not in self._schemas:
            raise ContractViolation(ref, "$", "unknown contract schema")
        if ref not in self._compiled:
            uri = (self.contracts.directory / "schemas").as_uri() + "/" + ref
            self._compiled[ref] = Draft202012Validator(
                {"$ref": uri}, registry=self._registry, format_checker=FormatChecker()
            )
        _validate(self._compiled[ref], ref, value)

    def validate_request(self, op_id: str, value) -> None:
        self._validate_operation(op_id, "request", "application/json", value)

    def validate_reply(self, op_id: str, status: int, media_type: str, value) -> None:
        if type(status) is not int or not 100 <= status <= 599:
            raise ContractViolation(op_id, "$", "invalid HTTP status")
        media = media_type.partition(";")[0].strip().lower()
        self._validate_operation(op_id, "2XX" if 200 <= status < 300 else "default", media, value)

    def _validate_operation(self, op, direction, media, value):
        try:
            validator = self._operations[op, direction, media]
        except KeyError as exc:
            raise ContractViolation(op, "$", f"unknown operation binding {direction} {media}") from exc
        _validate(validator, op, value)
