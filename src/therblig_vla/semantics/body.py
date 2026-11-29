from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .model import FrozenMap, freeze


@dataclass(frozen=True, slots=True)
class BodyProfile:
    ref: str
    resources: FrozenMap
    s0_profiles: tuple[FrozenMap, ...]
    compatible_combinations: tuple[FrozenMap, ...]

    def kind(self, track: str) -> str:
        return self.resources[track]["kind"]


def parse_body_profile(m: Mapping[str, Any]) -> BodyProfile:
    resources = {r["resource_id"]: r for r in m["resources"]}
    if len(resources) != len(m["resources"]):
        raise ValueError("duplicate body resource_id")
    return BodyProfile(
        f"{m['body_id']}@{m['profile_revision']}",
        freeze(resources),
        freeze(m["s0_profiles"]),
        freeze(m["compatible_combinations"]),
    )
