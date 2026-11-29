from dataclasses import dataclass

from .errors import FeatureChoiceError, TrackConflictError, UnknownFeatureError
from .model import Access, Catalog, Composition, FrozenMap, Row, Side, TrackRule, Variant

DEFAULT_ROLES = {
    "LA": "arm",
    "RA": "arm",
    "LH": "hand",
    "RH": "hand",
    "W": "waist",
    "L": "support",
    "E": "camera",
}


@dataclass(frozen=True, slots=True)
class TemplateView:
    row: Row
    variant: Variant | None
    tracks: tuple[TrackRule, ...]
    contact: FrozenMap
    preset: frozenset[str]


@dataclass(frozen=True, slots=True)
class CardSelection:
    template: str
    composition: Composition
    features: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class InvocationBinding:
    template: str
    side: Side | None = None
    features: frozenset[str] = frozenset()


def row_view(row, template=None):
    variant = next((v for v in row.template_variants if v.template == template), None)
    return TemplateView(
        row,
        variant,
        variant.tracks if variant and variant.tracks else row.tracks,
        variant.contact if variant else row.contact,
        frozenset(variant.features if variant else ()),
    )


def resolve_template(catalog: Catalog, template: str) -> TemplateView:
    return row_view(catalog.row_for_template(template), template)


def known_features(view):
    return view.preset.union(
        (t.when.feature for t in view.tracks if t.when.feature), *(view.row.required_feature_choices)
    )


def selected_rules(view, features):
    enabled = view.preset | features
    unknown = enabled - known_features(view)
    if unknown:
        raise UnknownFeatureError(str(sorted(unknown)))
    for group in view.row.required_feature_choices:
        if len(enabled.intersection(group)) != 1:
            raise FeatureChoiceError(f"select exactly one of {group}")
    return tuple(t for t in view.tracks if not t.when.feature or t.when.feature in enabled)


def role(rule):
    return rule.role or DEFAULT_ROLES[rule.track]


def merge_phases(rules):
    if len(rules) == 1:
        return rules[0].access
    if len(rules) == 2 and {(t.when.phase, t.access) for t in rules} == {
        ("handoff", Access.TAKEOVER),
        ("post_handoff", Access.DRIVE),
    }:
        return Access.TAKEOVER
    raise TrackConflictError(f"incompatible phase rules: {rules}")
