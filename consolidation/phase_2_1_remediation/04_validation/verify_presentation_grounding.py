"""Check prompt-relative chart grounding separately from trusted backend provenance."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def run():
    counts = Counter()
    failures = []
    for split in ("train", "validation", "held_out"):
        path = BASE / "03_datasets/0_6b" / f"{split}.jsonl"
        for ordinal, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            row = json.loads(line)
            user = json.loads(next(m["content"] for m in row["messages"] if m["role"] == "user"))
            plan = json.loads(next(m["content"] for m in row["messages"] if m["role"] == "assistant"))
            available = {c["component_id"]: c for c in user.get("visualization_candidates", [])}
            issues = []
            for component in plan.get("components", []):
                source = available.get(component.get("component_id"))
                if source is None:
                    issues.append("component_missing")
                    continue
                if component.get("result_reference") != source.get("result_reference"):
                    issues.append("result_reference_mismatch")
                spec = component.get("specification", {})
                source_spec = source.get("specification", {})
                non_title = json.loads(json.dumps(spec))
                source_non_title = json.loads(json.dumps(source_spec))
                non_title.get("layout", {}).pop("title", None)
                source_non_title.get("layout", {}).pop("title", None)
                if non_title != source_non_title:
                    issues.append("non_title_spec_changed")
            if issues:
                failures.append({"split": split, "ordinal": ordinal, "issues": sorted(set(issues))})
                counts["prompt_grounding_failed"] += 1
            else:
                counts["prompt_grounding_passed"] += 1
            # Prompt JSON is model input, not a trusted backend provenance artifact.
            counts["trusted_backend_provenance_unverified"] += 1
    return {"counts": dict(counts), "failures": failures}


if __name__ == "__main__":
    result = run()
    (BASE / "04_validation/presentation_grounding.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": result["counts"], "failures": len(result["failures"])}, indent=2))
