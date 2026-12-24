from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def load_manifest(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
        raise ValueError("Unsupported installation manifest.")
    return manifest


def owned_paths(manifest: dict) -> list[Path]:
    result = []
    for component in manifest.get("components", []):
        if not isinstance(component, dict) or component.get("owned") is not True:
            continue
        raw = component.get("path")
        if not isinstance(raw, str) or not raw:
            continue
        result.append(Path(raw).resolve())
    return result


def remove_owned_paths(manifest: dict, *, complete: bool) -> list[Path]:
    removed = []
    for component in manifest.get("components", []):
        if not isinstance(component, dict) or component.get("owned") is not True:
            continue
        category = component.get("category", "application")
        if not complete and category != "application":
            continue
        raw = component.get("path")
        if not isinstance(raw, str) or not raw:
            continue
        path = Path(raw).resolve()
        if path.exists():
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            removed.append(path)
    return removed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--complete", action="store_true")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if args.complete and not args.confirm:
        raise SystemExit("Complete uninstall requires --confirm.")
    manifest = load_manifest(Path(args.manifest))
    remove_owned_paths(manifest, complete=args.complete)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
