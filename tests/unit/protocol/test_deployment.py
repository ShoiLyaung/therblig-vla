import shutil

import pytest

from therblig_vla.protocol.deployment import load_deployment


@pytest.mark.parametrize(
    ("file", "old", "new", "error"),
    [
        ("manifest", "namespace:", "unexpected:", "embedded schema"),
        ("manifest", "namespace:", "namespace: first\nnamespace:", "duplicate key"),
        ("templates", "revision: '1'", "revision: '2'", "revision mismatch"),
        ("monitoring-binding", "source:", "other:", "embedded schema"),
    ],
)
def test_reject_bad_deployment(deployment, tmp_path, file, old, new, error):
    directory = tmp_path / "deployment"
    shutil.copytree(deployment.root, directory)
    path = directory / (file + ".yaml")
    original = path.read_text()
    assert old in original
    path.write_text(original.replace(old, new, 1))
    with pytest.raises(ValueError, match=error):
        load_deployment(directory)


@pytest.mark.parametrize("kind", ["public-example-transcription", "provider-authored-simulation"])
def test_only_peer_sources_accept_adapted(deployment, tmp_path, kind):
    import yaml

    directory = tmp_path / "deployment"
    shutil.copytree(deployment.root, directory)
    path = directory / "templates.yaml"
    doc = yaml.safe_load(path.read_text())
    field = doc["templates"]["acquire_object"]["fields"]["description"]
    field["source"].update(kind=kind, adapted={"/": "Changed"})
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    with pytest.raises(ValueError, match="embedded schema"):
        load_deployment(directory)
