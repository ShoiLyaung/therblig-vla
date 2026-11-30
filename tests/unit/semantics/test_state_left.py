from dataclasses import replace
from itertools import combinations

import pytest

from therblig_vla.semantics import (
    CardSelection,
    StateLeftConflictError,
    StateLeftGapError,
    project_state_left,
)
from therblig_vla.semantics.model import freeze
from therblig_vla.semantics.variants import known_features, resolve_template


def test_all_templates(catalog, card_body):
    for row in catalog.rows:
        for template in row.realization["capability_templates"]:
            view = resolve_template(catalog, template)
            candidates = sorted(known_features(view) - view.preset)
            for count in range(len(candidates) + 1):
                for enabled in combinations(candidates, count):
                    features = frozenset(enabled)
                    if any(
                        len((features | view.preset).intersection(g)) != 1
                        for g in row.required_feature_choices
                    ):
                        continue
                    sel = CardSelection(template, row.realization["composition_options"][0], features)
                    if template == "separate_parts":
                        # catalog.v0.yaml:469 gives both released and retained hand exits (ISSUE-09).
                        with pytest.raises(StateLeftConflictError, match="separate_parts/hand"):
                            project_state_left(catalog, sel, card_body)
                    else:
                        project_state_left(catalog, sel, card_body)


@pytest.mark.parametrize(("missing", "error"), [(True, StateLeftGapError), (False, StateLeftConflictError)])
def test_bad_exits(catalog, card_body, missing, error):
    row = catalog.row("G")
    exits = (
        row.state_left[:1]
        if missing
        else (*row.state_left, freeze({"tracks": ["RH"], "when": "if_bound", "disposition": "RELEASED"}))
    )
    changed = replace(catalog, rows=(replace(row, state_left=exits),))
    with pytest.raises(error, match="/hand"):
        project_state_left(changed, CardSelection("acquire_object", "ATOMIC"), card_body)


def test_hold_condition_retained(catalog, card_body):
    left = project_state_left(catalog, CardSelection("acquire_object", "ATOMIC"), card_body)
    assert next(r for r in left if r.role == "hand").assumed_when == "control_acquired"
