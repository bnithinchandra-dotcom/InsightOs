"""Deterministic, non-training preparation of all supplied records."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
SOURCE = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets"))
PHASE1 = ROOT / "consolidation/remediation_phase_1"
PHASE12 = ROOT / "consolidation/remediation_phase_1_2"
sys.path.insert(0, str(ROOT / "backend"))

from app.agent.slim_orchestrator import SlimOrchestratorTurn

SPLITS = ("train", "validation", "held_out")
NAMES = {"8b": "Qwen3 8B Orchestrator", "4b": "Qwen3 4B Analytics Specialist", "0.6b": "Qwen3 0.6B Presentation Specialist"}


def read(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    result = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise ValueError(f"{path}:{number}: blank line")
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{number}: object required")
        result.append(value)
    return result


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def source_path(model, split):
    matches = list((SOURCE / model).glob(f"{split}*.jsonl"))
    if len(matches) != 1:
        raise ValueError(f"Expected one {model}/{split} source, got {len(matches)}")
    return matches[0]


def assistant_outputs(row):
    return [m for m in row["messages"] if m.get("role") == "assistant"]


def valid_messages(row):
    messages = row.get("messages")
    return isinstance(messages, list) and len(messages) >= 3 and messages[0].get("role") == "system" and any(m.get("role") == "user" for m in messages) and any(m.get("role") == "assistant" for m in messages) and all(isinstance(m.get("content"), str) and m["content"] for m in messages)


def runtime_turn(envelope):
    execution = envelope.get("execution_state", {})
    clarification = envelope.get("clarification", {})
    steps = envelope.get("ordered_steps", [])
    status = execution.get("status")
    questions = clarification.get("questions") or []
    if status == "refused_out_of_scope":
        decision, questions = "abstain", []
    elif clarification.get("needed") and questions:
        decision = "clarify"
    else:
        decision = "continue"
        questions = []
    plan = []
    for step in steps:
        if isinstance(step, dict):
            dep = step.get("depends_on") or []
            plan.append(f"Step {step.get('step_id')} [{step.get('specialist')}], depends on {dep}: {step.get('action')}")
    response = envelope.get("user_response", "")
    if status == "queued":
        objective = envelope.get("objective", "the requested workflow")
        response = f"The supplied scenario describes {objective} as pending, but I cannot confirm backend acceptance or completion without a trusted job status or result."
    return {"decision": decision, "intent": envelope.get("intent", ""), "plan": plan[:8], "tool_calls": [], "handoff_request": None, "response": response, "clarification_questions": questions}


def prepare_8b():
    corrected = {(split, row["id"]): row for split in SPLITS for row in read(PHASE1 / f"8b_remediation/corrected_{split}.jsonl")}
    with (PHASE12 / "8b_record_resolution/RECORD_DISPOSITION_REGISTER.csv").open(encoding="utf-8", newline="") as f:
        dispositions = {(r["split"], r["record_id"], int(r["assistant_turn_index"])): r for r in csv.DictReader(f)}
    manifest, record_manifest, reports = [], [], Counter()
    for split in SPLITS:
        output = []
        for row in read(source_path("8b", split)):
            new = {**row, "messages": []}
            turn_index = 0
            for message in row["messages"]:
                if message["role"] != "assistant":
                    new["messages"].append(message)
                    continue
                turn_index += 1
                original = json.loads(message["content"])
                prior = corrected.get((split, row["id"]))
                if prior:
                    previous_assistants = assistant_outputs(prior)
                    converted = json.loads(previous_assistants[turn_index - 1]["content"])
                    transformation = "phase_1_runtime_conversion"
                else:
                    converted = runtime_turn(original)
                    transformation = "runtime_candidate_pending_semantic_resolution"
                SlimOrchestratorTurn.model_validate(converted)
                new["messages"].append({**message, "content": json.dumps(converted, ensure_ascii=False, separators=(",", ":"))})
                disposition = dispositions[(split, row["id"], turn_index)]["disposition"]
                manifest.append({"split": split, "record_id": row["id"], "assistant_turn_index": turn_index, "original_sha256": digest(original), "candidate_sha256": digest(converted), "transformation": transformation, "disposition": disposition, "training_eligible": False, "original_response_when_reworded": original.get("user_response") if original.get("execution_state", {}).get("status") == "queued" else None, "semantic_gap": "Original specialist target and step dependency remain prose plan only; no executable tool/handoff" if disposition == "requires_tool_arguments" else "Backend queue/result evidence absent; response reworded without asserting acceptance" if disposition == "requires_backend_evidence" else "Parent conversation context requires review" if disposition == "safe_turn_extractable" else "Source approval pending"})
                reports[disposition] += 1
            assert valid_messages(new)
            turn_rows = [m for m in manifest if m["split"] == split and m["record_id"] == row["id"]]
            record_manifest.append({"split": split, "record_id": row["id"], "original_sha256": digest(row), "candidate_sha256": digest(new), "assistant_turn_count": turn_index, "turn_dispositions": [m["disposition"] for m in turn_rows], "training_eligible": False, "reason": "Source approval and executable workflow resolution pending"})
            output.append(new)
        write(BASE / f"DATASETS/8b/{split}.jsonl", output)
    assert len(manifest) == len(dispositions) == 2175
    write(BASE / "DATASET_TRANSFORMATION_MANIFESTS/8b_turns.jsonl", manifest)
    write(BASE / "DATASET_TRANSFORMATION_MANIFESTS/8b_records.jsonl", record_manifest)
    return {"original_records": 1800, "candidate_records": 1800, "assistant_turns": len(manifest), "dispositions": dict(reports), "runtime_schema_valid_turns": len(manifest), "training_eligible_records": 0}


def prepare_4b():
    review_path = next((SOURCE / "4b").glob("review_manifest*.json"))
    review = json.loads(review_path.read_text(encoding="utf-8"))
    references = {split: [r for r in review["records"] if r["split"] == split] for split in SPLITS}
    correction_register = {}
    with (PHASE1 / "4b_remediation/correction_register.csv").open(encoding="utf-8", newline="") as f:
        correction_register = {(r["split"], r["record_id"]): r for r in csv.DictReader(f)}
    manifest, counts, seen = [], Counter(), set()
    for split in SPLITS:
        originals = read(source_path("4b", split))
        corrected = read(PHASE1 / f"4b_remediation/corrected_{split}.jsonl")
        refs = references[split]
        if len(originals) != len(corrected) or len(refs) != len(originals):
            raise ValueError(f"4B {split} count mismatch")
        output = []
        for ordinal, ref in enumerate(refs, 1):
            record_id = ref["record_id"]
            if record_id != f"qwen3_4b_analytics_v3_1_{split}_{ordinal:04d}" or record_id in seen:
                raise ValueError(f"4B ID binding mismatch: {record_id}")
            seen.add(record_id)
            original, corrected_row = originals[ordinal - 1], corrected[ordinal - 1]
            if not valid_messages(original) or not valid_messages(corrected_row):
                raise ValueError(record_id)
            for a, b in zip(original["messages"], corrected_row["messages"]):
                if a["role"] != "assistant" and a != b:
                    raise ValueError(f"Prompt changed: {record_id}")
            changed = digest(original) != digest(corrected_row)
            has_correction = (split, record_id) in correction_register
            if changed != has_correction:
                raise ValueError(f"Correction mismatch: {record_id}")
            new = {"id": record_id, "split": split, **corrected_row}
            output.append(new)
            status = "corrected" if changed else "unchanged"
            counts[status] += 1
            manifest.append({"split": split, "record_id": record_id, "source_ordinal": ordinal, "id_origin": "review manifest order; source row has no native ID", "source_sha256": digest(original), "corrected_sha256": digest(new), "status": status, "correction_type": correction_register.get((split, record_id), {}).get("correction_type", ""), "original_assistant_answer": assistant_outputs(original)[0]["content"] if changed else "", "training_eligible": False, "reason": "Source fixture provenance and governance pending"})
        write(BASE / f"DATASETS/4b/{split}.jsonl", output)
    write(BASE / "DATASET_TRANSFORMATION_MANIFESTS/4b_records.jsonl", manifest)
    return {"original_records": len(manifest), "candidate_records": len(manifest), "corrected": counts["corrected"], "unchanged": counts["unchanged"], "training_eligible_records": 0}


def prepare_06b():
    manifest, counts, ids = [], Counter(), set()
    for split in SPLITS:
        output = []
        for row in read(source_path("0.6b", split)):
            if not valid_messages(row):
                raise ValueError(f"Malformed 0.6B record: {split}")
            metadata = row.get("metadata", {})
            record_id = metadata.get("record_id")
            if not record_id or record_id in ids or metadata.get("split") != split:
                raise ValueError(f"0.6B ID or split mismatch: {record_id}")
            ids.add(record_id)
            prompt = json.loads(next(m["content"] for m in row["messages"] if m["role"] == "user"))
            answer = json.loads(next(m["content"] for m in row["messages"] if m["role"] == "assistant"))
            if answer.get("contract_name") != "insightos.dashboard_visualization_plan" or answer.get("contract_version") != 1:
                raise ValueError(f"0.6B contract mismatch: {record_id}")
            candidates = {c["component_id"]: c for c in prompt.get("visualization_candidates", [])}
            for component in answer.get("components", []):
                candidate = candidates.get(component.get("component_id"))
                if not candidate or component.get("result_reference") != candidate.get("result_reference"):
                    raise ValueError(f"Ungrounded 0.6B component: {record_id}")
                actual = component.get("specification", {})
                expected = candidate.get("specification", {})
                if {k: v for k, v in actual.items() if k != "layout"} != {k: v for k, v in expected.items() if k != "layout"}:
                    raise ValueError(f"0.6B spec modified: {record_id}")
                if {k: v for k, v in actual.get("layout", {}).items() if k != "title"} != {k: v for k, v in expected.get("layout", {}).items() if k != "title"}:
                    raise ValueError(f"0.6B layout spec modified: {record_id}")
            output.append(row)
            manifest.append({"split": split, "record_id": record_id, "source_sha256": digest(row), "candidate_sha256": digest(row), "status": "unchanged", "candidate_grounding": "verified_against_supplied_candidate", "training_eligible": False, "reason": "Runtime provenance adapter and tokenizer compatibility unverified"})
            counts[split] += 1
        write(BASE / f"DATASETS/0_6b/{split}.jsonl", output)
    write(BASE / "DATASET_TRANSFORMATION_MANIFESTS/0_6b_records.jsonl", manifest)
    return {"original_records": len(manifest), "candidate_records": len(manifest), "corrected": 0, "unchanged": len(manifest), "splits": dict(counts), "training_eligible_records": 0}


def main():
    results = {"8b": prepare_8b(), "4b": prepare_4b(), "0_6b": prepare_06b()}
    (BASE / "DATASET_VALIDATION_REPORTS/preparation_results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
