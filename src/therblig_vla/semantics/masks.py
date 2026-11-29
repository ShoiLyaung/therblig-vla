from dataclasses import dataclass
from enum import StrEnum

from .errors import CatalogError, SideRequiredError
from .model import Access, Catalog, FrozenMap, Side, TrainMask, summarize_tracks
from .variants import InvocationBinding, merge_phases, resolve_template, role, selected_rules


class ActionMask(StrEnum):
    GRANTED_AXES = "GRANTED_AXES"
    GRANTED_AFTER_TAKEOVER = "GRANTED_AFTER_TAKEOVER"
    MASKED = "MASKED"


@dataclass(frozen=True, slots=True)
class TrackAssignment:
    track: str
    role: str
    access: Access
    owner: str
    action_mask: ActionMask
    phases: tuple[tuple[str | None, Access], ...]


@dataclass(frozen=True, slots=True)
class BoundVariant:
    label: FrozenMap
    candidate_mask: TrainMask
    bound_mask: TrainMask
    tracks: tuple[TrackAssignment, ...]


def bind_invocation(catalog: Catalog, binding: InvocationBinding) -> BoundVariant:
    view = resolve_template(catalog, binding.template)
    rules = selected_rules(view, binding.features)
    try:
        side = Side(binding.side) if binding.side is not None else None
    except ValueError as exc:
        raise CatalogError(f"invalid invocation side: {binding.side!r}") from exc
    if side is None and any(t.when.side for t in view.tracks):
        raise SideRequiredError(binding.template)
    bound = tuple(t for t in rules if t.when.side is None or t.when.side == side)
    groups = {}
    for rule in bound:
        groups.setdefault(rule.track, []).append(rule)
    assignments = []
    for track, group in groups.items():
        access = merge_phases(group)
        owner = "S0" if access in (Access.DEPEND, Access.MAINTAINED) else "S1"
        action = {
            Access.DRIVE: ActionMask.GRANTED_AXES,
            Access.TAKEOVER: ActionMask.GRANTED_AFTER_TAKEOVER,
        }.get(access, ActionMask.MASKED)
        assignments.append(
            TrackAssignment(
                track, role(group[0]), access, owner, action, tuple((r.when.phase, r.access) for r in group)
            )
        )
    return BoundVariant(
        view.row.label, summarize_tracks(view.tracks), summarize_tracks(bound), tuple(assignments)
    )
