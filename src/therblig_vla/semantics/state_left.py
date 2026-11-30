"""Project successful role dispositions and retain the catalog conditions they assume."""

from dataclasses import dataclass

from .body import BodyProfile
from .capability import project_card_semantics
from .errors import StateLeftConflictError, StateLeftGapError
from .model import Catalog
from .variants import CardSelection, resolve_template, role, selected_rules


@dataclass(frozen=True, slots=True)
class StateLeftEntry:
    role: str
    disposition: str
    mode_class: str | None
    assumed_when: str

    def to_contract(self):
        row = {"role": self.role, "disposition": self.disposition}
        if self.mode_class is not None:
            row["mode_class"] = self.mode_class
        return row


def project_state_left(catalog: Catalog, sel: CardSelection, body: BodyProfile) -> tuple[StateLeftEntry, ...]:
    sem = project_card_semantics(catalog, sel, body)
    view = resolve_template(catalog, sel.template)
    exits = view.row.state_left
    if view.variant and view.variant.state_left is not None:
        exits = view.variant.state_left
    rules = selected_rules(view, sel.features)
    projected = []
    for resource in sem.resources:
        resolved = set()
        for track in {rule.track for rule in rules if role(rule) == resource.role}:
            entries = [row for row in exits if track in row.get("tracks", ())]
            if not entries:
                raise StateLeftGapError(f"{sel.template}/{resource.role}: no exit for {track}")
            # The catalog explicitly makes this release conditional on there being no maintained exit.
            if any(row["disposition"] == "KEEP_MAINTAINED" for row in entries):
                entries = [row for row in entries if row["when"] != "bound_and_no_maintained_exit"]
            resolved.update((row["disposition"], row.get("mode_class"), row["when"]) for row in entries)
        if len(resolved) != 1:
            raise StateLeftConflictError(f"{sel.template}/{resource.role}: incompatible exits {resolved}")
        projected.append(StateLeftEntry(resource.role, *resolved.pop()))
    return tuple(projected)
