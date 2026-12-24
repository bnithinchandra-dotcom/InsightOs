"""Versioned Phase 2.1 audit and narrow evidence-grounded corrections."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
PHASE2 = ROOT / "consolidation/phase_2_full_resolution"
MODELS = {"8b": "02_8b_orchestrator", "4b": "03_4b_analytics", "0_6b": "04_0_6b_presentation"}


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def assistant(row):
    return [m for m in row["messages"] if m["role"] == "assistant"]


def main():
    inv = BASE / "01_investigation"
    inv.mkdir(parents=True, exist_ok=True)
    baseline = {}
    for dirname in MODELS.values():
        for path in (PHASE2 / dirname).rglob("*"):
            if path.is_file():
                baseline[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (inv / "BASELINE_HASHES.json").write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
    summary = {}
    for model, dirname in MODELS.items():
        source_dir = PHASE2 / dirname / "datasets"
        out_dir = BASE / "03_datasets" / model
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest = []
        counts = Counter()
        for split in ("train", "validation", "held_out"):
            records = [json.loads(line) for line in (source_dir / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]
            output = []
            for ordinal, before in enumerate(records, 1):
                after = json.loads(json.dumps(before))
                reasons = []
                changed = False
                if model == "4b":
                    prompt = next(m["content"] for m in before["messages"] if m["role"] == "user")
                    for message in assistant(after):
                        answer = message["content"]
                        # A displayed mean/median/std/skewness does not determine IQR.
                        for match in list(re.finditer(r"IQR\s*\(\s*([\d,.]+)\s*\)", answer, flags=re.I)):
                            if not re.search(r"\bIQR\s*[=:]\s*" + re.escape(match.group(1)) + r"\b", prompt, flags=re.I):
                                answer = answer.replace(match.group(0), "IQR (compute from source rows)")
                                reasons.append("unsupported_iqr_value_removed")
                                changed = True
                        if "and P90 for operational SLAs" in answer and not re.search(r"\bP90\s*[=:]\s*[\d,.]+", prompt, flags=re.I):
                            answer = answer.replace("and P90 for operational SLAs", "and compute P90 from source rows before using it for operational SLAs")
                            reasons.append("p90_source_requirement_added")
                            changed = True
                        message["content"] = answer
                    if "IQR" in " ".join(m["content"] for m in assistant(after)) and "IQR" not in prompt:
                        reasons.append("iqr_mention_requires_review")
                if model == "8b":
                    reasons.append("tool_arguments_and_execution_semantics_require_review")
                if model == "0_6b":
                    reasons.append("trusted_result_reference_provenance_missing")
                status = "unresolved"
                counts[status] += 1
                counts["corrected"] += changed
                counts["assistant_turns"] += len(assistant(before))
                manifest.append({"split": split, "ordinal": ordinal, "source_id": before.get("id") or before.get("metadata", {}).get("record_id"), "source_hash": digest(before), "candidate_hash": digest(after), "status": status, "changed": changed, "reasons": reasons or ["independent_semantic_acceptance_pending"]})
                output.append(after)
            (out_dir / f"{split}.jsonl").write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in output) + "\n", encoding="utf-8")
            counts[f"{split}_records"] = len(records)
        (out_dir / "record_register.jsonl").write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in manifest) + "\n", encoding="utf-8")
        summary[model] = dict(counts)
    (BASE / "03_datasets/summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
