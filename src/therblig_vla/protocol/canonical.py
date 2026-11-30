"""RFC 8785 projections shared by publication and the admission ledger."""

from collections.abc import Mapping
from hashlib import sha256

import rfc8785


def jcs_bytes(value: object) -> bytes:
    return rfc8785.dumps(value)


def sha256_digest(value: object) -> str:
    return "sha256:" + sha256(jcs_bytes(value)).hexdigest()


def card_digest(card: Mapping) -> str:
    return sha256_digest({key: value for key, value in card.items() if key != "schema_digest"})
