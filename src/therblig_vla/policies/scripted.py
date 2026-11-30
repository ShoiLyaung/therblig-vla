"""Offline policy stub. Zero targets mark a simulated action, with no hardware interpretation."""

from collections.abc import Mapping

from ..environments.port import ActionChunk
from .base import BasePolicy, Completion, PolicyContext, PolicySession, grounded_object_id


class _Session:
    def __init__(self, ctx: PolicyContext):
        self.ctx = ctx
        self.sent = False

    def step(self, observation: Mapping) -> ActionChunk | Completion:
        ctx = self.ctx
        leases = [r for r in ctx.leases if r["access"] in ("DRIVE", "TAKEOVER")]
        if leases and not self.sent:
            targets = tuple(
                (axis, 0.0)
                for r in leases
                if r["resource_id"] in ctx.writable_tracks
                for axis in ctx.resource_axes[r["resource_id"]]
            )
            self.sent = True
            if targets:
                return ActionChunk(
                    ctx.execution_id,
                    leases[0]["controller_epoch"],
                    1,
                    tuple((r["resource_id"], r["generation"]) for r in leases),
                    targets,
                )
        # Local completion does not constitute an independent observation of a task effect.
        effects = tuple(
            {"predicate": e["predicate"], "value": "UNKNOWN", "evidence_refs": []}
            for e in ctx.card["semantics"]["effects"]
        )
        object_id = grounded_object_id(ctx.card, ctx.params)
        outputs = {"entity_id": object_id} if object_id is not None else {}
        return Completion(outputs, effects)


class ScriptedPolicy(BasePolicy):
    policy_id = "therblig.scripted"
    templates = frozenset(
        {
            "locate_candidates",
            "move_unloaded",
            "acquire_object",
            "move_payload",
            "stage_for_next_use",
            "release_to_support",
        }
    )
    modalities = frozenset({"controller_state"})
    action_representation = "scripted_axis_targets"
    trained_here = False

    def __init__(self, version: str):
        self.version = version

    def start(self, ctx: PolicyContext) -> PolicySession:
        if ctx.template not in self.templates or ctx.card["policy_version"] != self.version:
            raise ValueError("policy descriptor differs from pinned card")
        return _Session(ctx)
