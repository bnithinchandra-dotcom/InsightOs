from __future__ import annotations

import csv
import hashlib
import json
import re
import os
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PHASE = ROOT / "consolidation/remediation_phase_1/4b_remediation"
SOURCE = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets")) / "4b"
OUT = Path(__file__).resolve().parent


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def answer(row):
    return next(m["content"] for m in row["messages"] if m["role"] == "assistant")


def prompt(row):
    return next(m["content"] for m in row["messages"] if m["role"] == "user")


def rounded(value, displayed):
    precision = len(displayed.partition(".")[2]) if "." in displayed else 0
    return value.quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)


def audit():
    with (PHASE / "correction_register.csv").open(encoding="utf-8", newline="") as f:
        corrections = {(r["split"], r["record_id"]): r for r in csv.DictReader(f)}
    with (PHASE / "fixture_provenance.csv").open(encoding="utf-8", newline="") as f:
        fixtures = list(csv.DictReader(f))
    assert len(fixtures) == 45 and len({r["source_table_id"] for r in fixtures}) == 45
    assert all(r["fixture_status"] == "missing" for r in fixtures)
    review = json.loads(next(SOURCE.glob("review_manifest*.json")).read_text(encoding="utf-8"))
    refs = {(r["split"], r["record_id"]): r for r in review["records"]}
    manifest = []
    id_binding = []
    counts = Counter()
    seen = set()
    for split in ("train", "validation", "held_out"):
        before_rows = rows(next(SOURCE.glob(f"{split}*.jsonl")))
        after_rows = rows(PHASE / f"corrected_{split}.jsonl")
        split_refs = [r for r in review["records"] if r["split"] == split]
        assert len(before_rows) == len(after_rows) == len(split_refs)
        source_by_id = {}
        corrected_by_id = {}
        for ordinal, (before, after, ref) in enumerate(zip(before_rows, after_rows, split_refs), 1):
            expected_id = f"qwen3_4b_analytics_v3_1_{split}_{ordinal:04d}"
            assert ref["record_id"] == expected_id
            assert before.get("id", expected_id) == expected_id
            assert after.get("id", expected_id) == expected_id
            assert expected_id not in source_by_id and expected_id not in corrected_by_id
            source_by_id[expected_id] = before
            corrected_by_id[expected_id] = after
            id_binding.append({"split": split, "record_id": expected_id, "source_ordinal": ordinal, "source_sha256": hashlib.sha256(json.dumps(before, sort_keys=True, ensure_ascii=False).encode()).hexdigest(), "corrected_sha256": hashlib.sha256(json.dumps(after, sort_keys=True, ensure_ascii=False).encode()).hexdigest(), "id_origin": "review_manifest_position; source JSONL has no id"})
        assert set(source_by_id) == set(corrected_by_id) == {r["record_id"] for r in split_refs}
        for ref in split_refs:
            before = source_by_id[ref["record_id"]]
            after = corrected_by_id[ref["record_id"]]
            key = (split, ref["record_id"])
            assert key not in seen
            seen.add(key)
            assert before.keys() == after.keys()
            assert prompt(before) == prompt(after)
            assert len(before["messages"]) == len(after["messages"])
            for old, new in zip(before["messages"], after["messages"]):
                if old["role"] != "assistant":
                    assert old == new
            original, corrected = answer(before), answer(after)
            user = prompt(before)
            entry = corrections.get(key)
            kind = "unchanged"
            if entry:
                kind = entry["correction_type"]
                if kind == "treatment_lift":
                    m = re.search(r"treatment mean\s*=\s*([\d.]+), control mean\s*=\s*([\d.]+)\s*\(\+?([\d.]+)% relative lift", user, re.I)
                    assert m
                    a, b = map(Decimal, m.group(1, 2))
                    expected = rounded((a - b) / b * 100, m.group(3))
                    old = f"**+{Decimal(m.group(3))}%** lift"
                    new = f"**+{expected}%** lift"
                elif kind == "segment_lift":
                    m = re.search(r"outperforms Segment B on `[^`]+` by \+([\d.]+)% \(Segment A median = ([\d.]+), Segment B median = ([\d.]+)\)", user, re.I)
                    assert m
                    a, b = map(Decimal, m.group(2, 3))
                    expected = rounded((a - b) / b * 100, m.group(1))
                    old = f"**+{Decimal(m.group(1))}%** higher median"
                    new = f"**+{expected}%** higher median"
                elif kind == "pearson_second_coefficient":
                    m = re.search(r"mean = ([\d.]+), median = ([\d.]+), std = ([\d.]+), IQR", user)
                    s = re.search(r"positive skew \(\$\\approx ([\d.]+)\$", original)
                    assert m and s
                    mean, median, std = map(Decimal, m.groups())
                    expected = rounded(3 * (mean - median) / std, s.group(1))
                    old = f"positive skew ($\\approx {s.group(1)}$)"
                    new = f"Pearson's second coefficient of skewness (3 * (mean - median) / standard deviation) is approximately {expected}; this is not third-moment skewness."
                else:
                    raise AssertionError(kind)
                assert original.count(old) == 1, key
                assert corrected == original.replace(old, new, 1), key
                assert new in corrected
                assert entry["corrected_value"] in corrected
                counts["corrected_records"] += 1
                counts["lift_corrections" if kind.endswith("lift") else "pearson_corrections"] += 1
            else:
                assert corrected == original, key
                counts["unchanged_records"] += 1
            manifest.append({"split": split, "record_id": ref["record_id"], "status": "corrected" if entry else "unchanged", "correction_type": kind})
            counts["records"] += 1
    assert seen == set(refs)
    assert set(corrections) <= seen
    assert counts == {"records": 900, "corrected_records": 450, "unchanged_records": 450, "lift_corrections": 300, "pearson_corrections": 150}
    (OUT / "record_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (OUT / "id_binding_manifest.json").write_text(json.dumps(id_binding, indent=2) + "\n", encoding="utf-8")
    return dict(counts)


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
