import json
from dataclasses import FrozenInstanceError

import pytest
import yaml

from therblig_vla.semantics.errors import (
    CatalogInvariantError,
    CatalogSchemaError,
    TrackConflictError,
    UnknownCodeError,
    UnknownTemplateError,
)
from therblig_vla.semantics.loader import load_catalog, parse_catalog
from therblig_vla.semantics.variants import resolve_template


def test_empty_variant_tracks_inherit_row(repo_root):
    base = repo_root / "therbligs"
    raw = yaml.safe_load((base / "catalog.v0.yaml").read_text())
    row = next(r for r in raw["rows"] if r["code"] == "U")
    variant = next(v for v in row["template_variants"] if v["template"] == "open_drawer")
    variant["tracks"] = []
    catalog = parse_catalog(json.dumps(raw), schema=json.loads((base / "catalog.schema.json").read_text()))
    assert resolve_template(catalog, "open_drawer").tracks == catalog.row("U").tracks


def test_current():
    c = load_catalog()
    assert [r.code for r in c.rows] == [
        "SH",
        "FD",
        "ST",
        "G",
        "H",
        "TL",
        "TE",
        "P",
        "A",
        "U",
        "DA",
        "I",
        "PP",
        "RL",
        "UD",
        "AD",
        "PN",
        "R",
        "x.locomote",
    ]
    assert (c.catalog_revision, c.body_profile) == ("0.2.0", "g1-inspire@3")
    g, h = c.row("G"), c.row("H")
    assert g.information_evidence == h.information_evidence
    assert g.information_evidence[0] is not h.information_evidence[0]
    with pytest.raises(FrozenInstanceError):
        g.code = "x"
    with pytest.raises(UnknownCodeError, match="XX"):
        c.row("XX")
    with pytest.raises(UnknownTemplateError, match="unknown"):
        c.row_for_template("unknown")


@pytest.mark.parametrize(
    ("change", "exc"),
    [
        ("missing", CatalogSchemaError),
        ("enum", CatalogSchemaError),
        ("compose", UnknownCodeError),
        ("overlap", TrackConflictError),
        ("mask", CatalogInvariantError),
        ("duplicate", CatalogInvariantError),
        ("override", UnknownTemplateError),
        ("duplicate_override", CatalogInvariantError),
        ("identical_override", CatalogInvariantError),
    ],
)
def test_bad_catalog(repo_root, change, exc):
    base = repo_root / "therbligs"
    raw = yaml.safe_load((base / "catalog.v0.yaml").read_text())
    rows = {r["code"]: r for r in raw["rows"]}
    g = rows["G"]
    match change:
        case "missing":
            del g["train_mask"]
        case "enum":
            g["temporal_form"] = "INVALID"
        case "compose":
            rows["TL"]["template_variants"][0]["compose_codes"].append("XX")
        case "overlap":
            g["tracks"].append(g["tracks"][3] | {"access": "DEPEND"})
        case "mask":
            g["train_mask"]["active"].pop()
        case "duplicate":
            raw["rows"].append(g)
        case "override":
            rows["TL"]["monitoring"]["variant_overrides"][0]["variant"] = "move_payload"
        case "identical_override":
            overrides = rows["TL"]["monitoring"]["variant_overrides"]
            overrides.append(overrides[0].copy())
        case "duplicate_override":
            overrides = rows["TL"]["monitoring"]["variant_overrides"]
            overrides.append(overrides[0] | {"bind": "another.binding"})
    with pytest.raises(exc) as err:
        parse_catalog(json.dumps(raw), schema=json.loads((base / "catalog.schema.json").read_text()))
    if exc is CatalogSchemaError:
        assert err.value.json_path.startswith("$.rows[")
