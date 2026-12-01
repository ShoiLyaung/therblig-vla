import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

from .pins import CONTRACTS_TREE, HARNESS_SHA

PEER_REPORT = pytest.StashKey[str]()


def git(repo, *args):
    result = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


@pytest.fixture(scope="session", autouse=True)
def peer_checkout(repo_root, pytestconfig, peer_module_guard):
    peer = (repo_root.parent / "policy-harness").resolve()
    actual = git(peer, "rev-parse", "HEAD")
    tree = git(peer, "rev-parse", "HEAD:contracts")
    spec = importlib.util.find_spec("policy_harness")
    report = (
        f"therblig-vla HEAD={git(repo_root, 'rev-parse', 'HEAD')}, expected harness HEAD={HARNESS_SHA}, "
        f"actual harness HEAD={actual}, "
        f"describe={git(peer, 'describe', '--tags', '--always')}, "
        f"contracts={tree} ({peer / 'contracts/v1'}), import={spec.origin if spec else None}"
    )
    pytestconfig.stash[PEER_REPORT] = report

    def unavailable(reason):
        message = f"{reason}. {report}"
        if os.environ.get("THERBLIG_VLA_REQUIRE_E2E") == "1":
            pytest.fail(message)
        pytest.skip(message)

    if actual != HARNESS_SHA or tree != CONTRACTS_TREE:
        unavailable("harness-core checkout differs from the pin")
    if spec is None:
        unavailable("harness-core is not installed")
    import policy_harness

    source = (peer / "packages/harness-core/src").resolve()
    if not Path(policy_harness.__file__).resolve().is_relative_to(source):
        unavailable("policy_harness was imported from a different checkout")
    changes = git(
        peer, "status", "--porcelain", "--untracked-files=all", "--", "contracts", "packages/harness-core"
    )
    if changes != "":
        unavailable("local harness-core or contracts differ from the pin")
    for path in (
        peer / "contracts/v1/openapi.yaml",
        repo_root.parent / "docs/design/scenarios/cases/A01.yaml",
    ):
        if not path.is_file():
            unavailable(f"missing {path}")

    return peer


@pytest.fixture(scope="session")
def peer_module_guard(repo_root):
    peer_tests = (repo_root.parent / "policy-harness/tests").resolve()
    yield
    offending = []
    for name, module in sys.modules.copy().items():
        filename = getattr(module, "__file__", None)
        if filename and Path(filename).resolve().is_relative_to(peer_tests):
            offending.append(name)
    assert not offending, f"imported policy-harness test modules: {offending}"


def pytest_generate_tests(metafunc):
    # Parameterize the shared fixture so its session-scoped dependents also change cache keys.
    if "contracts_dir" in metafunc.fixturenames:
        path = (metafunc.config.rootpath.parent / "policy-harness/contracts/v1").resolve()
        metafunc.parametrize("contracts_dir", [path], indirect=True, scope="session", ids=["pinned"])


def pytest_terminal_summary(terminalreporter, config):
    if PEER_REPORT in config.stash:
        terminalreporter.section("harness-core revision")
        terminalreporter.write_line(config.stash[PEER_REPORT])


@pytest.fixture
def clock():
    from policy_harness.runtime import ManualClock, Stamp

    return ManualClock(Stamp(1_100_000_000, "sim.trial-01"))


@pytest.fixture
def s0(body_wire, clock, validators):
    from .rig import RecordingS0
    from .scene import CupScene

    return RecordingS0(body_wire, clock, CupScene(validators.contracts.example("invocation.pick-red-cup")))


@pytest.fixture(params=["in_process", "http"])
def transport(request, runtime, publication):
    from .transport import HttpTransport, InProcessTransport

    if request.param == "http":
        return HttpTransport(*request.getfixturevalue("http_endpoint"))
    return InProcessTransport(runtime, publication)


@pytest.fixture
def make_rig(tmp_path, runtime, transport, body_wire, deployment, scenarios_dir, repo_root, peer_checkout):
    from contextlib import closing

    from policy_harness.runtime import IdSource
    from policy_harness.store import Store

    from therblig_vla._yaml import load_strict

    from .rig import Rig

    def read(path):
        return load_strict(path.read_text(), source=str(path))

    case = read(scenarios_dir / "A01.yaml")
    simo = read(repo_root / "tests/golden/simo_bindings.yaml")
    selections = {p["id"]: simo["A01." + p["id"]] for p in case["phases"]}
    with closing(Store.open(tmp_path / "core.sqlite", IdSource(1))) as store:

        def make(*, full=False, fault=None):
            return Rig(
                store,
                runtime,
                transport,
                body_wire,
                deployment,
                case,
                selections,
                contracts_dir=peer_checkout / "contracts/v1",
                full=full,
                fault=fault,
            )

        yield make
