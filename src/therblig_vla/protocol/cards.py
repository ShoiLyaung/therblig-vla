"""Publish pinned cards by composing catalog projections with sourced deployment fields."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Protocol

from ..semantics import (
    ActionMask,
    BodyProfile,
    CardSelection,
    Catalog,
    CatalogError,
    InvocationBinding,
    Side,
    bind_invocation,
    project_card_semantics,
    project_monitoring,
    project_state_left,
    resolve_template,
)
from .canonical import card_digest, jcs_bytes
from .deployment import Deployment
from .validation import ContractViolation, Validators, check_embedded_schema

PROTOCOL_VERSION = "1.0.0"
CONTACT_HAND = "END_EFFECTOR publishing generic/contact_evidence_available@2"


class PolicyVersion(Protocol):
    version: str


class PolicyCoverage(Protocol):
    def templates(self) -> frozenset[str]: ...
    def for_template(self, template: str) -> PolicyVersion: ...


class CardAssemblyError(ValueError):
    def __init__(self, template, reason, *, slot=None, bind=None, missing_role=None):
        self.template, self.slot, self.bind = template, slot, bind
        self.reason, self.missing_role = reason, missing_role
        super().__init__(" / ".join(filter(None, (template, slot, bind, reason, missing_role))))


@dataclass(frozen=True, slots=True)
class AssembledCard:
    wire: bytes
    field_classes: Mapping[str, str]
    selection: CardSelection

    @property
    def card(self) -> dict:
        return json.loads(self.wire)


@dataclass(frozen=True, slots=True)
class Publication:
    cards: tuple[AssembledCard, ...]
    blocked: tuple[CardAssemblyError, ...]
    validators: Validators
    catalog: Catalog
    body: BodyProfile

    def writable_tracks(self, selection: CardSelection, bindings: list[dict]) -> frozenset[str]:
        """Match one complete side-specific B projection, allowing unbound optional card roles."""
        view = resolve_template(self.catalog, selection.template)
        sides = tuple(Side) if any(t.when.side for t in view.tracks) else (None,)
        actual = {(b["role"], b["resource_id"], b["access"]) for b in bindings}
        for side in sides:
            tracks = bind_invocation(
                self.catalog, InvocationBinding(selection.template, side, selection.features)
            ).tracks
            if actual <= {(t.role, t.track, t.access) for t in tracks}:
                return frozenset(
                    t.track
                    for t in tracks
                    if t.action_mask != ActionMask.MASKED and (t.role, t.track, t.access) in actual
                )
        raise ValueError("bindings do not match any selected side")


def _predicates(template, projected, entries, classes):
    families = {"mounted_on": projected.mounted_on, "contact_evidence": projected.contact_evidence}
    used = set()
    result = []
    derived_ids = {"generic/mounted_on@1", "generic/contact_evidence_available@2"}
    for entry in entries:
        if "derived" in entry:
            family = entry["derived"]
            if family not in families or family in used:
                raise CardAssemblyError(template, f"invalid or repeated predicate placeholder {family}")
            used.add(family)
            rows = [p.to_contract() for p in families[family]]
            kind = "derived"
        else:
            rows = [entry["value"]]
            if rows[0]["id"] in derived_ids:
                raise CardAssemblyError(template, "derived predicate supplied as frozen input")
            kind = "transcribed"
        for row in rows:
            classes[f"/semantics/preconditions/{len(result)}"] = kind
            result.append(row)
    if any(rows and family not in used for family, rows in families.items()):
        raise CardAssemblyError(template, "missing projected predicate placeholder")
    return result


def _arguments(bindings, target_params, example):
    """Materialize the peer-supported selectors with representative, schema-valid EntityRefs."""
    targets = {name: {**example["targets"][0], "entity_id": name} for name in target_params}
    args = {}
    for b in bindings:
        name, source = b["argument"], b["source"]
        if name in args:
            raise ValueError(f"duplicate monitoring argument {name}")
        if source == "CONSTANT":
            value = b["value"]
        elif source == "TARGET" and b["selector"].startswith("$."):
            value = targets[b["selector"][2:]]
            if b["cardinality"] == "MANY":
                value = [value]
        elif source == "FORBIDDEN_TARGETS" and b["selector"] == "forbidden_targets":
            value = example["forbidden_targets"]
        else:
            raise ValueError(f"unsupported selector for {source} (ISSUE-25)")
        if isinstance(value, list) != (b["cardinality"] == "MANY"):
            raise ValueError(f"wrong cardinality for {name}")
        args[name] = value
    return args


def _monitoring(template, projection, projected, profile, grounding, validators, classes):
    roles = {r.role: r.access for r in projected.resources}
    selectors = {p.args[0]: p.args[1] for p in projected.contact_evidence}
    hands = selectors.keys()
    if profile.keys() - {n.slot for n in projection.needs}:
        raise CardAssemblyError(template, "unexpected monitoring slot")
    example = validators.contracts.example("invocation.pick-red-cup")
    result = []
    for need in projection.needs:

        def error(reason, missing_role=None, *, need=need):
            return CardAssemblyError(
                template, reason, slot=need.slot, bind=need.bind, missing_role=missing_role
            )

        contact = need.slot == "contact_force_envelope"
        if contact and need.required and not hands:
            raise error("missing contact evidence role", CONTACT_HAND)
        entry = profile.get(need.slot)
        if entry is None and not need.required:
            continue
        if entry is None or (entry["kind_id"], entry["bind"]) != (need.kind_id, need.bind):
            raise error("missing slot or stale kind/bind")
        policy = {k: v for k, v in entry.items() if k not in {"kind_id", "bind", "source"}}
        if policy.keys() - {
            "resource_roles",
            "evidence_roles",
            "argument_bindings",
            "on_coverage_loss",
            "arming_grace_policy_ref",
        }:
            raise error("unrecognized monitoring policy field")
        resources, evidence = set(policy["resource_roles"]), set(policy["evidence_roles"])
        if not resources <= roles.keys() or not evidence <= (roles.keys() | {"invocation"}):
            raise error("role outside card scope")
        if need.required and not any(roles[r] != "OBSERVE" for r in resources):
            raise error("required need must constrain a non-observer")
        if contact and (not resources & hands or not evidence or not evidence <= hands):
            raise error("invalid contact resource or evidence role", CONTACT_HAND)
        if any((k in policy) != need.required for k in ("arming_grace_policy_ref", "on_coverage_loss")):
            raise error("coverage policy presence disagrees with projected requiredness")
        try:
            args = _arguments(policy["argument_bindings"], grounding["target_params"], example)
            if need.kind_id != f"generic/{need.slot}@1":
                raise ValueError("unsupported clause kind (ISSUE-25)")
            validators.validate_schema(f"monitoring-clause-kinds.schema.json#/$defs/{need.slot}", args)
            if contact and any(
                not set(args["channel_ids"]) <= set(selectors[r]["channel_ids"]) for r in evidence
            ):
                raise ValueError("channel outside contact selector")
        except (KeyError, ValueError) as exc:
            raise error(str(exc)) from exc
        prefix = f"/monitoring_requirements/needs/{len(result)}/"
        layer1 = {"slot": need.slot, "kind_id": need.kind_id, "required": need.required}
        classes.update({prefix + k: "derived" for k in layer1})
        classes.update({prefix + k: "transcribed" for k in policy})
        result.append(layer1 | policy)
    return {"needs": result}


def assemble_card(
    catalog: Catalog, body: BodyProfile, sel: CardSelection, dep: Deployment, validators: Validators
) -> AssembledCard:
    template = sel.template
    manifest = dep.manifest
    if (catalog.catalog_revision, body.ref) != (manifest["catalog_revision"], manifest["body_profile"]):
        raise CardAssemblyError(template, "catalog/body revision mismatch")
    selection = manifest["selections"].get(template)
    if not selection or (sel.composition, sel.features) != (
        selection["composition"],
        frozenset(selection["features"]),
    ):
        raise CardAssemblyError(template, "selection outside deployment")
    try:
        projected = project_card_semantics(catalog, sel, body)
        sem = projected.to_contract()
        left = project_state_left(catalog, sel, body)
        projection = project_monitoring(catalog, sel, body)
        spec = dep.templates[template]
        fields = {k: v["value"] for k, v in spec["fields"].items()}
        classes = {"/semantics/" + k: "derived" for k in (*sem, "state_left") if k != "preconditions"}
        sem["preconditions"] = _predicates(template, projected, spec["preconditions"], classes)
        sem["state_left"] = [entry.to_contract() for entry in left]
        for key in ("grounding", "effects", "information"):
            sem[key] = fields.pop(key)
            classes["/semantics/" + key] = "transcribed"
        information = {(i["source_role"], i["kind"]) for i in sem["information"]}
        for pred in projected.contact_evidence:
            role, selector, _ = pred.args
            if (role, selector["information_kind"]) not in information:
                raise CardAssemblyError(template, "missing contact source information", missing_role=role)
        needs = _monitoring(
            template, projection, projected, dep.bindings[template], sem["grounding"], validators, classes
        )
        system = {
            "protocol_version": PROTOCOL_VERSION,
            "capability_id": manifest["namespace"] + "." + template,
            "provider_id": manifest["provider_id"],
            "policy_version": manifest["policy_version"],
        }
        classes.update({"/" + k: "transcribed" for k in fields.keys() | system.keys()})
        classes.update({"/extensions/x-therblig": "derived", "/schema_digest": "computed"})
        card = (
            fields
            | system
            | {
                "semantics": sem,
                "monitoring_requirements": needs,
                "extensions": {
                    "x-therblig": {
                        "code": catalog.row_for_template(template).code,
                        "catalog_revision": catalog.catalog_revision,
                    }
                },
            }
        )
        card["schema_digest"] = card_digest(card)
        validators.validate_schema("capability.schema.json", card)
        for key in ("parameter_schema", "result_schema"):
            check_embedded_schema(card[key])
    except (KeyError, TypeError, ContractViolation, CatalogError) as exc:
        raise CardAssemblyError(template, str(exc)) from exc
    return AssembledCard(jcs_bytes(card), MappingProxyType(classes), sel)


def publish_cards(catalog, body, dep, validators, policies: PolicyCoverage) -> Publication:
    cards, blocked = [], []
    for template, choice in dep.manifest["selections"].items():
        sel = CardSelection(template, choice["composition"], frozenset(choice["features"]))
        try:
            item = assemble_card(catalog, body, sel, dep, validators)
            if (
                template not in policies.templates()
                or policies.for_template(template).version != dep.manifest["policy_version"]
                or sel.composition == "EXPANDABLE"
                or item.card["interaction"] != "EXECUTION"
            ):
                raise CardAssemblyError(template, "no executable policy")
        except CardAssemblyError as exc:
            blocked.append(exc)
        else:
            cards.append(item)
    return Publication(tuple(cards), tuple(blocked), validators, catalog, body)
