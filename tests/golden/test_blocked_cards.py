from pathlib import Path

from therblig_vla._yaml import load_strict


def test_blocked_cards(publication):
    path = Path(__file__).with_name("blocked_cards.yaml")
    expected = load_strict(path.read_text(), source=str(path))
    assert [r["issue"] for r in expected] == ["ISSUE-21"]
    fields = ("template", "slot", "bind", "missing_role")
    assert [{k: getattr(e, k) for k in fields} for e in publication.blocked] == [
        {k: r[k] for k in fields} for r in expected
    ], "If ISSUE-21 has landed, remove the registry entry and enable all seven phases."
    assert {a.card["extensions"]["x-therblig"]["code"] for a in publication.cards} == {
        "SH",
        "G",
        "TL",
        "PP",
        "RL",
    }
