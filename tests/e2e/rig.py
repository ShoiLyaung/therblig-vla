from pprint import pformat

from policy_harness.api import CoreAPI
from policy_harness.audit import trace
from policy_harness.briefs import BriefScheduler
from policy_harness.contracts.operations import Valid
from policy_harness.contracts.registry import ContractRegistry
from policy_harness.driver import Driver
from policy_harness.executor import Executor
from policy_harness.plan import FixedPlanner
from policy_harness.registry import Registry
from policy_harness.resolver import Resolver
from policy_harness.s1.client import CoreExecutionClient

from therblig_vla.environments import InMemoryS0

from .brief_sink import RecordingBriefSink
from .evaluators import authorize
from .graph import a01_graph
from .transport import RecordingOperations, RecordingTransport
from .world import DirectS0Authority, S0BackedWorld

POLL_NS = 10_000_000


class RecordingS0(InMemoryS0):
    def __init__(self, body, clock, scene):
        super().__init__(body, clock, scene=scene)
        self.activations = []

    def activate(self, eid):
        before = self.maintained_tokens()
        activation = super().activate(eid)
        self.activations.append((eid, before, self.maintained_tokens()))
        return activation


class Rig:
    def __init__(
        self, store, runtime, transport, profile, deployment, case, selections, *, contracts_dir, full, fault
    ):
        self.store, self.runtime, self.s0, self.clock = store, runtime, runtime.s0, runtime.clock
        self.publication, self.selections = runtime.publication, selections
        assert self.publication.validators.contracts.directory.resolve() == contracts_dir.resolve()
        contracts = ContractRegistry.load(contracts_dir)
        self.wire = RecordingTransport(transport, self.publication.validators, fault)
        ops = RecordingOperations(contracts, self.wire)
        self.client = CoreExecutionClient(ops, self.wire, freeze_mutation=store.freeze_mutation)
        registry = Registry(contracts)
        assert registry.refresh(self.client)
        health, listing = self.wire.exchanges
        assert health.request.op == "getHealth"
        assert isinstance(health.decoded, Valid)
        assert health.decoded.value["status"] == "ok"
        assert "core-execution" in health.decoded.value["profiles"]
        assert listing.request.op == "listCapabilities"
        assert isinstance(listing.decoded, Valid)
        published = {c.card["capability_id"]: c.card for c in self.publication.cards}
        discovered = listing.decoded.value
        self.cards = {c["capability_id"]: c for c in discovered}
        assert len(discovered) == len(self.cards)
        assert self.cards == published
        for name, card in published.items():
            assert registry.find(name) == registry.pinned(card["schema_digest"]) == card

        auth = authorize(registry, self.publication, deployment, profile)
        self.graph = a01_graph(case, selections, self.cards, deployment.manifest["namespace"], full=full)
        self.authority = DirectS0Authority(self.s0, profile["body_id"])
        world = S0BackedWorld(profile, self.s0, self.s0.scene, self.clock, selections)
        self.sink = RecordingBriefSink(contracts)
        briefs = BriefScheduler(
            store, contracts, self.sink, self.clock, period_ns=POLL_NS, lease_ns=4 * POLL_NS
        )
        executor = Executor(
            store, Resolver(registry, auth, self.clock), briefs, self.client, world, self.clock
        )
        self.driver = Driver(executor, FixedPlanner({1: self.graph}), self.authority, poll_ns=POLL_NS)
        self.api = CoreAPI(store, contracts=contracts)
        intent = {"target_id": "cup.red", "predicate": "sim/supported@1", "forbidden_targets": ["cup.blue"]}
        self.task = self.api.submit_task("operator", "req-1", intent, body=profile["body_id"]).task_id

    def task_view(self):
        return self.api.query_task("operator", self.task)

    def trace(self):
        return trace(self.store, self.task)

    def diagnostics(self, label):
        events = self.trace()
        reads = [r["data"] for r in events if r["kind"] in ("execution_read", "lookup_read")]
        history = {r["result"]["evidence"]["controller_summary"]["record_id"] for r in reads if "result" in r}
        return pformat(
            {
                "checkpoint": label,
                "clock": self.clock.now(),
                "task": self.task_view(),
                "recent_events": [(r["seq"], r["kind"]) for r in events[-8:]],
                "recent_reads": reads[-2:],
                "s0_evidence": self.authority.body_evidence(self.authority.body_id),
                "s0_tokens": self.s0.maintained_tokens(),
                "s0_history": {ref: self.authority.history(ref) for ref in history},
            }
        )

    def tick(self, label, checkpoint):
        for _ in range(128):
            if checkpoint():
                return True
            if not self.driver.step():
                break
        else:
            if checkpoint():
                return True
            raise AssertionError("core did not become idle: " + self.diagnostics(label))
        self.runtime.step()
        self.clock.advance(POLL_NS)
        return False

    def until(self, label, checkpoint):
        for _ in range(100):
            if self.tick(label, checkpoint):
                return
        if not checkpoint():
            raise AssertionError("checkpoint not reached: " + self.diagnostics(label))
