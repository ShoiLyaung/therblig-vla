from pathlib import Path


def repo_root() -> Path | None:
    return next(
        (p for p in Path(__file__).resolve().parents if (p / "therbligs/catalog.v0.yaml").is_file()), None
    )
