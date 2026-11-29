import argparse
import json
import subprocess
from pathlib import Path

from therblig_vla._yaml import load_strict
from therblig_vla.protocol.lock import digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]

    def git(*params):
        return subprocess.check_output(["git", "-C", root.parent / "policy-harness", *params])

    commit = git("rev-parse", "--verify", f"refs/tags/{args.tag}^{{commit}}").decode().strip()
    tree = f"{commit}:contracts/v1"
    paths = git("ls-tree", "-rz", "--name-only", tree).decode().split("\0")[:-1]
    blobs = {path: git("show", f"{tree}/{path}") for path in sorted(paths)}
    version = load_strict(blobs["openapi.yaml"].decode(), source=tree)["info"]["version"]
    lock = dict(
        tag=args.tag,
        commit=commit,
        openapi_info_version=version,
        files={k: digest(v) for k, v in blobs.items()},
    )
    text = json.dumps(lock, indent=2) + "\n"
    if args.dry_run:
        print(text, end="")
    else:
        (root / "src/therblig_vla/protocol/contracts_v1.lock.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
