import pytest

from therblig_vla.protocol.canonical import card_digest, jcs_bytes, sha256_digest


@pytest.mark.parametrize(
    ("value", "encoded"),
    [
        (-0.0, b"0"),
        (5e-324, b"5e-324"),
        (1.7976931348623157e308, b"1.7976931348623157e+308"),
        (1e-6, b"0.000001"),
        (1e23, b"1e+23"),
        (333333333.33333329, b"333333333.3333333"),
    ],
)
def test_rfc8785_appendix_b(value, encoded):
    assert jcs_bytes(value) == encoded


def test_node_ordering_and_numbers(node_digest):
    vector = {"\ue000": 1e-7, "🌍": [-0.0, 1e20, 1e21], "é": "è"}
    assert sha256_digest(vector) == node_digest(vector)


def test_pinned_example_digests(validators):
    cards = list((validators.contracts.directory / "examples").glob("capability.*.json"))
    assert len(cards) == 4
    for path in cards:
        card = validators.contracts.example(path.stem)
        assert card_digest(card) == card["schema_digest"]
