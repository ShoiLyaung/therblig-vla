"""Single-document YAML with string keys and JSON scalar semantics."""

import json
import math
import re
from typing import Any, ClassVar

import yaml


class StrictYamlError(ValueError):
    def __init__(self, source: str, line: int, column: int, message: str) -> None:
        self.source, self.line, self.column = source, line, column
        super().__init__(f"{source}:{line}:{column}: {message}")


class _Loader(yaml.SafeLoader):
    yaml_implicit_resolvers: ClassVar[dict] = {}


_PREFIX = "tag:yaml.org,2002:"
_SCALAR = re.compile(r"(?:true|false|null|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)\Z")
_JSON_SCALAR = object()
_Loader.add_implicit_resolver(_JSON_SCALAR, _SCALAR, list("tfn-0123456789"))


def load_strict(text: str, *, source: str) -> Any:
    def fail(node, message):
        mark = node.start_mark
        raise StrictYamlError(source, mark.line + 1, mark.column + 1, message)

    def decode(node, ancestors):
        if node in ancestors:
            fail(node, "recursive alias")
        path = ancestors | {node}
        if isinstance(node, yaml.MappingNode) and node.tag == _PREFIX + "map":
            result = {}
            for key, value in node.value:
                if not isinstance(key, yaml.ScalarNode) or key.tag != _PREFIX + "str" or key.value == "<<":
                    fail(key, "expected string key; merge keys are unsupported")
                if key.value in result:
                    fail(key, f"duplicate key {key.value!r}")
                result[key.value] = decode(value, path)
            return result
        if isinstance(node, yaml.SequenceNode) and node.tag == _PREFIX + "seq":
            return [decode(child, path) for child in node.value]
        if isinstance(node, yaml.ScalarNode):
            if node.tag == _PREFIX + "str":
                return node.value
            if node.tag is _JSON_SCALAR:
                try:
                    value = json.loads(node.value)
                except ValueError as exc:
                    mark = node.start_mark
                    raise StrictYamlError(source, mark.line + 1, mark.column + 1, str(exc)) from exc
                if isinstance(value, float) and not math.isfinite(value):
                    fail(node, "non-finite JSON number")
                return value
        fail(node, f"unsupported YAML tag {node.tag}")

    try:
        root = yaml.compose(text, Loader=_Loader)
        return decode(root, set()) if root is not None else None
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        raise StrictYamlError(
            source, mark.line + 1 if mark else 1, mark.column + 1 if mark else 1, str(exc)
        ) from exc
