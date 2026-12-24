"""Independent Decimal verification of the 450 Phase 1 arithmetic corrections."""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "consolidation/remediation_phase_1/4b_remediation/correction_register.csv"


def rounded(value: Decimal, exemplar: str) -> Decimal:
    places = len(exemplar.split(".", 1)[1]) if "." in exemplar else 0
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def verify() -> dict:
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        corrections = {(row["split"], row["record_id"]): row for row in csv.DictReader(handle)}
    counts = Counter()
    problems = []
    for split in ("train", "validation", "held_out"):
        source = [json.loads(line) for line in (BASE / "03_datasets/4b" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]
        for ordinal, row in enumerate(source, 1):
            rid = f"qwen3_4b_analytics_v3_1_{split}_{ordinal:04d}"
            entry = corrections.get((split, rid))
            counts["records"] += 1
            if not entry:
                continue
            kind = entry["correction_type"]
            prompt = next(m["content"] for m in row["messages"] if m["role"] == "user")
            answer = next(m["content"] for m in row["messages"] if m["role"] == "assistant")
            try:
                if kind == "treatment_lift":
                    match = re.search(r"treatment mean\s*=\s*([\d.]+), control mean\s*=\s*([\d.]+)\s*\(\+?([\d.]+)% relative lift", prompt, re.I)
                    if match is None:
                        raise ValueError("inputs_missing")
                    treatment, control = map(Decimal, match.group(1, 2))
                    if control == 0:
                        raise ValueError("zero_denominator")
                    expected = rounded((treatment - control) / control * 100, match.group(3))
                    if f"**+{expected}%** lift" not in answer:
                        raise ValueError(f"expected_{expected}_percent")
                elif kind == "segment_lift":
                    match = re.search(r"outperforms Segment B on `[^`]+` by \+([\d.]+)% \(Segment A median = ([\d.]+), Segment B median = ([\d.]+)\)", prompt, re.I)
                    if match is None:
                        raise ValueError("inputs_missing")
                    a, b = map(Decimal, match.group(2, 3))
                    if b == 0:
                        raise ValueError("zero_denominator")
                    expected = rounded((a - b) / b * 100, match.group(1))
                    if f"**+{expected}%** higher median" not in answer:
                        raise ValueError(f"expected_{expected}_percent")
                elif kind == "pearson_second_coefficient":
                    match = re.search(r"mean = ([\d.]+), median = ([\d.]+), std = ([\d.]+), IQR", prompt)
                    if match is None:
                        raise ValueError("inputs_missing")
                    mean, median, std = map(Decimal, match.groups())
                    if std == 0:
                        raise ValueError("zero_denominator")
                    value = 3 * (mean - median) / std
                    if "Pearson's second coefficient of skewness" not in answer or "not third-moment skewness" not in answer:
                        raise ValueError("pearson_terminology_missing")
                    # The original correction register stores the rounded coefficient.
                    reported_match = re.search(r"approximately\s+([-\d.]+)", entry["corrected_value"])
                    if reported_match is None:
                        raise ValueError("reported_coefficient_missing")
                    reported = Decimal(reported_match.group(1))
                    if entry["corrected_value"] not in answer:
                        raise ValueError("reported_coefficient_not_in_answer")
                    if rounded(value, str(reported)) != reported:
                        raise ValueError(f"expected_{value}_reported_{reported}")
                else:
                    raise ValueError(f"unknown_kind_{kind}")
                counts[kind] += 1
            except (ValueError, ArithmeticError) as exc:
                problems.append({"split": split, "record_id": rid, "kind": kind, "error": str(exc)})
    return {"counts": dict(counts), "problems": problems, "passed": not problems and len(corrections) == 450}


if __name__ == "__main__":
    result = verify()
    path = BASE / "04_validation/4b_arithmetic_verification.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": result["counts"], "problem_count": len(result["problems"]), "passed": result["passed"]}, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
