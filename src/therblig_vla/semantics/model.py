from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .errors import UnknownCodeError, UnknownTemplateError


class Access(StrEnum):
    DRIVE = "DRIVE"
    TAKEOVER = "TAKEOVER"
    OBSERVE = "OBSERVE"
    DEPEND = "DEPEND"
    MAINTAINED = "MAINTAINED"


class Side(StrEnum):
    LEFT = "LEFT"
    RIGHT = "RIGHT"


class Composition(StrEnum):
    ATOMIC = "ATOMIC"
    PROVIDER_COMPOSITE = "PROVIDER_COMPOSITE"
    EXPANDABLE = "EXPANDABLE"


@dataclass(frozen=True, slots=True)
class FrozenMap(Mapping[str, Any]):
    pairs: tuple[tuple[str, Any], ...]

    def __getitem__(self, key):
        for name, value in self.pairs:
            if key == name:
                return value
        raise KeyError(key)

    def __iter__(self):
        return (name for name, _ in self.pairs)

    def __len__(self):
        return len(self.pairs)


def freeze(value):
    if isinstance(value, Mapping):
        return FrozenMap(tuple((k, freeze(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(freeze(v) for v in value)
    return value


def thaw(value):
    if isinstance(value, Mapping):
        return {k: thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [thaw(v) for v in value]
    return value


@dataclass(frozen=True, slots=True)
class Guard:
    side: Side | None = None
    phase: str | None = None
    feature: str | None = None


@dataclass(frozen=True, slots=True)
class TrackRule:
    track: str
    access: Access
    optional: bool
    when: Guard
    role: str | None = None


@dataclass(frozen=True, slots=True)
class TrainMask:
    active: tuple[str, ...]
    maintained: tuple[str, ...]
    observed: tuple[str, ...]


def summarize_tracks(tracks: Sequence[TrackRule]) -> TrainMask:
    def pick(*accesses):
        return tuple(dict.fromkeys(t.track for t in tracks if t.access in accesses))

    return TrainMask(
        pick(Access.DRIVE, Access.TAKEOVER), pick(Access.DEPEND, Access.MAINTAINED), pick(Access.OBSERVE)
    )


@dataclass(frozen=True, slots=True)
class Variant:
    template: str
    compose_codes: tuple[str, ...]
    contact: FrozenMap
    tracks: tuple[TrackRule, ...] | None = None
    state_left: tuple[FrozenMap, ...] | None = None
    features: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Row:
    code: str
    name: FrozenMap
    source: FrozenMap
    temporal_form: str
    temporal_variants: tuple[str, ...]
    layers: FrozenMap
    information: tuple[str, ...]
    information_optional: tuple[str, ...]
    tracks: tuple[TrackRule, ...]
    contact: FrozenMap
    realization: FrozenMap
    label: FrozenMap
    train_mask: TrainMask
    state_left: tuple[FrozenMap, ...]
    monitoring: FrozenMap
    information_evidence: tuple[FrozenMap, ...] = ()
    information_alternatives: tuple[FrozenMap, ...] = ()
    required_feature_choices: tuple[tuple[str, ...], ...] = ()
    template_variants: tuple[Variant, ...] = ()


@dataclass(frozen=True, slots=True)
class Catalog:
    catalog_revision: str
    body_profile: str
    global_modes: FrozenMap
    rows: tuple[Row, ...]

    def row(self, code: str) -> Row:
        for row in self.rows:
            if row.code == code:
                return row
        raise UnknownCodeError(code)

    def row_for_template(self, t: str) -> Row:
        for row in self.rows:
            if t in row.realization["capability_templates"]:
                return row
        raise UnknownTemplateError(t)
