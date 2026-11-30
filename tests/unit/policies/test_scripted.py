import pytest

from therblig_vla.environments import ActionChunk
from therblig_vla.policies import Completion, PolicyContext
from therblig_vla.protocol.validation import validate_embedded


@pytest.mark.parametrize("phase", ["find", "carry"])
def test_scripted_mask_and_completion(phase, policies, publication, invocation_factory):
    inv = invocation_factory(phase)
    card = next(
        a for a in publication.cards if a.card["capability_id"] == inv["capability_ref"]["capability_id"]
    )
    template = card.selection.template
    policy = policies.for_template(template)
    leases = tuple(dict(b, controller_epoch=3, generation=1) for b in inv["bindings"])
    # Deliberately narrow B's write mask; RA has an actual grant but must receive no targets.
    ctx = PolicyContext(
        "eid",
        template,
        card.card,
        inv["params"],
        leases,
        frozenset({"W"}),
        {rid: r["axes"] for rid, r in publication.body.resources.items()},
    )
    assert not policy.trained_here
    session = policy.start(ctx)
    first = session.step({})
    if phase == "carry":
        assert isinstance(first, ActionChunk)
        assert {a for a, v in first.targets} == set(ctx.resource_axes["W"])
        first = session.step({})
    assert isinstance(first, Completion)
    validate_embedded(card.card["result_schema"], first.outputs)


def test_duplicate_registry_is_atomic(policies):
    before = policies.templates()
    with pytest.raises(ValueError, match="already registered"):
        policies.register(policies.for_template("acquire_object"))
    assert before == policies.templates()
