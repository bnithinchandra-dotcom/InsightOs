"""Create held-out-only evaluation references; no model inference."""
from __future__ import annotations

import hashlib
import json
import sys
import os
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
ROOT = BASE.parents[1]


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build():
    dataset_root = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets"))
    review = json.loads(next((dataset_root / "4b").glob("review_manifest*.json")).read_text(encoding="utf-8"))
    categories_4b = {r["record_id"]: r.get("task_category") for r in review["records"] if r["split"] == "held_out"}
    counts = {}
    for model in ("8b", "4b", "0_6b"):
        path = BASE / f"DATASETS/{model}/held_out.jsonl"
        cases = []
        for row in read(path):
            rid = row.get("id") if model != "0_6b" else row["metadata"]["record_id"]
            category = row.get("task_category") if model == "8b" else categories_4b[rid] if model == "4b" else row["metadata"]["category"]
            answer = "\n".join(m["content"] for m in row["messages"] if m["role"] == "assistant")
            cases.append({"record_id": rid, "category": category, "reference_sha256": hashlib.sha256(answer.encode()).hexdigest(), "input_messages": [m for m in row["messages"] if m["role"] != "assistant"], "reference_answer": answer})
        suite = {"model": model, "source_split": "held_out", "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "case_count": len(cases), "categories": dict(Counter(c["category"] for c in cases)), "selection_policy": "all held-out rows; never used for training or hyperparameter selection", "metrics": ["exact_match", "contract_validity", "manual_grounding_review_required"], "cases": cases}
        (OUT / f"{model}_suite.json").write_text(json.dumps(suite, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        counts[model] = len(cases)
    return counts


if __name__ == "__main__":
    print(json.dumps(build()))
