import hashlib
import json
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1]
FILES = {
    "8b": "Qwen3_8B_Orchestrator_Training.ipynb",
    "4b": "Qwen3_4B_Analytics_Training.ipynb",
    "0_6b": "Qwen3_0_6B_Presentation_Training.ipynb",
}


@pytest.mark.parametrize("model", FILES)
def test_actual_package_preflight(model):
    book = json.loads((BASE / "05_kaggle" / FILES[model]).read_text(encoding="utf-8"))
    source = "".join(book["cells"][10]["source"])
    namespace = {"DATA_ROOT": BASE / "05_kaggle/packages" / model / "phase2_dataset", "json": json, "hashlib": hashlib}
    exec(compile(source, FILES[model] + ":cell10", "exec"), namespace)
    assert len(namespace["register"]) == sum(map(len, namespace["rows"].values()))


def test_reordered_manifest_detected():
    model = "4b"
    tmp_path = BASE / "04_validation/fixtures/reordered_4b"
    tmp_path.mkdir(parents=True, exist_ok=True)
    package = BASE / "05_kaggle/packages" / model / "phase2_dataset"
    for path in package.iterdir():
        (tmp_path / path.name).write_bytes(path.read_bytes())
    manifest = (tmp_path / "record_register.jsonl").read_text(encoding="utf-8").splitlines()
    manifest[0], manifest[1] = manifest[1], manifest[0]
    (tmp_path / "record_register.jsonl").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    book = json.loads((BASE / "05_kaggle" / FILES[model]).read_text(encoding="utf-8"))
    with pytest.raises(AssertionError, match="manifest order changed"):
        exec(compile("".join(book["cells"][10]["source"]), "preflight", "exec"), {"DATA_ROOT": tmp_path, "json": json, "hashlib": hashlib})


def test_altered_record_detected():
    model = "0_6b"
    tmp_path = BASE / "04_validation/fixtures/altered_0_6b"
    tmp_path.mkdir(parents=True, exist_ok=True)
    package = BASE / "05_kaggle/packages" / model / "phase2_dataset"
    for path in package.iterdir():
        (tmp_path / path.name).write_bytes(path.read_bytes())
    path = tmp_path / "train.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace("workflow_id", "workflow_id_changed", 1)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    book = json.loads((BASE / "05_kaggle" / FILES[model]).read_text(encoding="utf-8"))
    with pytest.raises(AssertionError, match="altered record"):
        exec(compile("".join(book["cells"][10]["source"]), "preflight", "exec"), {"DATA_ROOT": tmp_path, "json": json, "hashlib": hashlib})


@pytest.mark.parametrize("model", FILES)
def test_notebook_code_syntax_and_no_training_authorization(model):
    import ast
    book = json.loads((BASE / "05_kaggle" / FILES[model]).read_text(encoding="utf-8"))
    for cell in book["cells"]:
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))
    config = json.loads((BASE / "05_kaggle/packages" / model / "phase2_dataset/training_config.json").read_text(encoding="utf-8"))
    assert config["training_authorized"] is False
    code_cells = ["".join(cell["source"]) for cell in book["cells"] if cell["cell_type"] == "code"]
    combined = "\n".join(code_cells)
    assert "RUN_SMOKE_STEP = False" in combined
    assert "RUN_FULL_TRAINING = False" in combined
    assert "SMOKE_STEP_AUTHORIZED = False" in combined
    assert "FULL_TRAINING_AUTHORIZED = False" in combined
    assert combined.index("if not accepted or not CONFIG['training_authorized']") < combined.index("FastLanguageModel.from_pretrained")
