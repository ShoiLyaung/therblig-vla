import shutil
import subprocess

import pytest

from therblig_vla.protocol import (
    CONTRACTS_DIR_ENV,
    CONTRACTS_TAG,
    EXPECTED_OPENAPI_VERSION,
    ContractLockMismatchError,
    ContractsError,
    ContractsNotFoundError,
    ContractVersionError,
    load_contracts,
    load_lock,
    resolve_contracts_dir,
    verify_tree,
)


def test_tree(contracts_dir):
    lock = load_lock()
    assert (lock.tag, lock.openapi_info_version, len(lock.files)) == (
        CONTRACTS_TAG,
        EXPECTED_OPENAPI_VERSION,
        49,
    )
    report = verify_tree(contracts_dir, lock)
    assert (report.missing, report.extra, report.changed) == ((), (), ())
    contracts = load_contracts(contracts_dir)
    assert contracts.schema("capability")["$id"] == "capability.schema.json"
    assert contracts.example("capability.acquire-object")["capability_id"] == "tvla.acquire_object"


def test_tag(contracts_dir):
    if not shutil.which("git") or not (contracts_dir.parents[1] / ".git").exists():
        pytest.skip("tag checkout unavailable")
    commit = subprocess.check_output(
        ["git", "-C", contracts_dir, "rev-parse", CONTRACTS_TAG + "^{commit}"], text=True
    )
    assert commit.strip() == load_lock().commit


def test_tree_differences(contracts_dir, tmp_path, monkeypatch):
    copied = tmp_path / "v1"
    shutil.copytree(contracts_dir, copied)
    monkeypatch.setenv(CONTRACTS_DIR_ENV, str(copied))
    cs = load_contracts()
    (copied / "examples/.gitkeep").unlink()
    (copied / "extra").touch()
    (copied / "schemas/common.schema.json").write_text("{}")
    report = verify_tree(copied, load_lock())
    assert (report.missing, report.extra, report.changed) == (
        ("examples/.gitkeep",),
        ("extra",),
        ("schemas/common.schema.json",),
    )
    with pytest.raises(ContractLockMismatchError, match="common"):
        cs.schema("common")
    (copied / "openapi.yaml").write_text("info: {version: wrong}")
    with pytest.raises(ContractVersionError, match="wrong"):
        load_contracts(verify=False)
    (copied / "openapi.yaml").write_bytes(b"\xff")
    with pytest.raises(ContractLockMismatchError, match=r"openapi\.yaml"):
        load_contracts()
    with pytest.raises(ContractsNotFoundError, match=r"missing-example\.json"):
        cs.example("missing-example")
    for text in ("info: [", "[]"):
        (copied / "openapi.yaml").write_text(text)
        with pytest.raises(ContractsError, match=r"openapi\.yaml"):
            load_contracts(verify=False)
    (copied / "openapi.yaml").write_text("info: []")
    with pytest.raises(ContractVersionError, match="expected"):
        load_contracts(verify=False)
    (copied / "openapi.yaml").unlink()
    with pytest.raises(ContractsNotFoundError, match=r"openapi\.yaml"):
        load_contracts()


def test_missing_override(tmp_path):
    env = {CONTRACTS_DIR_ENV: str(tmp_path / "missing")}
    with pytest.raises(ContractsNotFoundError, match=CONTRACTS_DIR_ENV):
        resolve_contracts_dir(environ=env)
    assert resolve_contracts_dir(tmp_path, environ=env) == tmp_path
    with pytest.raises(ContractsNotFoundError, match=CONTRACTS_DIR_ENV):
        resolve_contracts_dir(environ={CONTRACTS_DIR_ENV: ""})
