import pytest

pytestmark = pytest.mark.e2e


def test_missing_scene_observations(s0, clock, monkeypatch):
    def truth(predicate, target):
        return s0.scene.measurement(predicate, {"target_id": target}, clock.now()).value

    assert truth("generic/identified@1", "cup.blue") == "FALSE"
    assert truth("generic/identified@1", "cup.unseen") == "UNKNOWN"
    assert truth("sim/supported@1", "cup.unseen") == "UNKNOWN"
    assert truth("simulation/empty_hand@1", "cup.unseen") == "TRUE"
    monkeypatch.delitem(s0.scene.entities["cup.red"]["attributes"], "color")
    assert truth("generic/identified@1", "cup.red") == "UNKNOWN"
    monkeypatch.delitem(s0.scene.locations, "cup.red")
    assert truth("sim/supported@1", "cup.red") == "UNKNOWN"
