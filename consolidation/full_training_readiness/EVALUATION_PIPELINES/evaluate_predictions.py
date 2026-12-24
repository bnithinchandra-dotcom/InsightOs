"""Score actual saved predictions against an untouched held-out suite."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
from app.agent.slim_orchestrator import SlimOrchestratorTurn


def evaluate(suite_path, predictions_path):
    suite = json.loads(Path(suite_path).read_text(encoding="utf-8"))
    predictions = {}
    for line in Path(predictions_path).read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        if item["record_id"] in predictions:
            raise ValueError(f"duplicate prediction {item['record_id']}")
        predictions[item["record_id"]] = item["answer"]
    cases = {case["record_id"]: case for case in suite["cases"]}
    if set(predictions) != set(cases):
        raise ValueError(f"prediction IDs differ from held-out suite: missing={len(set(cases)-set(predictions))}, extra={len(set(predictions)-set(cases))}")
    schema = json.loads((ROOT / "backend/training/finetuning/visualization/output_schema.json").read_text(encoding="utf-8")) if suite["model"] == "0_6b" else None
    exact = valid = 0
    for rid, answer in predictions.items():
        exact += hashlib.sha256(answer.encode()).hexdigest() == cases[rid]["reference_sha256"]
        try:
            if suite["model"] == "8b":
                SlimOrchestratorTurn.model_validate(json.loads(answer))
            elif suite["model"] == "0_6b":
                jsonschema.validate(json.loads(answer), schema)
            else:
                if not answer.strip():
                    raise ValueError("blank answer")
            valid += 1
        except Exception:
            pass
    return {"model": suite["model"], "evaluated_cases": len(cases), "exact_match_count": exact, "contract_valid_count": valid, "manual_grounding_review_required": True, "predictions_sha256": hashlib.sha256(Path(predictions_path).read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite")
    parser.add_argument("predictions")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.suite, args.predictions), indent=2))
