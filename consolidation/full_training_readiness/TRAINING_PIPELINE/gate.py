"""Fail-closed pre-training acceptance gate."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))
EXPECTED = {"8b": ("Qwen/Qwen3-8B", "orchestrator"), "4b": ("Qwen/Qwen3-4B", "analytics"), "0_6b": ("Qwen/Qwen3-0.6B", "presentation")}


def load_rows(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    rows = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                raise ValueError(f"blank row {path}:{number}")
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("messages"), list):
                raise ValueError(f"malformed record {path}:{number}")
            roles = [m.get("role") for m in row["messages"] if isinstance(m, dict)]
            if len(roles) != len(row["messages"]) or "user" not in roles or "assistant" not in roles or any(not isinstance(m.get("content"), str) or not m["content"] for m in row["messages"]):
                raise ValueError(f"invalid conversation {path}:{number}")
            rows.append(row)
    if not rows:
        raise ValueError(f"empty split {path}")
    return rows


def validate_config(model, config):
    errors = []
    if model not in EXPECTED or (config.get("model_id"), config.get("role")) != EXPECTED.get(model):
        errors.append("model_assignment_invalid")
    if not re.fullmatch(r"[0-9a-f]{40}", str(config.get("revision", ""))):
        errors.append("model_revision_unpinned")
    if config.get("training_authorized") is not False:
        errors.append("configuration_must_not_authorize_training")
    if config.get("held_out_policy") != "final evaluation only; never train or select hyperparameters":
        errors.append("held_out_policy_invalid")
    if config.get("assistant_completion_only_loss") is not True or config.get("truncation") != "reject":
        errors.append("loss_or_truncation_policy_invalid")
    for name in ("max_sequence_length", "batch_size", "gradient_accumulation_steps", "lora_rank"):
        if type(config.get(name)) is not int or config[name] <= 0:
            errors.append(f"{name}_invalid")
    for split in ("train", "validation", "held_out"):
        relative = config.get("dataset", {}).get(split)
        if relative != f"DATASETS/{model}/{split}.jsonl":
            errors.append(f"{split}_path_invalid")
    return errors


def validate_splits(rows_by_split, model):
    errors = []
    seen_ids, seen_prompts, seen_groups = {}, {}, {}
    for split, rows in rows_by_split.items():
        for index, row in enumerate(rows, 1):
            rid = row.get("id") if model != "0_6b" else row.get("metadata", {}).get("record_id")
            if not rid:
                errors.append(f"{split}:{index}:id_missing")
            elif rid in seen_ids:
                errors.append(f"{split}:{index}:duplicate_id")
            seen_ids[rid] = split
            prompt = "\n".join(m["content"] for m in row["messages"] if m["role"] == "user")
            if prompt in seen_prompts and seen_prompts[prompt] != split:
                errors.append(f"{split}:{index}:prompt_leakage")
            seen_prompts[prompt] = split
            group = row.get("scenario_group") if model == "8b" else row.get("metadata", {}).get("family_id") if model == "0_6b" else None
            if group and group in seen_groups and seen_groups[group] != split:
                errors.append(f"{split}:{index}:group_leakage")
            if group:
                seen_groups[group] = split
            if model == "4b" and row.get("split") != split:
                errors.append(f"{split}:{index}:split_mismatch")
            if model == "0_6b" and row.get("metadata", {}).get("split") != split:
                errors.append(f"{split}:{index}:split_mismatch")
    return errors


def run_gate(model, *, tokenizer=None, require_approval=True):
    config_path = BASE / f"TRAINING_CONFIGURATIONS/{model}_qlora_v1.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    errors = validate_config(model, config)
    rows_by_split = {split: load_rows(BASE / config["dataset"][split]) for split in ("train", "validation", "held_out")}
    errors.extend(validate_splits(rows_by_split, model))
    hashes_path = BASE / "FILE_HASH_MANIFEST.json"
    if not hashes_path.is_file():
        errors.append("hash_manifest_missing")
    else:
        expected_hashes = json.loads(hashes_path.read_text(encoding="utf-8")).get("candidate_dataset_hashes", {})
        for split in ("train", "validation", "held_out"):
            path = BASE / config["dataset"][split]
            expected = expected_hashes.get(f"{model}/{split}")
            if not expected or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                errors.append(f"{split}_hash_mismatch")
    if model == "8b":
        from app.agent.slim_orchestrator import SlimOrchestratorTurn
        for split, rows in rows_by_split.items():
            for index, row in enumerate(rows, 1):
                for message in row["messages"]:
                    if message["role"] == "assistant":
                        try:
                            SlimOrchestratorTurn.model_validate(json.loads(message["content"]))
                        except Exception:
                            errors.append(f"{split}:{index}:runtime_schema_invalid")
    elif model == "0_6b":
        import jsonschema
        schema = json.loads((ROOT / "backend/training/finetuning/visualization/output_schema.json").read_text(encoding="utf-8"))
        validator = jsonschema.Draft202012Validator(schema)
        for split, rows in rows_by_split.items():
            for index, row in enumerate(rows, 1):
                for message in row["messages"]:
                    if message["role"] == "assistant":
                        try:
                            answer = json.loads(message["content"])
                            if next(validator.iter_errors(answer), None) is not None:
                                errors.append(f"{split}:{index}:presentation_schema_invalid")
                        except (ValueError, TypeError):
                            errors.append(f"{split}:{index}:presentation_schema_invalid")
    expected_counts = {"8b": (1440, 180, 180), "4b": (720, 90, 90), "0_6b": (1440, 180, 180)}[model]
    if tuple(len(rows_by_split[s]) for s in ("train", "validation", "held_out")) != expected_counts:
        errors.append("split_count_mismatch")
    if require_approval:
        manifest_path = BASE / f"DATASET_TRANSFORMATION_MANIFESTS/{model}_{'turns' if model == '8b' else 'records'}.jsonl"
        manifest = [json.loads(line) for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if any(item.get("training_eligible") is not True for item in manifest):
            errors.append("record_approval_or_semantic_resolution_pending")
    if tokenizer is None:
        errors.append("tokenizer_compatibility_unverified")
    else:
        if tokenizer.pad_token_id is None or not hasattr(tokenizer, "apply_chat_template"):
            errors.append("tokenizer_chat_template_invalid")
        else:
            max_length = config["max_sequence_length"]
            for split, rows in rows_by_split.items():
                for index, row in enumerate(rows, 1):
                    ids = tokenizer.apply_chat_template(row["messages"], tokenize=True, add_generation_prompt=False)
                    if not isinstance(ids, list) or not ids:
                        errors.append(f"{split}:{index}:tokenization_failed")
                    elif len(ids) > max_length:
                        errors.append(f"{split}:{index}:sequence_too_long:{len(ids)}")
    return {"model": model, "passed": not errors, "errors": errors, "split_counts": {split: len(rows) for split, rows in rows_by_split.items()}, "tokenizer_checked": tokenizer is not None}
