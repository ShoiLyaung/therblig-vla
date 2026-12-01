import importlib.util
from copy import deepcopy
from dataclasses import replace

import pytest

from therblig_vla.protocol.cards import CardAssemblyError, assemble_card
from therblig_vla.semantics import CardSelection, project_state_left

PUBLIC = {
    "acquire-object": CardSelection("acquire_object", "ATOMIC"),
    "move-payload": CardSelection("move_payload", "ATOMIC", frozenset({"waist_assist"})),
    "open-drawer": CardSelection("open_drawer", "PROVIDER_COMPOSITE", frozenset({"collect_evidence"})),
    "assemble-goal": CardSelection("join_parts", "EXPANDABLE", frozenset({"collect_evidence"})),
}


def pointer(value, ref):
    for key in ref.split("/")[1:]:
        value = value[int(key) if isinstance(value, list) else key]
    return value


def expected_field_classes(example):
    system = {"semantics", "monitoring_requirements", "extensions", "schema_digest"}
    expected = {"/" + k: "transcribed" for k in example.keys() - system}
    expected.update({"/extensions/x-therblig": "derived", "/schema_digest": "computed"})
    for key in example["semantics"].keys() - {"preconditions"}:
        expected["/semantics/" + key] = (
            "transcribed" if key in {"information", "grounding", "effects"} else "derived"
        )
    derived_ids = {"generic/mounted_on@1", "generic/contact_evidence_available@2"}
    for i, pred in enumerate(example["semantics"]["preconditions"]):
        expected[f"/semantics/preconditions/{i}"] = "derived" if pred["id"] in derived_ids else "transcribed"
    for i, need in enumerate(example["monitoring_requirements"]["needs"]):
        for key in need:
            kind = "derived" if key in {"slot", "kind_id", "required"} else "transcribed"
            expected[f"/monitoring_requirements/needs/{i}/{key}"] = kind
    return expected


@pytest.mark.parametrize("name", ["acquire-object", "move-payload"])
def test_assembled_derived_reproduction(name, catalog, card_body, publication, validators):
    sel = PUBLIC[name]
    example = validators.contracts.example("capability." + name)
    item = next(a for a in publication.cards if a.selection == sel)
    card = item.card
    assert item.field_classes == expected_field_classes(example)
    assert card.keys() == example.keys()
    assert [entry.to_contract() for entry in project_state_left(catalog, sel, card_body)] == example[
        "semantics"
    ]["state_left"]
    for path, kind in item.field_classes.items():
        if kind == "derived":
            assert pointer(card, path) == pointer(example, path), path


def check_transcription(name, item, deployment, example):
    prefix = f"contracts-v1.0-alpha:examples/capability.{name}.json#"

    def sourced(entry):
        source = entry["source"]
        assert source["kind"] == "public-example-transcription"
        assert source["ref"].startswith(prefix)
        return pointer(example, source["ref"].removeprefix(prefix))

    template = item.selection.template
    spec = deployment.templates[template]
    for field in spec["fields"].values():
        assert field["value"] == sourced(field)
    for entry in spec["preconditions"]:
        if "source" in entry:
            assert entry["value"] == sourced(entry)
    for entry in deployment.bindings[template].values():
        original = sourced(entry)
        for key in entry.keys() - {"bind", "source", "kind_id"}:
            assert entry[key] == original[key]
    # Provider identity and policy version currently carry the deployment's transcribed values.
    reference = {**example, **{k: deployment.manifest[k] for k in ("provider_id", "policy_version")}}
    expected = {path for path, kind in expected_field_classes(example).items() if kind == "transcribed"}
    assert {path for path, kind in item.field_classes.items() if kind == "transcribed"} == expected
    card = item.card
    for path in expected:
        assert pointer(card, path) == pointer(reference, path), path


@pytest.mark.parametrize("label", ["transcription-fidelity (not reproduction evidence)"])
def test_transcription_fidelity(label, publication, deployment, validators):
    for name in ("acquire-object", "move-payload"):
        item = next(a for a in publication.cards if a.selection == PUBLIC[name])
        check_transcription(name, item, deployment, validators.contracts.example("capability." + name))


def test_published_wire(publication, node_digest):
    for assembled in publication.cards:
        card = assembled.card
        publication.validators.validate_schema("capability.schema.json", card)
        assert card.pop("schema_digest") == node_digest(card)


def test_peer_publication(publication, repo_root, monkeypatch):
    path = repo_root.parent / "policy-harness/tests/contract/evidence_rules.py"
    if not path.is_file():
        pytest.skip("policy-harness/tests/contract/evidence_rules.py unavailable")
    import sys

    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    spec = importlib.util.spec_from_file_location("peer_evidence_rules", path)
    rules = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rules)
    for assembled in publication.cards:
        signed = rules.signed_card(assembled.card)
        if assembled.selection.template == "locate_candidates":
            # This peer consumer specifically requires a contact-evidence predicate (line 186).
            with pytest.raises(rules.Ineligible, match="required evidence rule absent"):
                rules.publish(signed)
        else:
            assert rules.publish(signed)


@pytest.mark.parametrize(
    ("slot", "key", "value", "reason"),
    [
        ("motion_envelope", "resource_roles", ["ghost"], "outside card"),
        ("motion_envelope", "resource_roles", ["camera"], "non-observer"),
        ("motion_envelope", "evidence_roles", ["reference"], "outside card"),
        ("contact_force_envelope", "resource_roles", ["arm"], "invalid contact"),
        ("contact_force_envelope", "evidence_roles", ["camera"], "invalid contact"),
        ("contact_force_envelope", "arming_grace_policy_ref", None, "policy presence"),
        ("contact_force_envelope", "bind", "other", "stale kind"),
        ("contact_force_envelope", "argument_bindings", [], "required property"),
        (
            "target_identity",
            "argument_bindings",
            [{"source": "OBSERVATION", "argument": "targets", "selector": "obs", "cardinality": "MANY"}],
            "ISSUE-25",
        ),
    ],
)
def test_invalid_binding(catalog, card_body, deployment, validators, slot, key, value, reason):
    bindings = deepcopy(deployment.bindings)
    entry = bindings["acquire_object"][slot]
    if value is None:
        del entry[key]
    else:
        entry[key] = value
    with pytest.raises(CardAssemblyError, match=reason):
        assemble_card(
            catalog, card_body, PUBLIC["acquire-object"], replace(deployment, bindings=bindings), validators
        )


def test_optional_policy_and_slot_coverage(catalog, card_body, deployment, validators):
    sel = CardSelection("locate_candidates", "ATOMIC")
    for change, reason in [
        ("policy", "policy presence"),
        ("extra", "unexpected monitoring"),
    ]:
        bindings = deepcopy(deployment.bindings)
        slots = bindings[sel.template]
        if change == "policy":
            slots["target_identity"]["on_coverage_loss"] = "SLOW"
        else:
            slots["other"] = slots["target_identity"]
        with pytest.raises(CardAssemblyError, match=reason):
            assemble_card(catalog, card_body, sel, replace(deployment, bindings=bindings), validators)


def test_required_binding_sources_for_scripted_provider(publication):
    for assembled in publication.cards:
        for need in assembled.card["monitoring_requirements"]["needs"]:
            if need["required"]:
                assert {b["source"] for b in need["argument_bindings"]} <= {
                    "CONSTANT",
                    "TARGET",
                    "FORBIDDEN_TARGETS",
                }, "binding sources supported by the scripted provider"


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("omit", "missing projected predicate"),
        ("repeat", "repeated predicate"),
        ("forged", "derived predicate supplied"),
        ("external", "external reference"),
        ("local_missing", "unknown reference"),
    ],
)
def test_reject_unpublishable_card(catalog, card_body, deployment, validators, mutation, reason):
    templates = deepcopy(deployment.templates)
    entry = templates["acquire_object"]
    if mutation == "omit":
        entry["preconditions"].pop(0)
    elif mutation == "repeat":
        entry["preconditions"].append({"derived": "mounted_on"})
    elif mutation == "forged":
        entry["preconditions"].append({"value": {"id": "generic/mounted_on@1", "args": []}, "source": {}})
    else:
        entry["fields"]["result_schema"]["value"] = {
            "$ref": ("urn:sha256:" + "0" * 64 if mutation == "external" else "#/$defs/missing")
        }
    with pytest.raises(CardAssemblyError, match=reason):
        assemble_card(
            catalog, card_body, PUBLIC["acquire-object"], replace(deployment, templates=templates), validators
        )


@pytest.mark.parametrize("label", ["transcription-fidelity (not reproduction evidence)"])
def test_peer_adaptations_have_explicit_provenance(label, deployment, repo_root):
    import json

    root = repo_root.parent / "policy-harness"
    if not (root / "tests/unit/cards").is_dir():
        pytest.skip("policy-harness/tests/unit/cards unavailable")

    def compare(entry, actual):
        source = entry["source"]
        if source["kind"] != "peer-fixture-adaptation":
            return
        filename, fragment = source["ref"].removeprefix("policy-harness@5a8ae6c:").split("#")
        expected = pointer(json.loads((root / filename).read_bytes()), fragment)
        if isinstance(expected, dict) and "slot" in expected:
            expected = {k: v for k, v in expected.items() if k not in ("slot", "required")}
        for path in source.get("adapted", {}):
            parent, _, key = path.rpartition("/")
            original = pointer(expected, parent)
            assert original[key] != pointer(actual, path)
            original[key] = pointer(actual, path)
        assert actual == expected

    for template, spec in deployment.templates.items():
        for entry in (*spec["fields"].values(), *spec["preconditions"]):
            if "source" in entry:
                compare(entry, entry["value"])
        for entry in deployment.bindings[template].values():
            compare(entry, {k: v for k, v in entry.items() if k not in {"bind", "source"}})


def test_policy_coverage_excludes_unavailable_versions(catalog, card_body, deployment, validators):
    from therblig_vla.policies import PolicyRegistry, ScriptedPolicy
    from therblig_vla.protocol import publish_cards

    registry = PolicyRegistry()
    registry.register(ScriptedPolicy("other"))
    publication = publish_cards(catalog, card_body, deployment, validators, registry)
    assert not publication.cards
    assert {e.template for e in publication.blocked} == deployment.templates.keys()


@pytest.mark.parametrize("other_role", [False, True])
def test_contact_force_requires_matching_information(catalog, card_body, deployment, validators, other_role):
    templates = deepcopy(deployment.templates)
    field = templates["acquire_object"]["fields"]["information"]
    info = field["value"]
    if other_role:
        next(r for r in info if r["kind"] == "FORCE_TACTILE")["source_role"] = "arm"
    else:
        field["value"] = [r for r in info if r["kind"] != "FORCE_TACTILE"]
    with pytest.raises(CardAssemblyError, match="missing contact source information"):
        assemble_card(
            catalog, card_body, PUBLIC["acquire-object"], replace(deployment, templates=templates), validators
        )


def test_omitted_optional_slot(catalog, card_body, deployment, validators):
    bindings = deepcopy(deployment.bindings)
    sel = CardSelection("locate_candidates", "ATOMIC")
    del bindings[sel.template]["posture_balance"]
    item = assemble_card(catalog, card_body, sel, replace(deployment, bindings=bindings), validators)
    assert [n["slot"] for n in item.card["monitoring_requirements"]["needs"]] == list(bindings[sel.template])


@pytest.mark.parametrize("mutation", ["empty", "relabel", "wrong_source", "wrong_file"])
def test_transcription_rejects_false_provenance(publication, deployment, validators, mutation):
    item = next(a for a in publication.cards if a.selection.template == "acquire_object")
    if mutation in ("empty", "relabel"):
        classes = {} if mutation == "empty" else {**item.field_classes, "/description": "derived"}
        item = replace(item, field_classes=classes)
    else:
        templates = deepcopy(deployment.templates)
        source = templates[item.selection.template]["fields"]["description"]["source"]
        if mutation == "wrong_source":
            source["kind"] = "provider-authored-simulation"
        else:
            source["ref"] = source["ref"].replace("acquire-object", "other")
        deployment = replace(deployment, templates=templates)
    with pytest.raises(AssertionError):
        check_transcription(
            "acquire-object", item, deployment, validators.contracts.example("capability.acquire-object")
        )


@pytest.mark.parametrize("template", ["move_unloaded", "stage_for_next_use"])
def test_posture_adaptation_names_missing_support(deployment, template):
    need = deployment.bindings[template]["posture_balance"]
    assert need["resource_roles"] == ["arm"]
    assert need["evidence_roles"] == ["arm"]
    for reason in need["source"]["adapted"].values():
        assert "ISSUE-22" in reason
        assert "support" in reason
        assert "optional arm" not in reason


def test_missing_required_slot_blocks_card(catalog, card_body, deployment, validators):
    bindings = deepcopy(deployment.bindings)
    sel = PUBLIC["acquire-object"]
    del bindings[sel.template]["progress_duration"]
    with pytest.raises(CardAssemblyError, match="missing slot") as error:
        assemble_card(catalog, card_body, sel, replace(deployment, bindings=bindings), validators)
    assert error.value.slot == "progress_duration"
