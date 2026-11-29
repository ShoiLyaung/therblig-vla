import pytest
import yaml

from therblig_vla.semantics.errors import (
    CatalogError,
    FeatureChoiceError,
    SideRequiredError,
    UnknownFeatureError,
)
from therblig_vla.semantics.masks import bind_invocation, summarize_tracks
from therblig_vla.semantics.variants import InvocationBinding


def test_all_row_masks(catalog, repo_root):
    raw = yaml.safe_load((repo_root / "therbligs/catalog.v0.yaml").read_text())
    assert len(raw["rows"]) == 19
    for row in raw["rows"]:
        summary = summarize_tracks(catalog.row(row["code"]).tracks)
        for key in ("active", "maintained", "observed"):
            assert list(getattr(summary, key)) == row["train_mask"][key]


@pytest.mark.parametrize("template", ["align_for_use", "stage_for_next_use"])
def test_choices(catalog, template):
    def resolve(*features):
        return bind_invocation(catalog, InvocationBinding(template, "RIGHT", frozenset(features)))

    with pytest.raises(FeatureChoiceError, match="exactly one"):
        resolve()
    with pytest.raises(FeatureChoiceError, match="exactly one"):
        resolve("in_hand_alignment", "external_alignment")
    assert resolve("external_alignment").bound_mask.maintained == ("RH",)
    assert "RH" in resolve("in_hand_alignment").bound_mask.active


def test_handoff(catalog):
    bound = bind_invocation(catalog, InvocationBinding("release_to_support", "RIGHT"))
    hand = next(t for t in bound.tracks if t.track == "RH")
    assert (hand.access, hand.action_mask) == ("TAKEOVER", "GRANTED_AFTER_TAKEOVER")
    assert hand.phases == (("handoff", "TAKEOVER"), ("post_handoff", "DRIVE"))


def test_invalid_side(catalog):
    with pytest.raises(CatalogError, match="RIGTH"):
        bind_invocation(catalog, InvocationBinding("move_payload", "RIGTH"))


def test_guards(catalog):
    with pytest.raises(SideRequiredError, match="move_payload"):
        bind_invocation(catalog, InvocationBinding("move_payload"))
    with pytest.raises(UnknownFeatureError, match="mystery"):
        bind_invocation(catalog, InvocationBinding("move_payload", "RIGHT", frozenset({"mystery"})))
    assert not bind_invocation(catalog, InvocationBinding("sweep_into_pan")).tracks
    sweep = bind_invocation(
        catalog, InvocationBinding("sweep_into_pan", features=frozenset({"two_tools_retained"}))
    )
    assert sweep.bound_mask.active == ("LA", "RA", "W")
