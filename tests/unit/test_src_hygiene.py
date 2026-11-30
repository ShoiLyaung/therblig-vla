import inspect
import re

from therblig_vla.protocol.cards import assemble_card


def test_no_example_policy_literals(repo_root):
    patterns = (
        r"grace\.[a-z_]+@\d",
        r"(acquire-object|move-payload|open-drawer|assemble-goal)\.",
        r'\["index"\]',
        r"policy\.local",
        r'"simulation"',
    )
    for path in (repo_root / "src").rglob("*.py"):
        for pattern in patterns:
            assert not re.search(pattern, path.read_text()), (path, pattern)


def test_explicit_deployment():
    assert inspect.signature(assemble_card).parameters["dep"].default is inspect.Parameter.empty
