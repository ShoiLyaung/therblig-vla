import re
from pathlib import Path

from therblig_vla._yaml import load_strict
from therblig_vla.protocol import load_contracts
from therblig_vla.semantics import (
    CardSelection,
    parse_body_profile,
    project_card_semantics,
    project_monitoring,
    project_state_left,
)

SELECTIONS = {
    "acquire-object": CardSelection("acquire_object", "ATOMIC"),
    "move-payload": CardSelection("move_payload", "ATOMIC", frozenset({"waist_assist"})),
    "open-drawer": CardSelection("open_drawer", "PROVIDER_COMPOSITE", frozenset({"collect_evidence"})),
    "assemble-goal": CardSelection("join_parts", "EXPANDABLE", frozenset({"collect_evidence"})),
}


def check_monitoring(card, projection, hands):
    sem = card["semantics"]
    resources = {r["role"]: r["access"] for r in sem["resources"]}
    # policy-harness/tests/contract/test_monitoring.py:133 allows invocation on every card.
    evidence = set(resources) | {"invocation"}
    for raw, need in zip(card["monitoring_requirements"]["needs"], projection.needs, strict=True):
        assert (raw["slot"], raw["kind_id"], raw["required"]) == (need.slot, need.kind_id, need.required)
        for key in ("on_coverage_loss", "arming_grace_policy_ref"):
            assert (key in raw) == need.policies_required
        roles = set(raw["resource_roles"])
        assert roles <= resources.keys()
        if need.required:
            assert any(resources[r] != "OBSERVE" for r in roles)
        assert set(raw["evidence_roles"]) <= evidence
        if need.slot == "contact_force_envelope":
            assert roles & hands
            assert set(raw["evidence_roles"])
            assert set(raw["evidence_roles"]) <= hands


def test_example_cards(catalog, contracts_dir):
    contracts = load_contracts(contracts_dir)
    body = parse_body_profile(contracts.example("body-profile.g1-inspire"))
    actual = []
    for name, sel in SELECTIONS.items():
        card = contracts.example("capability." + name)
        assert card["capability_id"].removeprefix("tvla.") == sel.template
        assert card["extensions"]["x-therblig"] == {
            "code": catalog.row_for_template(sel.template).code,
            "catalog_revision": catalog.catalog_revision,
        }
        sem = card["semantics"]
        got = project_card_semantics(catalog, sel, body).to_contract()
        for key in ("contact", "temporal_form", "composition"):
            assert got[key] == sem[key], (name, key)
        for observed, expected in zip(got["resources"], sem["resources"], strict=True):
            for key in ("role", "access", "kind"):
                assert observed[key] == expected[key], (name, key)
            if observed["required"] != expected["required"]:
                actual.append(
                    dict(
                        card=name,
                        path=f"resources[{observed['role']}].required",
                        card_value=expected["required"],
                        projected=observed["required"],
                    )
                )
        exits = [r.to_contract() for r in project_state_left(catalog, sel, body)]
        if exits != sem["state_left"]:
            actual.append(dict(card=name, path="state_left", card_value=sem["state_left"], projected=exits))
        preds = [
            p
            for p in sem["preconditions"]
            if p["id"] in {"generic/mounted_on@1", "generic/contact_evidence_available@2"}
        ]
        assert got["preconditions"] == preds, name
        hands = {
            p["args"][0]
            for p in preds
            if p["id"] == "generic/contact_evidence_available@2" and p["args"][1] and p["args"][2]
        }
        check_monitoring(card, project_monitoring(catalog, sel, body), hands)
    path = Path(__file__).with_name("known_divergences.yaml")
    known = load_strict(path.read_text(), source=str(path))
    assert [r["issue"] for r in known if r["path"] != "state_left"] == ["ISSUE-01"] * 2
    for row in known:
        assert re.fullmatch(r"ISSUE-[0-9]+", row.pop("issue"))
    assert sorted(actual, key=lambda r: (r["card"], r["path"])) == sorted(
        known, key=lambda r: (r["card"], r["path"])
    )
