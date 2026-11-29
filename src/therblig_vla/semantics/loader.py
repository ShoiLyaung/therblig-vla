import json
from collections.abc import Mapping
from itertools import combinations
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from referencing import Registry

from therblig_vla._paths import repo_root
from therblig_vla._yaml import StrictYamlError, load_strict

from .errors import (
    CatalogInvariantError,
    CatalogSchemaError,
    CatalogYamlError,
    TrackConflictError,
    UnknownCodeError,
    UnknownTemplateError,
)
from .model import Access, Catalog, Guard, Row, Side, TrackRule, TrainMask, Variant, freeze, summarize_tracks


def _tracks(records):
    rules = []
    for record in records:
        guard = dict(record["when"])
        if "side" in guard:
            guard["side"] = Side(guard["side"])
        rules.append(TrackRule(**(record | {"access": Access(record["access"]), "when": Guard(**guard)})))
    return tuple(rules)


def _row(raw):
    fields = {k: freeze(v) for k, v in raw.items()}
    variants = []
    for v in raw.get("template_variants", []):
        variant = {k: freeze(value) for k, value in v.items()}
        if "tracks" in v:
            variant["tracks"] = _tracks(v["tracks"])
        variants.append(Variant(**variant))
    fields.update(
        tracks=_tracks(raw["tracks"]),
        train_mask=TrainMask(**fields["train_mask"]),
        template_variants=tuple(variants),
    )
    return Row(**fields)


def _unique(values, context):
    seen = set()
    for value in values:
        if value in seen:
            raise CatalogInvariantError(f"duplicate {context}: {value}")
        seen.add(value)


def _check_tracks(row, tracks, exits):
    names = {t.track for t in tracks}
    for item in exits:
        if set(item.get("tracks", ())) - names:
            raise CatalogInvariantError(f"{row.code}: exit outside effective tracks")
    for a, b in combinations(tracks, 2):
        if a.track != b.track:
            continue
        x, y = a.when, b.when
        if (x.side and y.side and x.side != y.side) or (x.phase and y.phase and x.phase != y.phase):
            continue
        if x.feature != y.feature and any(
            {x.feature, y.feature} <= set(g) for g in row.required_feature_choices
        ):
            continue
        raise TrackConflictError(f"{row.code}: overlapping {a.track} rules")


def _check(catalog):
    rows = catalog.rows
    _unique((r.code for r in rows), "code")
    _unique((r.label["code"] for r in rows), "label code")
    _unique((t for r in rows for t in r.realization["capability_templates"]), "template")
    codes = {r.code for r in rows}
    for r in rows:
        templates = r.realization["capability_templates"]
        _unique((v.template for v in r.template_variants), "variant")
        _check_tracks(r, r.tracks, r.state_left)
        if summarize_tracks(r.tracks) != r.train_mask:
            raise CatalogInvariantError(f"{r.code}: inconsistent train_mask")
        info = set(r.information_optional)
        for alt in r.information_alternatives:
            info.update((alt["preferred"], *alt["substitutes"]))
        if info - set(r.information):
            raise CatalogInvariantError(f"{r.code}: unknown information {info - set(r.information)}")
        for v in r.template_variants:
            if v.template not in templates:
                raise UnknownTemplateError(v.template)
            if r.code not in v.compose_codes or set(v.compose_codes) - codes:
                raise UnknownCodeError(f"{r.code}: invalid compose_codes {v.compose_codes}")
            _check_tracks(
                r,
                v.tracks or r.tracks,
                v.state_left if v.state_left is not None else r.state_left,
            )
        kinds = {t["kind_id"] for t in r.monitoring["templates"]}
        variants = {v.template for v in r.template_variants}
        overrides = r.monitoring.get("variant_overrides", ())
        _unique(((o["variant"], o["kind_id"]) for o in overrides), f"{r.code} monitoring override")
        for o in overrides:
            if o["variant"] not in variants:
                raise UnknownTemplateError(o["variant"])
            if o["kind_id"] not in kinds:
                raise CatalogInvariantError(f"{r.code}: unknown override kind {o['kind_id']}")


def parse_catalog(text: str, *, schema: Mapping[str, Any], source: str = "<string>") -> Catalog:
    try:
        raw = load_strict(text, source=source)
    except StrictYamlError as exc:
        raise CatalogYamlError(str(exc)) from exc
    try:
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, registry=Registry()).validate(raw)
    except ValidationError as exc:
        # Identical overrides trigger schema uniqueness before the per-pair invariant runs.
        if exc.validator == "uniqueItems" and list(exc.path)[-2:] == ["monitoring", "variant_overrides"]:
            raise CatalogInvariantError(f"{exc.json_path}: duplicate monitoring override") from exc
        raise CatalogSchemaError(exc.json_path, exc.message) from exc
    except SchemaError as exc:
        raise CatalogSchemaError(exc.json_path, exc.message) from exc
    catalog = Catalog(
        raw["catalog_revision"],
        raw["body_profile"],
        freeze(raw["global_modes"]),
        tuple(_row(r) for r in raw["rows"]),
    )
    _check(catalog)
    return catalog


def load_catalog(path: Path | None = None, *, schema_path: Path | None = None) -> Catalog:
    if path is None:
        root = repo_root()
        if root is None:
            raise FileNotFoundError("provide path to therbligs/catalog.v0.yaml")
        path = root / "therbligs/catalog.v0.yaml"
    path = Path(path)
    schema_path = schema_path or path.with_name("catalog.schema.json")
    return parse_catalog(
        path.read_text(encoding="utf-8"), schema=json.loads(schema_path.read_bytes()), source=str(path)
    )
