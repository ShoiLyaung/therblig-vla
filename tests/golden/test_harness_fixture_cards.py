import hashlib
import json
from pathlib import Path

import pytest

from therblig_vla._yaml import load_strict
from therblig_vla.semantics import CardSelection, project_card_semantics, project_monitoring


def comparison(cat, body, template, features, fixture):
    selection = CardSelection(template, "ATOMIC", frozenset(features))
    resources = project_card_semantics(cat, selection, body).to_contract()["resources"]
    needs = project_monitoring(cat, selection, body).needs
    expected_resources = fixture["semantics"]["resources"]
    expected_slots = fixture["monitoring_requirements"]["needs"]
    differences = {}
    for name, ours, peer in [
        ("roles", [r["role"] for r in resources], [r["role"] for r in expected_resources]),
        (
            "slots",
            [(n.slot, n.required) for n in needs],
            [(n["slot"], n["required"]) for n in expected_slots],
        ),
    ]:
        if ours != peer:
            differences[name] = {"projected": ours, "peer": peer}
    roles = {r["role"]: r for r in resources}
    for row in expected_resources:
        if row["role"] not in roles:
            differences[f"resources[{row['role']}]"] = {"projected": None, "peer": row}
        for key in ("required", "access", "kind"):
            if row["role"] in roles and row[key] != roles[row["role"]][key]:
                differences[f"{row['role']}.{key}"] = {"projected": roles[row["role"]][key], "peer": row[key]}
    return json.loads(json.dumps(differences))


def test_peer_fixture_divergences(repo_root, catalog, card_body, deployment):
    path = Path(__file__).with_name("harness_fixture_divergences.yaml")
    registry = load_strict(path.read_text(), source=str(path))
    directory = repo_root.parent / "policy-harness/tests/unit/cards"
    if not directory.is_dir():
        pytest.skip("policy-harness/tests/unit/cards unavailable")
    assert set(registry) == {"locate_candidates", "move_unloaded", "stage_for_next_use", "release_to_support"}
    for name, record in registry.items():
        raw = (directory / (name + ".json")).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == record["sha256"]
        diffs = comparison(
            catalog, card_body, name, deployment.manifest["selections"][name]["features"], json.loads(raw)
        )
        assert diffs == {
            k: {"projected": v["projected"], "peer": v["peer"]} for k, v in record["differences"].items()
        }
        assert all(
            v["issue"] in {"ISSUE-21", "ISSUE-22", "ISSUE-23", "ISSUE-24"}
            for v in record["differences"].values()
        )
