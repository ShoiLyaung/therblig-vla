import pytest

from therblig_vla.protocol import load_contracts
from therblig_vla.semantics.body import parse_body_profile
from therblig_vla.semantics.masks import bind_invocation
from therblig_vla.semantics.variants import InvocationBinding


@pytest.mark.parametrize(
    ("template", "features", "name"),
    [
        ("move_payload_guarded_drawer", ["waist_assist"], "insertion-with-guarded-drawer"),
        ("stage_for_next_use_guarded_drawer", [], "staging-with-guarded-drawer"),
        ("release_to_support_guarded_drawer", ["withdraw"], "release-with-guarded-drawer"),
        ("release_to_support_guarded_drawer", [], "release-in-place-with-guarded-drawer"),
    ],
)
def test_combination(catalog, contracts_dir, template, features, name):
    body = parse_body_profile(load_contracts(contracts_dir).example("body-profile.g1-inspire"))
    combo = next(c for c in body.compatible_combinations if c["combination_id"] == name)
    assignments = bind_invocation(catalog, InvocationBinding(template, features=frozenset(features))).tracks
    handoff = {
        (t.track, t.role, access)
        for t in assignments
        for phase, access in t.phases
        if phase in (None, "handoff") and access != "OBSERVE"
    }
    assert handoff == {(b["resource_id"], b["role"], b["access"]) for b in combo["bindings"]}
