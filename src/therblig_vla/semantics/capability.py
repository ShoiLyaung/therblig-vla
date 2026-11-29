from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from .body import BodyProfile
from .errors import BodyProfileMismatchError, CompositionError, SideAsymmetryError, TrackConflictError
from .model import Access, Catalog, Composition, FrozenMap, TrackRule, freeze, thaw
from .variants import CardSelection, merge_phases, resolve_template, role, selected_rules

INFO = {
    "V": "VISUAL_SEMANTIC",
    "G": "POSE",
    "F": "FORCE_TACTILE",
    "P": "PROPRIOCEPTION",
    "T": "TASK_CONTEXT",
    "Q": "REFERENCE_STANDARD",
}


@dataclass(frozen=True, slots=True)
class Resource:
    role: str
    access: Access
    required: bool
    kind: str


@dataclass(frozen=True, slots=True)
class Predicate:
    id: str
    args: tuple[Any, ...]

    def to_contract(self) -> dict[str, Any]:
        return {"id": self.id, "args": thaw(self.args)}


@dataclass(frozen=True, slots=True)
class CardSemantics:
    temporal_form: str
    composition: Composition
    contact: FrozenMap
    resources: tuple[Resource, ...]
    mounted_on: tuple[Predicate, ...]
    contact_evidence: tuple[Predicate, ...]

    def to_contract(self) -> dict[str, Any]:
        return {
            "temporal_form": self.temporal_form,
            "composition": self.composition,
            "contact": thaw(self.contact),
            "resources": [asdict(r) for r in self.resources],
            "preconditions": [p.to_contract() for p in self.mounted_on + self.contact_evidence],
        }


def check_side_symmetry(rules: Sequence[TrackRule]) -> None:
    groups = {}
    for rule in rules:
        groups.setdefault(role(rule), []).append(rule)
    pairs = {"LEFT": {"LA": "arm", "LH": "hand"}, "RIGHT": {"RA": "arm", "RH": "hand"}}
    for name, group in groups.items():
        if all(t.when.side is None for t in group):
            continue
        sides = {"LEFT": Counter(), "RIGHT": Counter()}
        for t in group:
            side = t.when.side
            if side not in pairs or t.track not in pairs[side]:
                raise SideAsymmetryError(f"{name}: invalid side/track {side}/{t.track}")
            signature = (pairs[side][t.track], t.access, t.optional, t.when.feature, t.when.phase)
            sides[side][signature] += 1
        if sides["LEFT"] != sides["RIGHT"]:
            raise SideAsymmetryError(f"{name}: unequal side rules {sides}")


def _resources(rules, body):
    groups = {}
    for t in rules:
        groups.setdefault(role(t), {}).setdefault(t.track, []).append(t)
    resources = []
    for name, tracks in groups.items():
        shapes = {(merge_phases(rs), body.kind(track)) for track, rs in tracks.items()}
        if len(shapes) != 1:
            raise TrackConflictError(f"{name}: incompatible resource shapes {shapes}")
        access, kind = shapes.pop()
        resources.append(
            Resource(name, access, not any(t.optional for rs in tracks.values() for t in rs), kind)
        )
    return tuple(resources)


def _hand_evidence(row, resources):
    ev = next((e for e in row.information_evidence if e["kind"] == "F"), None)
    if ev is None:
        return ()
    selector = dict(ev["sensor_requirement"])
    selector.pop("binding")
    if "units" in selector:
        selector["raw_units"] = selector.pop("units")
    selector["profile_id"] = ev["evidence_profile"]
    alternatives = []
    for alt in row.information_alternatives:
        if alt["preferred"] == "F":
            fallback = {
                "profile_id": alt["evidence_profile"],
                "input_kinds": [INFO[s] for s in alt["substitutes"]],
                "validation_status": alt["validation_status"],
            }
            if "validation_record_ref" in alt:
                fallback["validation_record_ref"] = alt["validation_record_ref"]
            alternatives.append(fallback)
    return tuple(
        Predicate("generic/contact_evidence_available@2", freeze([r.role, selector, alternatives]))
        for r in resources
        if r.kind == "END_EFFECTOR" and r.access != Access.OBSERVE
    )


def project_card_semantics(catalog: Catalog, sel: CardSelection, body: BodyProfile) -> CardSemantics:
    if body.ref != catalog.body_profile:
        raise BodyProfileMismatchError(f"{body.ref} != {catalog.body_profile}")
    view = resolve_template(catalog, sel.template)
    rules = selected_rules(view, sel.features)
    if sel.composition not in view.row.realization["composition_options"]:
        raise CompositionError(f"{sel.template}: {sel.composition}")
    check_side_symmetry(rules)
    resources = _resources(rules, body)
    roles = {t.track: role(t) for t in rules}
    mounts = dict.fromkeys(
        (name, roles[parent])
        for track, name in roles.items()
        if (parent := body.resources[track].get("parent_resource_id")) in roles
    )
    contact = freeze({k: view.contact[k] for k in ("regime", "payload")})
    return CardSemantics(
        view.row.temporal_form,
        sel.composition,
        contact,
        resources,
        tuple(Predicate("generic/mounted_on@1", args) for args in mounts),
        _hand_evidence(view.row, resources),
    )


@dataclass(frozen=True, slots=True)
class ToolsetEntry:
    code: str
    kind: str
    templates: tuple[str, ...]
    composition_options: tuple[str, ...]
    s0_mode_classes: tuple[str, ...]


def project_toolset(catalog: Catalog) -> tuple[ToolsetEntry, ...]:
    return tuple(
        ToolsetEntry(
            r.code,
            r.realization["kind"],
            r.realization["capability_templates"],
            r.realization["composition_options"],
            r.realization["s0_mode_classes"],
        )
        for r in catalog.rows
    )
