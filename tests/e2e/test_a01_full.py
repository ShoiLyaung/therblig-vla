from copy import deepcopy

import pytest

from therblig_vla._yaml import load_strict

pytestmark = pytest.mark.e2e


def test_full(make_rig, publication, repo_root):
    path = repo_root / "tests/golden/blocked_cards.yaml"
    registered = load_strict(path.read_text(), source=str(path))
    if registered is None:  # An empty registry after ISSUE-21 lands.
        registered = []
    fields = ("template", "slot", "bind", "missing_role")
    actual = [{"issue": "ISSUE-21", **{k: getattr(e, k) for k in fields}} for e in publication.blocked]
    assert actual == registered
    if registered:
        (entry,) = registered
        assert entry["template"] == "move_unloaded"
        assert publication.blocked[0].reason == "missing contact evidence role"
        assert "move_unloaded" not in {c.selection.template for c in publication.cards}
        pytest.skip("ISSUE-21: move_unloaded has no hand evidence for the required contact_force_envelope")

    from .assertions import assert_successful_path

    rig = make_rig(full=True)
    assert len(rig.cards) == 6
    assert rig.graph.terminal == "withdraw"
    phases = ("find", "approach", "acquire", "carry", "stage", "release", "withdraw")
    scene = rig.s0.scene
    cup = scene.entities["cup.red"]
    initial = deepcopy(cup["grounding"])

    def verified(phase):
        return (
            rig.store.one(
                "SELECT 1 FROM nodes WHERE task=? AND node=? AND state='SUCCESS'", (rig.task, phase)
            )
            is not None
        )

    rig.until("approach verified", lambda: verified("approach"))
    assert scene.pose == "pregrasp"
    assert scene.held is None
    assert scene.locations["cup.red"] == "table"
    assert cup["grounding"] == initial
    rig.until("release verified", lambda: verified("release"))
    placed = deepcopy(cup["grounding"])
    assert placed == scene.entities["shelf"]["grounding"]
    assert scene.locations["cup.red"] == "shelf"
    rig.until("seven-phase task success", lambda: rig.task_view()["state"] == "SUCCESS")
    assert scene.pose == "withdrawn"
    assert cup["grounding"] == placed
    assert scene.held is None
    assert [n.id for n in rig.graph.nodes if n.capability == "tvla.move_unloaded"] == ["approach", "withdraw"]
    assert_successful_path(rig, phases)
