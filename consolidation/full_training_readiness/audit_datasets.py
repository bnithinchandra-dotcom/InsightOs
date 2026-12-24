"""Independent full-split audit; no training or model download."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
SOURCE = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets"))
sys.path.insert(0, str(ROOT / "backend"))
from app.agent.slim_orchestrator import SlimOrchestratorTurn

SPLITS = ("train", "validation", "held_out")
MODEL_DIRS = {"8b": "8b", "4b": "4b", "0_6b": "0.6b"}


def read(path):
    rows = []
    with path.open(encoding="utf-8") as f:
        for line_number, line in enumerate(f, 1):
            if not line.strip():
                raise ValueError(f"Blank line: {path}:{line_number}")
            rows.append(json.loads(line))
    return rows


def source_file(model, split):
    found = list((SOURCE / MODEL_DIRS[model]).glob(f"{split}*.jsonl"))
    if len(found) != 1:
        raise ValueError(f"Missing or ambiguous source: {model}/{split}")
    return found[0]


def canon(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def prompt(row):
    return "\n".join(m["content"] for m in row["messages"] if m["role"] == "user")


def normalized_prompt(value):
    value = value.casefold()
    value = re.sub(r"[0-9a-f]{16,}|\b\d+(?:\.\d+)?\b", "#", value)
    return re.sub(r"\s+", " ", value).strip()


def audit():
    schema = json.loads((ROOT / "backend/training/finetuning/visualization/output_schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    inventory, reports, split_reports = [], {}, {}
    for model in MODEL_DIRS:
        counts, issues, seen_ids = Counter(), Counter(), set()
        prompt_splits, exact_splits, normalized_splits, group_splits = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
        duplicate_prompts_within = Counter()
        duplicate_exact_within = Counter()
        duplicate_normalized_within = Counter()
        length_chars = []
        for split in SPLITS:
            src = read(source_file(model, split))
            candidate_path = BASE / f"DATASETS/{model}/{split}.jsonl"
            cand = read(candidate_path)
            if len(src) != len(cand):
                raise ValueError(f"Count mismatch: {model}/{split}")
            counts[split] = len(src)
            prompt_counter = Counter()
            exact_counter = Counter()
            normalized_counter = Counter()
            for ordinal, (before, after) in enumerate(zip(src, cand), 1):
                if not isinstance(before, dict) or not isinstance(after, dict):
                    issues["record_not_object"] += 1
                    continue
                messages = after.get("messages")
                if not isinstance(messages, list) or not messages or not all(isinstance(m, dict) and isinstance(m.get("content"), str) and m["content"] for m in messages):
                    issues["invalid_messages"] += 1
                    continue
                if [m["role"] for m in messages] != [m["role"] for m in before["messages"]]:
                    issues["role_sequence_changed"] += 1
                if [m for m in messages if m["role"] != "assistant"] != [m for m in before["messages"] if m["role"] != "assistant"]:
                    issues["non_assistant_changed"] += 1
                if model == "8b":
                    rid = after.get("id")
                    if rid != before.get("id"):
                        issues["id_changed"] += 1
                    for m in messages:
                        if m["role"] != "assistant":
                            continue
                        try:
                            SlimOrchestratorTurn.model_validate(json.loads(m["content"]))
                            counts["runtime_valid_turns"] += 1
                        except Exception:
                            issues["runtime_invalid_turn"] += 1
                    group = after.get("scenario_group")
                elif model == "4b":
                    rid = after.get("id")
                    expected = f"qwen3_4b_analytics_v3_1_{split}_{ordinal:04d}"
                    if rid != expected or after.get("split") != split:
                        issues["id_or_split_mismatch"] += 1
                    group = None
                else:
                    rid = after.get("metadata", {}).get("record_id")
                    if rid != before.get("metadata", {}).get("record_id") or after.get("metadata", {}).get("split") != split:
                        issues["id_or_split_mismatch"] += 1
                    group = after.get("metadata", {}).get("family_id")
                    try:
                        answer = json.loads(next(m["content"] for m in messages if m["role"] == "assistant"))
                        for error in validator.iter_errors(answer):
                            issues["output_schema_invalid"] += 1
                            break
                        user = json.loads(next(m["content"] for m in messages if m["role"] == "user"))
                        candidate_map = {c["component_id"]: c for c in user.get("visualization_candidates", [])}
                        for component in answer.get("components", []):
                            selected = candidate_map.get(component.get("component_id"))
                            if selected is None or selected.get("result_reference") != component.get("result_reference"):
                                issues["ungrounded_component"] += 1
                                continue
                            actual_spec = component.get("specification", {})
                            original_spec = selected.get("specification", {})
                            if {k: v for k, v in actual_spec.items() if k != "layout"} != {k: v for k, v in original_spec.items() if k != "layout"} or {k: v for k, v in actual_spec.get("layout", {}).items() if k != "title"} != {k: v for k, v in original_spec.get("layout", {}).items() if k != "title"}:
                                issues["candidate_spec_changed_beyond_title"] += 1
                        layout = answer.get("layout", [])
                        for left_index, left in enumerate(layout):
                            if left.get("chart_index", -1) >= len(answer.get("components", [])):
                                issues["layout_index_invalid"] += 1
                            for right in layout[left_index + 1:]:
                                if left["x"] < right["x"] + right["width"] and right["x"] < left["x"] + left["width"] and left["y"] < right["y"] + right["height"] and right["y"] < left["y"] + left["height"]:
                                    issues["layout_overlap"] += 1
                    except Exception:
                        issues["output_parse_or_grounding_error"] += 1
                if not rid or rid in seen_ids:
                    issues["duplicate_or_missing_id"] += 1
                seen_ids.add(rid)
                user_prompt = prompt(after)
                prompt_counter[user_prompt] += 1
                exact_counter[canon(after)] += 1
                normalized_counter[normalized_prompt(user_prompt)] += 1
                prompt_splits[user_prompt].add(split)
                normalized_splits[normalized_prompt(user_prompt)].add(split)
                exact_splits[canon(after)].add(split)
                if group:
                    group_splits[group].add(split)
                length_chars.append(sum(len(m["content"]) for m in messages))
            duplicate_prompts_within[split] = sum(n - 1 for n in prompt_counter.values() if n > 1)
            duplicate_exact_within[split] = sum(n - 1 for n in exact_counter.values() if n > 1)
            duplicate_normalized_within[split] = sum(n - 1 for n in normalized_counter.values() if n > 1)
        split_issue = {"cross_split_exact_duplicate_keys": sum(len(s) > 1 for s in exact_splits.values()), "cross_split_prompt_keys": sum(len(s) > 1 for s in prompt_splits.values()), "cross_split_normalized_prompt_keys": sum(len(s) > 1 for s in normalized_splits.values()), "cross_split_group_keys": sum(len(s) > 1 for s in group_splits.values()), "within_split_duplicate_prompts": dict(duplicate_prompts_within), "within_split_exact_duplicates": dict(duplicate_exact_within), "within_split_normalized_prompt_duplicates": dict(duplicate_normalized_within), "near_duplicate_method": "lowercase, replace numeric tokens and long hex IDs, collapse whitespace; heuristic only"}
        split_reports[model] = split_issue
        reports[model] = {"split_counts": {s: counts[s] for s in SPLITS}, "total_records": sum(counts[s] for s in SPLITS), "runtime_valid_turns": counts.get("runtime_valid_turns", 0), "issues": dict(issues), "max_conversation_chars": max(length_chars), "split_integrity": split_issue, "token_count_status": "unverified: pinned tokenizer unavailable locally"}
        inventory.append({"dataset_name": MODEL_DIRS[model], "model_assignment": {"8b": "Qwen3 8B Orchestrator", "4b": "Qwen3 4B Analytics", "0_6b": "Qwen3 0.6B Presentation"}[model], "records": reports[model]["total_records"], "train": counts["train"], "validation": counts["validation"], "held_out": counts["held_out"], "format": "JSONL chat messages", "required_fields": "messages; model-specific ID/metadata", "missing_fields": "source-native ID" if model == "4b" else "", "duplicate_ids": issues.get("duplicate_or_missing_id", 0), "split_leakage_keys": split_issue["cross_split_prompt_keys"] + split_issue["cross_split_group_keys"], "schema_mismatches": sum(issues.values()), "provenance_limitation": "45 source fixtures missing" if model == "4b" else "synthetic candidate provenance; runtime backend proof absent" if model == "0_6b" else "backend execution evidence/arguments absent", "configuration_compatibility": "blocked pending pinned tokenizer and hardware verification"})
    with (BASE / "DATASET_INVENTORY.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(inventory[0])); writer.writeheader(); writer.writerows(inventory)
    for model, values in reports.items():
        (BASE / f"DATASET_VALIDATION_REPORTS/{model}.json").write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
        (BASE / f"SPLIT_INTEGRITY_REPORTS/{model}.json").write_text(json.dumps(split_reports[model], indent=2) + "\n", encoding="utf-8")
    return reports


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
