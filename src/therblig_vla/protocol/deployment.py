"""Read and cross-check the three versioned deployment documents."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .._paths import repo_root
from .._yaml import load_strict
from .validation import parse_wire_json, validate_embedded


@dataclass(frozen=True, slots=True)
class Deployment:
    manifest: Mapping
    templates: Mapping
    bindings: Mapping
    root: Path


def load_deployment(root: Path | None = None) -> Deployment:
    project = repo_root()
    if project is None and root is None:
        raise ValueError("deployment directory required outside the source tree")
    directory = Path(root) if root is not None else project / "deployments/scripted-a01"
    schema_dir = project / "deployments" if project else directory.parent

    def read(name):
        path = directory / (name + ".yaml")
        return load_strict(path.read_text(encoding="utf-8"), source=str(path))

    manifest, templates, bindings = read("manifest"), read("templates"), read("monitoring-binding")
    schema = parse_wire_json((schema_dir / "deployment.schema.json").read_bytes())
    validate_embedded(schema, {"manifest": manifest, "templates": templates, "bindings": bindings})
    if not manifest["revision"] == templates["revision"] == bindings["revision"]:
        raise ValueError("deployment revision mismatch")
    if manifest["profile_id"] != bindings["profile_id"]:
        raise ValueError("monitoring profile mismatch")
    if not manifest["selections"].keys() == templates["templates"].keys() == bindings["templates"].keys():
        raise ValueError("deployment template sets differ")
    return Deployment(manifest, templates["templates"], bindings["templates"], directory)
