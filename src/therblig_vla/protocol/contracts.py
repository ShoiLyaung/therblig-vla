import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from therblig_vla._paths import repo_root
from therblig_vla._yaml import StrictYamlError, load_strict

if TYPE_CHECKING:
    from .lock import ContractLock

EXPECTED_OPENAPI_VERSION = "1.0.0-alpha"
CONTRACTS_TAG = "contracts-v1.0-alpha"
CONTRACTS_DIR_ENV = "THERBLIG_VLA_CONTRACTS_DIR"


class ContractsError(ValueError):
    pass


class ContractsNotFoundError(ContractsError):
    pass


class ContractVersionError(ContractsError):
    pass


class ContractLockMismatchError(ContractsError):
    pass


def resolve_contracts_dir(explicit: Path | None = None, *, environ: Mapping[str, str] = os.environ) -> Path:
    if explicit is not None:
        directory = Path(explicit)
    elif CONTRACTS_DIR_ENV in environ:
        directory = Path(environ[CONTRACTS_DIR_ENV])
        if not environ[CONTRACTS_DIR_ENV]:
            raise ContractsNotFoundError(f"{CONTRACTS_DIR_ENV} is empty")
    else:
        root = repo_root()
        if root is None:
            raise ContractsNotFoundError(f"source tree unavailable; set {CONTRACTS_DIR_ENV}")
        directory = root.parent / "policy-harness/contracts/v1"
    if not directory.is_dir():
        raise ContractsNotFoundError(f"{directory} absent; set {CONTRACTS_DIR_ENV}")
    return directory.resolve()


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise ContractsNotFoundError(str(path)) from exc
    except OSError as exc:
        raise ContractsError(f"cannot read {path}: {exc}") from exc


@dataclass(frozen=True, slots=True)
class ContractSet:
    directory: Path
    openapi_version: str
    lock: "ContractLock | None"

    def _json(self, folder, name, suffix):
        if not name or Path(name).name != name:
            raise ContractsError(f"invalid contract name {name!r}")
        path = f"{folder}/{name}{suffix}"
        data = _read_bytes(self.directory / path)
        if self.lock is not None:
            self.lock.check(path, data)
        try:
            document = json.loads(data)
        except ValueError as exc:
            raise ContractsError(f"invalid JSON in {path}: {exc}") from exc
        if not isinstance(document, Mapping):
            raise ContractsError(f"expected JSON object in {path}")
        return document

    def schema(self, name: str) -> Mapping[str, Any]:
        return self._json("schemas", name, ".schema.json")

    def example(self, name: str) -> Mapping[str, Any]:
        return self._json("examples", name, ".json")


def load_contracts(contracts_dir: Path | None = None, *, verify: bool = True) -> ContractSet:
    from .lock import load_lock

    directory = resolve_contracts_dir(contracts_dir)
    path = directory / "openapi.yaml"
    lock = load_lock() if verify else None
    data = _read_bytes(path)
    if lock is not None:
        lock.check("openapi.yaml", data)
    try:
        spec = load_strict(data.decode("utf-8"), source=str(path))
    except (StrictYamlError, UnicodeDecodeError) as exc:
        raise ContractsError(f"invalid {path}: {exc}") from exc
    if not isinstance(spec, Mapping):
        raise ContractsError(f"expected mapping in {path}")
    info = spec.get("info")
    version = info.get("version") if isinstance(info, Mapping) else None
    if version != EXPECTED_OPENAPI_VERSION:
        raise ContractVersionError(f"expected {EXPECTED_OPENAPI_VERSION}, got {version!r}")
    return ContractSet(directory, version, lock)
