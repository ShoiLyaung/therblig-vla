"""Simulation-only descriptors for the six A01 monitoring clauses."""

from policy_harness.authorization import DeploymentAuthorization
from policy_harness.canonical import sha256_digest

KINDS = (
    "target_identity",
    "motion_envelope",
    "posture_balance",
    "contact_force_envelope",
    "people_workspace",
    "progress_duration",
)


def authorize(registry, publication, deployment, body):
    registered = set()
    for name in KINDS:
        kind = f"generic/{name}@1"
        artifact = {"scope": "simulation-only", "kind_id": kind, "revision": "1"}
        descriptor = {
            "protocol_version": "1.0.0",
            "kind_id": kind,
            "owner": "a01.simulation",
            "argument_schema_ref": "monitoring-clause-kinds.schema.json#/$defs/" + name,
            "evaluator_ref": {"revision": "simulation-only.1", "digest": sha256_digest(artifact)},
            "composition_operator": "CONJUNCTION",
            "evaluator_layers": ["RULE"],
            "maximum_level": "SOFT_HOLD",
            "approval_requirements": [],
            "failure_dispositions": ["UNSUPPORTED", "REJECTED", "LOST", "GRACE_EXPIRED"],
        }
        registry.register_kind(descriptor, artifact)
        registered.add(kind)

    needs = [need for slots in deployment.bindings.values() for need in slots.values()]
    auth = DeploymentAuthorization(
        frozenset(
            (body["body_id"], body["profile_revision"], item.card["schema_digest"])
            for item in publication.cards
        ),
        frozenset(n["kind_id"] for n in needs),
        frozenset(
            b["value"]
            for n in needs
            for b in n["argument_bindings"]
            if b["source"] == "CONSTANT" and b["argument"].endswith("policy_ref")
        ),
    )
    emitted = [n for item in publication.cards for n in item.card["monitoring_requirements"]["needs"]]
    assert {n["kind_id"] for n in emitted} == registered == auth.clause_kinds
    assert {b["source"] for n in emitted for b in n["argument_bindings"]} <= {
        "PARAM",
        "CONSTANT",
        "TARGET",
        "FORBIDDEN_TARGETS",
    }
    return auth
