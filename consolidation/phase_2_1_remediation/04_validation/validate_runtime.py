"""Run actual production schema validators on every candidate target."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def run():
    from app.agent.slim_orchestrator import SlimOrchestratorTurn
    from app.agent.visualization_contract import load_plan_schema
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_plan_schema())
    out = {}
    for model in ("8b", "0_6b"):
        counts = Counter()
        failures = []
        for split in ("train", "validation", "held_out"):
            for ordinal, line in enumerate((BASE / "03_datasets" / model / f"{split}.jsonl").read_text(encoding="utf-8").splitlines(), 1):
                row = json.loads(line)
                for message in row["messages"]:
                    if message["role"] != "assistant":
                        continue
                    counts["assistant_turns"] += 1
                    try:
                        target = json.loads(message["content"])
                        if model == "8b":
                            turn = SlimOrchestratorTurn.model_validate(target)
                            counts[f"decision_{turn.decision}"] += 1
                            counts["tool_proposals"] += len(turn.tool_calls)
                            counts["handoffs"] += turn.handoff_request is not None
                        else:
                            error = next(validator.iter_errors(target), None)
                            if error:
                                raise ValueError(error.message)
                        counts["schema_valid"] += 1
                    except Exception as exc:
                        counts["schema_invalid"] += 1
                        failures.append({"split": split, "ordinal": ordinal, "error": str(exc)[:300]})
        out[model] = {"counts": dict(counts), "failures": failures[:100], "failure_count": len(failures)}
    return out


if __name__ == "__main__":
    result = run()
    path = BASE / "04_validation/runtime_validation.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({model: value["counts"] for model, value in result.items()}, indent=2))
