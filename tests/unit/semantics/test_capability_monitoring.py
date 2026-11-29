import json
import re
from dataclasses import replace

import pytest

from therblig_vla.semantics import (
    BodyProfileMismatchError,
    CardSelection,
    CompositionError,
    SideAsymmetryError,
    parse_body_profile,
    project_card_semantics,
    project_monitoring,
    project_toolset,
)
from therblig_vla.semantics.capability import check_side_symmetry
from therblig_vla.semantics.variants import row_view


@pytest.fixture
def body():
    kinds = {
        "E": "SENSOR",
        "W": "TORSO",
        "L": "SUPPORT",
        "LA": "MANIPULATOR",
        "RA": "MANIPULATOR",
        "LH": "END_EFFECTOR",
        "RH": "END_EFFECTOR",
    }
    resources = [{"resource_id": track, "kind": kind} for track, kind in kinds.items()]
    for r in resources:
        if r["kind"] == "END_EFFECTOR":
            r["parent_resource_id"] = r["resource_id"][0] + "A"
    return parse_body_profile(
        dict(
            body_id="g1-inspire",
            profile_revision="3",
            resources=resources,
            compatible_combinations=[],
            s0_profiles=[],
        )
    )


def test_observe_only(catalog, body):
    p = project_monitoring(catalog, CardSelection("locate_candidates", "ATOMIC"), body)
    assert p.needs
    assert all(not n.required and not n.policies_required for n in p.needs)


@pytest.mark.parametrize(("code", "mode"), [("FD", "PARENT"), ("PN", "BASELINE")])
def test_internal(catalog, body, code, mode):
    p = project_monitoring(catalog, CardSelection(code, "ATOMIC"), body)
    assert (p.mode, p.needs) == (mode, ())


def test_guarded(catalog, body):
    sel = CardSelection("move_payload_guarded_drawer", "ATOMIC")
    p = project_monitoring(catalog, sel, body)
    assert next(n.bind for n in p.needs if n.slot == "motion_envelope") == "drawer.guarded_sweep"

    def project():
        return project_card_semantics(catalog, sel, body)

    assert [pred.args[0] for pred in project().contact_evidence] == ["supporting_hand", "hand"]
    assert json.dumps(project().to_contract(), sort_keys=True) == json.dumps(
        project().to_contract(), sort_keys=True
    )


def test_selection_errors(catalog, body):
    sel = CardSelection("acquire_object", "EXPANDABLE")
    with pytest.raises(CompositionError, match="EXPANDABLE"):
        project_card_semantics(catalog, sel, body)
    with pytest.raises(BodyProfileMismatchError, match="wrong"):
        project_card_semantics(catalog, sel, replace(body, ref="wrong"))


def test_asymmetry(catalog, body):
    g = catalog.row("G")
    tracks = tuple(replace(t, optional=True) if t.track == "LH" else t for t in g.tracks)
    rows = tuple(replace(g, tracks=tracks) if r == g else r for r in catalog.rows)
    with pytest.raises(SideAsymmetryError, match="hand"):
        project_card_semantics(replace(catalog, rows=rows), CardSelection("acquire_object", "ATOMIC"), body)


def test_mixed_side_rules(catalog):
    rules = catalog.row("G").tracks
    left_hand = next(t for t in rules if t.track == "LH")
    unguarded = replace(left_hand, when=replace(left_hand.when, side=None))
    with pytest.raises(SideAsymmetryError, match="hand"):
        check_side_symmetry((*rules, unguarded))


def test_non_callable_stage_composition(catalog, body):
    with pytest.raises(CompositionError, match="ATOMIC"):
        project_monitoring(catalog, CardSelection("H", "EXPANDABLE"), body)


@pytest.mark.parametrize(
    ("name", "composition", "code"),
    [("R", "ATOMIC", "R"), ("UD", "ATOMIC", "UD"), ("sweep_into_pan", "PROVIDER_COMPOSITE", "U")],
)
def test_empty_selection_keeps_required_needs(catalog, body, name, composition, code):
    expected = {t["kind_id"]: t["required"] for t in catalog.row(code).monitoring["templates"]}
    projection = project_monitoring(catalog, CardSelection(name, composition), body)
    assert {need.kind_id: need.required for need in projection.needs} == expected


def test_all_views(catalog):
    views = [row_view(r, t) for r in catalog.rows for t in r.realization["capability_templates"] or (None,)]
    assert len(views) == 23
    for v in views:
        check_side_symmetry(v.tracks)


def test_toolset(catalog, repo_root):
    doc = (
        (repo_root / "docs/derivations.md").read_text().split("### 条目覆盖")[1].split("Harness 原生操作")[0]
    )
    lines = [line.split("|")[1:3] for line in doc.splitlines() if line.startswith("| `")]
    for entry, (code, desc) in zip(project_toolset(catalog), lines, strict=True):
        assert entry.code == code.strip(" `")
        assert set(entry.templates) <= set(re.findall(r"`([^`]+)`", desc))
