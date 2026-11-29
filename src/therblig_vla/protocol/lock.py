import argparse
import hashlib
import json
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from .contracts import ContractLockMismatchError, resolve_contracts_dir


def digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


@dataclass(frozen=True, slots=True)
class ContractLock:
    tag: str
    commit: str
    openapi_info_version: str
    files: tuple[tuple[str, str], ...]

    def check(self, path: str, data: bytes) -> None:
        if dict(self.files).get(path) != digest(data):
            raise ContractLockMismatchError(f"contract lock mismatch: {path}")


@dataclass(frozen=True, slots=True)
class LockReport:
    missing: tuple[str, ...]
    extra: tuple[str, ...]
    changed: tuple[str, ...]


def load_lock() -> ContractLock:
    raw = json.loads(files(__package__).joinpath("contracts_v1.lock.json").read_bytes())
    return ContractLock(**(raw | {"files": tuple(raw["files"].items())}))


def verify_tree(contracts_dir: Path, lock: ContractLock) -> LockReport:
    found = {p.relative_to(contracts_dir).as_posix(): p for p in contracts_dir.rglob("*") if p.is_file()}
    expected = dict(lock.files)
    changed = sorted(
        k for k in found.keys() & expected.keys() if digest(found[k].read_bytes()) != expected[k]
    )
    return LockReport(
        tuple(sorted(expected.keys() - found.keys())),
        tuple(sorted(found.keys() - expected.keys())),
        tuple(changed),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", required=True, action="store_true")
    parser.parse_args()
    lock = load_lock()
    report = verify_tree(resolve_contracts_dir(), lock)
    if any((report.changed, report.extra, report.missing)):
        raise SystemExit(str(report))
    print(f"OK {len(lock.files)} files @ {lock.tag}")


if __name__ == "__main__":
    main()
