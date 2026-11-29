from itertools import combinations
from pathlib import Path

import pytest
import yaml

from therblig_vla.semantics.errors import FeatureChoiceError
from therblig_vla.semantics.masks import bind_invocation
from therblig_vla.semantics.variants import InvocationBinding, known_features, resolve_template

BINDINGS = yaml.safe_load(Path(__file__).with_name("simo_bindings.yaml").read_bytes())
TEXT = {"MASKED": "屏蔽", "GRANTED_AXES": "仅已授权轴", "GRANTED_AFTER_TAKEOVER": "接管后授权轴"}


def test_fixture_coverage(catalog, scenarios_dir):
    expected = set()
    templates = {t for row in catalog.rows for t in row.realization["capability_templates"]}
    for path in scenarios_dir.glob("A*.yaml"):
        case = yaml.safe_load(path.read_bytes())
        declared = [p["id"] for p in case["phases"]]
        observed = [p["phase"] for p in case["simo"]]
        assert len(set(declared)) == len(declared), path.stem
        assert sorted(observed) == sorted(declared), path.stem
        expected.update(f"{path.stem}.{p['id']}" for p in case["phases"] if p["capability"] in templates)
    assert len(expected) == 32
    assert expected == set(BINDINGS)


def matches(catalog, binding, lanes):
    assert lanes.keys() - {"MON", "S2"} == {"LA", "RA", "LH", "RH", "W", "L", "E"}
    assignments = {t.track: t for t in bind_invocation(catalog, binding).tracks}
    for track, lane in lanes.items():
        if track in ("MON", "S2"):
            continue
        if track in assignments:
            t = assignments[track]
            actual = (t.owner, t.access, TEXT[t.action_mask])
        else:
            actual = ("S1", "OBSERVE", "屏蔽") if track == "E" else ("S0", "MAINTAINED", "屏蔽")
        if actual != (lane["owner"], lane["access"], lane["action_mask"]):
            return False
    return True


def test_simo(catalog, phase_case):
    key, template, lanes = phase_case
    if template.startswith("s2."):
        pytest.skip(f"{template}: internal S2 phase")
    if key not in BINDINGS:
        pytest.skip(f"{template}: absent from catalog")
    raw = BINDINGS[key]
    assert raw["template"] == template
    side, features = raw["side"], frozenset(raw["features"])
    assert matches(catalog, InvocationBinding(template, side, features), lanes), key
    view = resolve_template(catalog, template)
    candidates = sorted(known_features(view))
    sides = ("LEFT", "RIGHT") if any(t.when.side for t in view.tracks) else (None,)
    solutions = set()
    for choice in sides:
        for size in range(len(candidates) + 1):
            for subset in combinations(candidates, size):
                selected = frozenset(subset)
                try:
                    ok = matches(catalog, InvocationBinding(template, choice, selected), lanes)
                except FeatureChoiceError:
                    continue
                if ok:
                    solutions.add((choice, selected))
    assert (side, features) in solutions
    assert not any(choice == side and subset < features for choice, subset in solutions)
