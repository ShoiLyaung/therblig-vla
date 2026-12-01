from policy_harness.context import Context


class S0BackedWorld:
    def __init__(self, profile, s0, scene, clock, selections):
        self.profile, self.s0, self.scene, self.clock = profile, s0, scene, clock
        assert {selection["side"] for selection in selections.values()} == {"RIGHT"}
        resources = {row["resource_id"]: row for row in profile["resources"]}
        self.roles = {"hand": "RH", "arm": resources["RH"]["parent_resource_id"]}
        for role, kind in (("camera", "SENSOR"), ("support", "SUPPORT"), ("waist", "TORSO")):
            (rid,) = (rid for rid, row in resources.items() if row["kind"] == kind)
            self.roles[role] = rid

    def context(self, body, task, revision, intent):
        now = self.clock.now()
        proofs = {
            p: self.scene.measurement(p, intent, now)
            for p in (
                "generic/identified@1",
                "generic/reachable@1",
                "generic/retention_valid@1",
                "simulation/empty_hand@1",
            )
        }
        return Context(
            self.profile,
            self.s0.evidence(body_id=body),
            self.roles,
            self.scene.entity_refs(now),
            dict(self.s0.maintained_tokens()),
            proofs,
            tuple(p.id for p in proofs.values()),
        )

    def measure(self, task, revision, predicate, params):
        return self.scene.measurement(predicate, params, self.clock.now())


class DirectS0Authority:
    def __init__(self, s0, body_id):
        self.s0, self.body_id = s0, body_id

    def history(self, record_ref):
        return self.s0.controller_record(record_ref)

    def body_evidence(self, body_id):
        return self.s0.evidence(body_id=body_id) if body_id == self.body_id else None
