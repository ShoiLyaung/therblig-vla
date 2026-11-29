import pytest

from therblig_vla._yaml import StrictYamlError, load_strict


@pytest.mark.parametrize(
    ("text", "line", "column"),
    [
        ("a: 1\na: 2", 2, 1),
        ("a:\n  x: 1\n  x: 2", 3, 3),
        ("{x: 1, x: 2}", 1, 8),
        ("1: x", 1, 1),
        ("x: {<<: {y: z}}", 1, 5),
        ("a\n---\nb", 2, 1),
        ("x: &x [*x]", 1, 4),
        pytest.param("""!<json> '{"x":0,"x":1}'""", 1, 1, id="explicit-json-tag"),
        pytest.param("!!map []", 1, 1, id="map-tag-on-sequence"),
        pytest.param("!!map foo", 1, 1, id="map-tag-on-scalar"),
        pytest.param("!!seq abc", 1, 1, id="sequence-tag-on-scalar"),
        pytest.param("{!!str [x]: 4}", 1, 2, id="string-tag-on-sequence-key"),
    ],
)
def test_invalid(text, line, column):
    with pytest.raises(StrictYamlError, match="fixture") as err:
        load_strict(text, source="fixture")
    assert (err.value.line, err.value.column) == (line, column)


def test_scalars_and_aliases():
    obj = load_strict(
        "on: &items [off, yes, 2026-01-01, 1:20, .nan, .inf, true, false, null, 1e2]\nb: *items",
        source="fixture",
    )
    assert obj["on"] == ["off", "yes", "2026-01-01", "1:20", ".nan", ".inf", True, False, None, 100.0]
    assert obj["b"] == obj["on"]
    assert obj["b"] is not obj["on"]
