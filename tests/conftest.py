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
def contracts_dir(repo_root):
    from therblig_vla.protocol import CONTRACTS_DIR_ENV, ContractsNotFoundError, resolve_contracts_dir

    try:
        return resolve_contracts_dir()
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
