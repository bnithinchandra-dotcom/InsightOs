import json
from pathlib import Path

from infrastructure.windows.uninstall import load_manifest, owned_paths


def test_installation_manifest_is_supported(tmp_path):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({
        "schema_version": 1,
        "components": [
            {"name": "app", "owned": True, "path": str(tmp_path / "app")},
            {"name": "existing-ollama", "owned": False, "path": str(tmp_path / "ollama")},
        ],
    }), encoding="utf-8")
    manifest = load_manifest(manifest_path)
    paths = owned_paths(manifest)
    assert len(paths) == 1
    assert paths[0].name == "app"
