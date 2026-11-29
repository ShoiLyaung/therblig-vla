from dataclasses import dataclass

from .body import BodyProfile
from .capability import project_card_semantics
from .errors import BodyProfileMismatchError, CompositionError
from .model import Access, Catalog, Composition
from .variants import CardSelection, row_view, selected_rules


@dataclass(frozen=True, slots=True)
class MonitoringNeed:
    slot: str
    kind_id: str
    required: bool
    bind: str
    policies_required: bool


@dataclass(frozen=True, slots=True)
class MonitoringProjection:
    mode: str
    needs: tuple[MonitoringNeed, ...]


def project_monitoring(catalog: Catalog, sel: CardSelection, body: BodyProfile) -> MonitoringProjection:
    # Non-callable stages are addressed by row code and have no capability card.
    stage = next(
        (r for r in catalog.rows if not r.realization["capability_templates"] and r.code == sel.template),
        None,
    )
    if stage:
        if catalog.body_profile != body.ref:
            raise BodyProfileMismatchError(body.ref)
        if sel.composition != Composition.ATOMIC:
            raise CompositionError(f"{stage.code}: non-callable stages require ATOMIC composition")
        row = stage
        rules = selected_rules(row_view(row), sel.features)
        observe_only = bool(rules) and all(r.access == Access.OBSERVE for r in rules)
    else:
        card = project_card_semantics(catalog, sel, body)
        row = catalog.row_for_template(sel.template)
        observe_only = bool(card.resources) and all(r.access == Access.OBSERVE for r in card.resources)
    monitoring = row.monitoring
    mode = monitoring["mode"]
    if mode in ("PARENT", "BASELINE") or sel.composition == Composition.EXPANDABLE:
        return MonitoringProjection(mode, ())
    overrides = {
        o["kind_id"]: o["bind"]
        for o in monitoring.get("variant_overrides", ())
        if o["variant"] == sel.template
    }
    needs = []
    for t in monitoring["templates"]:
        kind = t["kind_id"]
        required = t["required"] and not observe_only
        needs.append(
            MonitoringNeed(
                kind.split("/")[1].split("@")[0], kind, required, overrides.get(kind, t["bind"]), required
            )
        )
    return MonitoringProjection(mode, tuple(needs))
