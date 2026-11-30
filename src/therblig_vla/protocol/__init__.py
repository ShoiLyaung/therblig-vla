from .canonical import card_digest, jcs_bytes, sha256_digest
from .cards import AssembledCard, CardAssemblyError, Publication, assemble_card, publish_cards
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
from .deployment import Deployment, load_deployment
from .validation import ContractViolation, Validators, WireJsonError, parse_wire_json

__all__ = [
    "CONTRACTS_DIR_ENV",
    "CONTRACTS_TAG",
    "EXPECTED_OPENAPI_VERSION",
    "AssembledCard",
    "CardAssemblyError",
    "ContractLock",
    "ContractLockMismatchError",
    "ContractSet",
    "ContractVersionError",
    "ContractViolation",
    "ContractsError",
    "ContractsNotFoundError",
    "Deployment",
    "LockReport",
    "Publication",
    "Validators",
    "WireJsonError",
    "assemble_card",
    "card_digest",
    "jcs_bytes",
    "load_contracts",
    "load_deployment",
    "load_lock",
    "parse_wire_json",
    "publish_cards",
    "resolve_contracts_dir",
    "sha256_digest",
    "verify_tree",
]


def __getattr__(name):
    # Delay CLI module import so python -m runs it only once.
    if name in {"ContractLock", "LockReport", "load_lock", "verify_tree"}:
        from . import lock

        return getattr(lock, name)
    raise AttributeError(name)
