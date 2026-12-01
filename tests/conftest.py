import os
from pathlib import Path

import pytest
import yaml


@pytest.fixture(scope="session")
def repo_root():
    return Path(__file__).resolve().parents[1]


def _scenarios_dir(root):
    return root.parent / "docs/design/scenarios/cases"


@pytest.fixture(scope="session")
def umbrella_root(repo_root):
    root = repo_root.parent
    if not _scenarios_dir(repo_root).is_dir():
        pytest.skip(f"umbrella scenarios absent under {root}")
    return root


@pytest.fixture(scope="session")
def contracts_dir(request):
    from therblig_vla.protocol import CONTRACTS_DIR_ENV, ContractsNotFoundError, resolve_contracts_dir

    try:
        return resolve_contracts_dir(getattr(request, "param", None))
    except ContractsNotFoundError as exc:
        if CONTRACTS_DIR_ENV in os.environ:
            raise
        pytest.skip(str(exc))


@pytest.fixture(scope="session")
def catalog(repo_root):
    from therblig_vla.semantics.loader import load_catalog

    return load_catalog(repo_root / "therbligs/catalog.v0.yaml")


@pytest.fixture(scope="session")
def scenarios_dir(repo_root, umbrella_root):
    return _scenarios_dir(repo_root)


def pytest_generate_tests(metafunc):
    if "phase_case" not in metafunc.fixturenames:
        return
    cases = _scenarios_dir(metafunc.config.rootpath)
    params = []
    for path in sorted(cases.glob("*.yaml")):
        case = yaml.safe_load(path.read_bytes())
        if "simo" not in case:
            params.append(
                pytest.param(None, id=path.stem, marks=pytest.mark.skip(reason=f"{path.stem}: no simo table"))
            )
            continue
        phases = {p["id"]: p["capability"] for p in case["phases"]}
        for slot in case["simo"]:
            key = f"{path.stem}.{slot['phase']}"
            params.append(pytest.param((key, phases[slot["phase"]], slot["lanes"]), id=key))
    metafunc.parametrize(
        "phase_case",
        params or [pytest.param(None, marks=pytest.mark.skip(reason="umbrella scenarios absent"))],
    )


@pytest.fixture(scope="session")
def validators(contracts_dir):
    from therblig_vla.protocol import load_contracts
    from therblig_vla.protocol.validation import Validators

    return Validators.from_contracts(load_contracts(contracts_dir))


@pytest.fixture(scope="session")
def body_wire(validators):
    return validators.contracts.example("body-profile.g1-inspire")


@pytest.fixture(scope="session")
def card_body(body_wire):
    from therblig_vla.semantics import parse_body_profile

    return parse_body_profile(body_wire)


@pytest.fixture(scope="session")
def deployment():
    from therblig_vla.protocol.deployment import load_deployment

    return load_deployment()


@pytest.fixture(scope="session")
def publication(catalog, card_body, deployment, validators, policies):
    from therblig_vla.protocol.cards import publish_cards

    return publish_cards(catalog, card_body, deployment, validators, policies)


@pytest.fixture(scope="session")
def node_digest(repo_root):
    import json
    import shutil
    import subprocess

    node = shutil.which("node")
    script = repo_root.parent / "policy-harness/tests/contract/digest.cjs"
    if not node or not script.is_file():
        reason = "Node.js or policy-harness/tests/contract/digest.cjs unavailable"
        if os.getenv("THERBLIG_VLA_REQUIRE_NODE") == "1":
            pytest.fail(reason)
        pytest.skip(reason)

    def digest(value):
        return subprocess.check_output([node, script], input=json.dumps(value), text=True).strip()

    return digest


@pytest.fixture(scope="session")
def policies(deployment):
    from therblig_vla.policies import PolicyRegistry, ScriptedPolicy

    registry = PolicyRegistry()
    registry.register(ScriptedPolicy(deployment.manifest["policy_version"]))
    return registry


@pytest.fixture
def clock():
    from therblig_vla.environments import ManualClock, Stamp

    return ManualClock(Stamp(1_100_000_000, "sim.trial-01"))


@pytest.fixture
def s0(body_wire, clock):
    from therblig_vla.environments import InMemoryS0

    return InMemoryS0(body_wire, clock)


@pytest.fixture
def runtime(publication, s0, policies, clock, tmp_path):
    from therblig_vla.runtime import IdSource, Runtime, SqliteLedger

    ledger = SqliteLedger.open(tmp_path / "ledger.sqlite")
    try:
        yield Runtime(publication, s0, policies, clock, ledger, ids=IdSource(1))
    finally:
        ledger.close()


@pytest.fixture
def invocation_factory(repo_root, catalog, publication, clock):
    from therblig_vla._yaml import load_strict
    from therblig_vla.environments.clock import to_wire
    from therblig_vla.semantics import InvocationBinding, bind_invocation

    path = repo_root / "tests/golden/simo_bindings.yaml"
    bindings = load_strict(path.read_text(), source=str(path))
    cards = {a.selection.template: a.card for a in publication.cards}

    def invocation(phase="acquire", *, identity=None, token=None):
        binding = bindings["A01." + phase]
        template = binding["template"]
        iv = publication.validators.contracts.example("invocation.pick-red-cup")
        card = cards[template]
        iv["invocation_id"] = "inv." + (identity or phase)
        iv["idempotency_key"] = "create." + (identity or phase)
        iv["plan_node_id"] = phase
        iv["capability_ref"] = {k: card[k] for k in iv["capability_ref"]}
        iv["issued_at"] = to_wire(clock.now())
        iv["timeout"] = {k: card["limits"][k] for k in ("start_within_ms", "max_runtime_ms")}
        iv["start_deadline"] = {
            **iv["issued_at"],
            "t": clock.now().t + iv["timeout"]["start_within_ms"] * 1_000_000,
        }
        iv["safety"]["profile_id"] = card["limits"]["safety_profiles"][0]
        if "destination_id" in card["semantics"]["grounding"]["target_params"]:
            iv["params"]["destination_id"] = "shelf"
            iv["targets"].append({**iv["targets"][0], "entity_id": "shelf", "attributes": {"class": "shelf"}})
        bound = bind_invocation(
            catalog, InvocationBinding(template, binding["side"], frozenset(binding["features"]))
        )
        iv["bindings"] = [
            {"role": t.role, "resource_id": t.track, "access": t.access.value} for t in bound.tracks
        ]
        if token is not None:
            iv["handoff_refs"] = [token]
        return iv

    return invocation


@pytest.fixture
def validated_dispatch(runtime, publication):
    from therblig_vla.api import dispatch
    from therblig_vla.protocol import jcs_bytes, parse_wire_json

    def call(method, path, *, query=(), headers=None, body=None):
        raw = body if body is None or isinstance(body, bytes) else jcs_bytes(body)
        reply = dispatch(runtime, publication, method, path, query, headers or {}, raw)
        op = {
            "/v1/health": "getHealth",
            "/v1/capabilities": "listCapabilities",
            "/v1/executions": "createExecution",
        }.get(path)
        if op is None:
            if path.startswith("/v1/invocations/"):
                op = "lookupInvocation"
            else:
                op = "cancelExecution" if path.endswith("/cancel") else "getExecution"
        document = parse_wire_json(reply.body)
        publication.validators.validate_reply(op, reply.status, reply.media_type, document)
        return reply, document

    return call


@pytest.fixture
def http_endpoint(runtime, publication):
    from threading import Thread
    from wsgiref.simple_server import make_server

    from therblig_vla.api.wsgi import RawTargetRequestHandler, make_wsgi_app

    credential = "loopback-test-token"
    app = make_wsgi_app(runtime, publication, credential=credential)
    with make_server("127.0.0.1", 0, app, handler_class=RawTargetRequestHandler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", credential
        finally:
            server.shutdown()
            thread.join(timeout=RawTargetRequestHandler.timeout + 1)
            assert not thread.is_alive(), "loopback WSGI thread did not stop"
