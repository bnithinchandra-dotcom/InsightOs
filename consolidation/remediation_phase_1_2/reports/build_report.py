from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "consolidation/remediation_phase_1_2"
PHASE1 = ROOT / "consolidation/remediation_phase_1"
PHASE11 = ROOT / "consolidation/remediation_phase_1_1"
DATA = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets"))
OUT = Path(__file__).resolve().parent


def sha(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path, name):
    if not path.is_file():
        raise FileNotFoundError(path)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    comparison = {}
    for model in ("8b", "4b"):
        manifest = json.loads((PHASE1 / f"{model}_remediation/{model}_remediation_manifest.json").read_text(encoding="utf-8"))
        for split, expected in manifest["source_hashes"].items():
            source = next(DATA.joinpath(model).glob(f"{split}*.jsonl"), None)
            if source is None:
                raise FileNotFoundError(f"{model}/{split} source")
            actual = sha(source)
            comparison[str(source)] = {"expected": expected, "actual": actual, "match": actual == expected}
        for split, expected in manifest["output_hashes"].items():
            path = PHASE1 / f"{model}_remediation/corrected_{split}.jsonl"
            actual = sha(path)
            comparison[str(path.relative_to(ROOT))] = {"expected": expected, "actual": actual, "match": actual == expected}
    if not all(v["match"] for v in comparison.values()):
        raise ValueError("Source or Phase 1 output hash mismatch")
    phase11_results = json.loads((PHASE11 / "reports/PHASE_1_1_RESULTS.json").read_text(encoding="utf-8"))
    for filename, expected in phase11_results["phase_1_1_artifact_hashes"].items():
        path = ROOT / filename
        actual = sha(path)
        comparison[filename] = {"expected": expected, "actual": actual, "match": actual == expected}
    if not all(v["match"] for v in comparison.values()):
        raise ValueError("Phase 1.1 hash mismatch")
    resolution = load(BASE / "8b_record_resolution/build_register.py", "resolution12").build()
    four = load(BASE / "4b_provenance/audit.py", "four12").audit()
    with (BASE / "8b_record_resolution/RECORD_DISPOSITION_REGISTER.csv").open(encoding="utf-8", newline="") as f:
        turn_register = list(csv.DictReader(f))
    reason_counts = dict(Counter(row["reason"] for row in turn_register))
    with (BASE / "8b_record_resolution/PARENT_RECORD_DISPOSITION_REGISTER.csv").open(encoding="utf-8", newline="") as f:
        parent_register_count = sum(1 for _ in csv.DictReader(f))
    if len(turn_register) != resolution["assistant_turns"] or parent_register_count != resolution["records"]:
        raise ValueError("Disposition register counts do not reconcile")
    with (PHASE1 / "4b_remediation/fixture_provenance.csv").open(encoding="utf-8", newline="") as f:
        fixture_rows = list(csv.DictReader(f))
    missing_fixtures = sum(r["fixture_status"] == "missing" for r in fixture_rows)
    review_manifest = json.loads(next(DATA.joinpath("4b").glob("review_manifest*.json")).read_text(encoding="utf-8"))
    governance_pending = review_manifest.get("governance_status") != "approved"
    command = [sys.executable, "-m", "pytest", "-q", str(BASE / "acceptance_tests")]
    try:
        completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180)
        test_output = completed.stdout + completed.stderr
        return_code = completed.returncode
        matched = re.search(r"(\d+) passed(?:, (\d+) failed)?", test_output)
        passed = int(matched.group(1)) if matched else None
        failed = int(matched.group(2)) if matched and matched.group(2) else (0 if return_code == 0 else None)
        test_status = "passed" if return_code == 0 and matched else "failed"
    except (OSError, subprocess.TimeoutExpired) as error:
        test_output = str(error)
        return_code = None
        passed = failed = None
        test_status = "not_executed"
    readiness = {
        "8b": "blocked" if resolution["unresolved_records"] or governance_pending or test_status != "passed" else "review_required",
        "4b": "blocked" if missing_fixtures or governance_pending or test_status != "passed" else "review_required",
        "training_authorized": False,
    }
    artifact_hashes = {str(p.relative_to(ROOT)): sha(p) for p in BASE.rglob("*") if p.is_file() and p.suffix in {".py", ".csv", ".json", ".md"} and p.parent != OUT}
    with (OUT / "SHA256_MANIFEST.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["path", "sha256"]); writer.writeheader()
        writer.writerows({"path": path, "sha256": digest} for path, digest in sorted(artifact_hashes.items()))
    results = {"8b": resolution, "8b_unresolved_reasons": reason_counts, "8b_turn_register_count": len(turn_register), "8b_parent_register_count": parent_register_count, "4b": four, "missing_4b_fixtures": missing_fixtures, "governance_pending": governance_pending, "hash_comparisons": comparison, "artifact_sha256": artifact_hashes, "tests": {"command": command, "return_code": return_code, "status": test_status, "passed": passed, "failed": failed, "output": test_output}, "training_readiness": readiness}
    (OUT / "PHASE_1_2_RESULTS.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    disposition_lines = "\n".join(f"| {name} | {count} |" for name, count in sorted(resolution["turn_dispositions"].items()))
    report = f"""# Phase 1.2 remediation report

## Validator

The Phase 1.2 acceptance validator returns structured issues for malformed envelopes and nested values. It checks queued pending actions, refusal without forced clarification, routed and planned metadata, steps, actual registered tool names and Pydantic arguments, and out-of-band backend evidence. The actual runtime has separate `SlimToolProposal` and `SlimHandoffRequest(agent=data_intelligence)` contracts; conceptual specialist steps are not assumed to be registered tools. A tool proposal requires a workflow step, but no invented specialist-to-tool mapping is imposed. Production parsing was not changed.

## 8B record and turn disposition

Total source records: {resolution['records']}; assistant turns: {resolution['assistant_turns']}; unresolved parent records: {resolution['unresolved_records']}.

| Turn disposition | Count |
|---|---:|
{disposition_lines}

The {resolution['turn_dispositions'].get('safe_turn_extractable', 0)} `safe_turn_extractable` turns remain inside unresolved parent conversations. Their sequence and surrounding context need review before any extraction. The {resolution['turn_dispositions'].get('requires_tool_arguments', 0)} routing turns lack exact tool arguments; the {resolution['turn_dispositions'].get('requires_backend_evidence', 0)} queued turns lack backend acceptance/completion/error evidence. A model proposal is not a backend execution event. No turn is approved for training. The [turn register](../8b_record_resolution/RECORD_DISPOSITION_REGISTER.csv) and parent register retain every source turn and record, including original state and reason.

Unresolved reason counts: `{json.dumps(reason_counts, sort_keys=True)}`. Queued turns are marked `proposal_only_unverified`; there is no verified backend acceptance, completion, or error reference in these sources.

## 4B identity and provenance

The [ID binding manifest](../4b_provenance/id_binding_manifest.json) binds each source and corrected row to the review-manifest ID by split and source ordinal, then compares by ID and content hash. The original JSONL does not contain native IDs, so identity cannot be proven independently of the review manifest. {four['corrected_records']} corrected records ({four['lift_corrections']} lifts, {four['pearson_corrections']} Pearson coefficients) and {four['unchanged_records']} unchanged records passed independent arithmetic and answer checks. {missing_fixtures} original fixtures remain missing. The [provenance decision](../4b_provenance/PROVENANCE_DECISION.md) states the approval needed.

## Reproducibility and tests

Run `python consolidation/remediation_phase_1_2/reports/build_report.py` from the repository. Set `INSIGHTOS_DATASETS_DIR` to the directory containing `8b/` and `4b/` when needed. The builder verifies source, Phase 1, and Phase 1.1 hashes and fails on missing or mismatched inputs. It ran `{sys.executable} -m pytest -q {BASE / 'acceptance_tests'}` with return code `{return_code}`: {passed} passed, {failed} failed; status `{test_status}`. Exact output, SHA-256 values, and comparison results are in `PHASE_1_2_RESULTS.json`. Before/after examples are in `../8b_record_resolution/before_after_examples.json` and the preserved Phase 1 4B examples.

## Blockers and decisions

- 8B: exact tool arguments and trusted backend evidence are missing; {resolution['turn_dispositions'].get('safe_turn_extractable', 0)} safe turns need parent-level context review; source governance remains pending.
- 4B: {missing_fixtures} original fixtures remain missing; native source IDs are absent; governance remains pending.
- Readiness: 8B `{readiness['8b']}`, 4B `{readiness['4b']}`. Training was not started or authorized.
"""
    (OUT / "PHASE_1_2_REMEDIATION_REPORT.md").write_text(report, encoding="utf-8")
    print(json.dumps({"tests": results["tests"] | {"output": test_output[-300:]}, "8b": resolution, "4b": four, "readiness": readiness}, indent=2))
    if test_status == "failed":
        raise RuntimeError("Acceptance tests failed; see results")


if __name__ == "__main__":
    main()
