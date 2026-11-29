from .contracts import (
    CONTRACTS_DIR_ENV,
    CONTRACTS_TAG,
    EXPECTED_OPENAPI_VERSION,
    ContractLockMismatchError,
    ContractsError,
    ContractSet,
    ContractsNotFoundError,
    ContractVersionError,
    load_contracts,
    resolve_contracts_dir,
)

__all__ = [
    "CONTRACTS_DIR_ENV",
    "CONTRACTS_TAG",
    "EXPECTED_OPENAPI_VERSION",
    "ContractLock",
    "ContractLockMismatchError",
    "ContractSet",
    "ContractVersionError",
    "ContractsError",
    "ContractsNotFoundError",
    "LockReport",
    "load_contracts",
    "load_lock",
    "resolve_contracts_dir",
    "verify_tree",
]


def __getattr__(name):
    # Delay CLI module import so python -m runs it only once.
    if name in {"ContractLock", "LockReport", "load_lock", "verify_tree"}:
        from . import lock

        return getattr(lock, name)
    raise AttributeError(name)
