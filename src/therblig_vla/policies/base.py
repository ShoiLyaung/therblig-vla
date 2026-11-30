from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from ..environments.port import ActionChunk


def grounded_object_id(card: Mapping, params: Mapping) -> str | None:
    """Resolve a retention predicate's object, or the deployment's leading grounded operand."""
    semantics = card["semantics"]
    names = semantics["grounding"]["target_params"]
    for predicate in semantics["preconditions"]:
        if predicate["id"] == "generic/retention_valid@1":
            match predicate["args"]:
                case [str(selector)] if selector.startswith("$.") and selector[2:] in names:
                    return params.get(selector[2:])
                case _:
                    return None
    return params.get(names[0]) if names else None


@dataclass(frozen=True, slots=True)
class PolicyContext:
    execution_id: str
    template: str
    card: Mapping
    params: Mapping
    leases: tuple[Mapping, ...]
    writable_tracks: frozenset[str]
    resource_axes: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class Completion:
    outputs: Mapping
    effects_reported: tuple[Mapping, ...]


class PolicySession(Protocol):
    def step(self, observation: Mapping) -> ActionChunk | Completion: ...


class BasePolicy(ABC):
    policy_id: str
    version: str
    templates: frozenset[str]
    modalities: frozenset[str]
    action_representation: str
    trained_here: bool

    @abstractmethod
    def start(self, ctx: PolicyContext) -> PolicySession: ...
