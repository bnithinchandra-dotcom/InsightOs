import importlib.util
import json
import sys
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "TRAINING_PIPELINE"))
sys.path.insert(0, str(ROOT / "backend"))

from TRAINING_PIPELINE.gate import load_rows, run_gate, validate_config, validate_splits
from TRAINING_PIPELINE.run import encode_record
from app.agent.slim_orchestrator import SlimOrchestratorTurn


@pytest.mark.parametrize("model,counts", [("8b", (1440, 180, 180)), ("4b", (720, 90, 90)), ("0_6b", (1440, 180, 180))])
def test_full_split_counts_and_gate(model, counts):
    rows = [load_rows(BASE / f"DATASETS/{model}/{split}.jsonl") for split in ("train", "validation", "held_out")]
    assert tuple(map(len, rows)) == counts
    result = run_gate(model)
    assert result["passed"] is False
    assert result["errors"] == ["record_approval_or_semantic_resolution_pending", "tokenizer_compatibility_unverified"]


def test_8b_all_runtime_turns_and_dispositions():
    manifest = [json.loads(line) for line in (BASE / "DATASET_TRANSFORMATION_MANIFESTS/8b_turns.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(manifest) == 2175
    record_manifest = [json.loads(line) for line in (BASE / "DATASET_TRANSFORMATION_MANIFESTS/8b_records.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(record_manifest) == 1800
    assert sum(item["assistant_turn_count"] for item in record_manifest) == 2175
    assert all(item["training_eligible"] is False for item in manifest)
    seen = set()
    for split in ("train", "validation", "held_out"):
        for row in load_rows(BASE / f"DATASETS/8b/{split}.jsonl"):
            for index, message in enumerate((m for m in row["messages"] if m["role"] == "assistant"), 1):
                SlimOrchestratorTurn.model_validate(json.loads(message["content"]))
                seen.add((split, row["id"], index))
    assert seen == {(m["split"], m["record_id"], m["assistant_turn_index"]) for m in manifest}


def test_4b_all_ids_answers_and_independent_arithmetic():
    import csv
    import os
    import re
    from decimal import Decimal, ROUND_HALF_UP
    source = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets")) / "4b"
    counts = {"lift": 0, "pearson": 0, "unchanged": 0}
    def rounded(value, displayed):
        precision = len(displayed.partition(".")[2]) if "." in displayed else 0
        return value.quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)
    for split in ("train", "validation", "held_out"):
        originals = [json.loads(line) for line in next(source.glob(f"{split}*.jsonl")).read_text(encoding="utf-8").splitlines()]
        candidates = load_rows(BASE / f"DATASETS/4b/{split}.jsonl")
        for ordinal, (old, new) in enumerate(zip(originals, candidates), 1):
            assert new["id"] == f"qwen3_4b_analytics_v3_1_{split}_{ordinal:04d}"
            assert new["split"] == split
            assert old["messages"][:2] == new["messages"][:2]
            user = old["messages"][1]["content"]
            before = old["messages"][2]["content"]
            after = new["messages"][2]["content"]
            treatment = re.search(r"treatment mean\s*=\s*([\d.]+), control mean\s*=\s*([\d.]+)\s*\(\+?([\d.]+)% relative lift", user, re.I)
            segment = re.search(r"outperforms Segment B on `[^`]+` by \+([\d.]+)% \(Segment A median = ([\d.]+), Segment B median = ([\d.]+)\)", user, re.I)
            pearson = re.search(r"positive skew \(\$\\approx ([\d.]+)\$", before)
            if treatment or segment:
                if treatment:
                    a, b = map(Decimal, treatment.group(1, 2)); shown = treatment.group(3); suffix = "lift"
                else:
                    a, b = map(Decimal, segment.group(2, 3)); shown = segment.group(1); suffix = "higher median"
                expected = rounded((a - b) / b * 100, shown)
                assert f"**+{expected}%** {suffix}" in after
                counts["lift"] += 1
            elif pearson:
                m = re.search(r"mean = ([\d.]+), median = ([\d.]+), std = ([\d.]+), IQR", user)
                assert m
                mean, median, std = map(Decimal, m.groups())
                expected = rounded(3 * (mean - median) / std, pearson.group(1))
                assert f"approximately {expected}" in after and "Pearson's second coefficient" in after and "not third-moment skewness" in after
                counts["pearson"] += 1
            else:
                assert before == after
                counts["unchanged"] += 1
    assert counts == {"lift": 300, "pearson": 150, "unchanged": 450}
    ids = [row["id"] for split in ("train", "validation", "held_out") for row in load_rows(BASE / f"DATASETS/4b/{split}.jsonl")]
    assert len(ids) == len(set(ids)) == 900


def test_06b_all_answers_json_schema_and_candidate_grounding():
    import jsonschema
    schema = json.loads((ROOT / "backend/training/finetuning/visualization/output_schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    count = 0
    for split in ("train", "validation", "held_out"):
        for row in load_rows(BASE / f"DATASETS/0_6b/{split}.jsonl"):
            user = json.loads(row["messages"][1]["content"])
            answer = json.loads(row["messages"][2]["content"])
            assert next(validator.iter_errors(answer), None) is None
            candidates = {c["component_id"]: c for c in user["visualization_candidates"]}
            for component in answer["components"]:
                assert candidates[component["component_id"]]["result_reference"] == component["result_reference"]
            count += 1
    assert count == 1800


def test_invalid_config_and_split_are_rejected():
    config = json.loads((BASE / "TRAINING_CONFIGURATIONS/8b_qlora_v1.json").read_text(encoding="utf-8"))
    config["dataset"]["train"] = "DATASETS/8b/held_out.jsonl"
    assert "train_path_invalid" in validate_config("8b", config)
    row = load_rows(BASE / "DATASETS/4b/train.jsonl")[0]
    assert any("split_mismatch" in error for error in validate_splits({"held_out": [row]}, "4b"))


def test_malformed_record_rejected():
    path = Path(__file__).with_name("bad_record_fixture.jsonl")
    with pytest.raises(ValueError):
        load_rows(path)


def test_all_hashes_match_and_heldout_is_separate():
    import hashlib
    manifest = json.loads((BASE / "FILE_HASH_MANIFEST.json").read_text(encoding="utf-8"))
    for key, expected in manifest["candidate_dataset_hashes"].items():
        model, split = key.split("/")
        assert hashlib.sha256((BASE / f"DATASETS/{model}/{split}.jsonl").read_bytes()).hexdigest() == expected
    for model in ("8b", "4b", "0_6b"):
        config = json.loads((BASE / f"TRAINING_CONFIGURATIONS/{model}_qlora_v1.json").read_text(encoding="utf-8"))
        assert config["dataset"]["train"] != config["dataset"]["held_out"]
        assert config["evaluation_suite"] == f"EVALUATION_PIPELINES/{model}_suite.json"
        suite = json.loads((BASE / config["evaluation_suite"]).read_text(encoding="utf-8"))
        assert suite["source_split"] == "held_out"


def test_chat_template_assistant_only_labels_and_length_gate():
    class StableTokenizer:
        def apply_chat_template(self, messages, tokenize=True, add_generation_prompt=False):
            ids = [101]
            for message in messages:
                ids.extend([1 if message["role"] == "system" else 2 if message["role"] == "user" else 3, *message["content"].encode()])
            return ids
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}, {"role": "assistant", "content": "a"}]
    encoded = encode_record(StableTokenizer(), messages, 100)
    assert encoded["labels"][:5] == [-100] * 5
    assert encoded["labels"][5:] == encoded["input_ids"][5:]
    with pytest.raises(ValueError, match="sequence exceeds"):
        encode_record(StableTokenizer(), messages, 4)
