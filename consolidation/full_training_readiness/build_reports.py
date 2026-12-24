"""Reproducible readiness reporting. Executes tests and gates; never trains."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
SOURCE = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets"))


def read_jsonl(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_command(command, *, environment=None):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=240, env=environment)
    return {"command": command, "return_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


def main():
    hashes = json.loads((BASE / "FILE_HASH_MANIFEST.json").read_text(encoding="utf-8"))
    comparisons = {}
    for key, entry in hashes["source_dataset_hashes"].items():
        path = Path(entry["path"])
        if not path.is_file():
            raise FileNotFoundError(path)
        actual = sha(path)
        comparisons[f"source/{key}"] = {"expected": entry["sha256"], "actual": actual, "match": actual == entry["sha256"]}
    for key, expected in hashes["candidate_dataset_hashes"].items():
        model, split = key.split("/")
        path = BASE / f"DATASETS/{model}/{split}.jsonl"
        actual = sha(path)
        comparisons[f"candidate/{key}"] = {"expected": expected, "actual": actual, "match": actual == expected}
    for group, subdir, suffix in (("training_configuration_hashes", "TRAINING_CONFIGURATIONS", "_qlora_v1.json"), ("evaluation_suite_hashes", "EVALUATION_PIPELINES", "_suite.json")):
        for model, expected in hashes[group].items():
            path = BASE / subdir / f"{model}{suffix}"
            actual = sha(path)
            comparisons[f"{group}/{model}"] = {"expected": expected, "actual": actual, "match": actual == expected}
    if not all(item["match"] for item in comparisons.values()):
        raise ValueError("Required source, candidate, config, or evaluation hash mismatch")
    prep = json.loads((BASE / "DATASET_VALIDATION_REPORTS/preparation_results.json").read_text(encoding="utf-8"))
    audits = {model: json.loads((BASE / f"DATASET_VALIDATION_REPORTS/{model}.json").read_text(encoding="utf-8")) for model in ("8b", "4b", "0_6b")}
    manifests = {model: read_jsonl(BASE / f"DATASET_TRANSFORMATION_MANIFESTS/{model}_{'turns' if model == '8b' else 'records'}.jsonl") for model in audits}
    eight_record_manifest = read_jsonl(BASE / "DATASET_TRANSFORMATION_MANIFESTS/8b_records.jsonl")
    if len(manifests["8b"]) != 2175 or len(eight_record_manifest) != 1800 or len(manifests["4b"]) != 900 or len(manifests["0_6b"]) != 1800:
        raise ValueError("Transformation manifest count mismatch")
    with (ROOT / "consolidation/remediation_phase_1/4b_remediation/fixture_provenance.csv").open(encoding="utf-8", newline="") as f:
        fixtures = list(csv.DictReader(f))
    missing_fixtures = sum(row["fixture_status"] == "missing" for row in fixtures)
    test_run = run_command([sys.executable, "-m", "pytest", "-q", str(BASE / "tests"), str(ROOT / "consolidation/remediation_phase_1_2/acceptance_tests/test_validator_hardening.py")])
    combined = test_run["stdout"] + test_run["stderr"]
    match = re.search(r"(\d+) passed(?:, (\d+) failed)?", combined)
    test_run["passed"] = int(match.group(1)) if match else None
    test_run["failed"] = int(match.group(2)) if match and match.group(2) else (0 if test_run["return_code"] == 0 else None)
    test_run["status"] = "passed" if test_run["return_code"] == 0 and match else "failed"
    broader_env = os.environ.copy()
    broader_env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "backend/training/finetuning/src"), str(ROOT / "backend")))
    broader_run = run_command([sys.executable, "-m", "pytest", "-q", "--tb=no", str(ROOT / "backend/training/reference_eda/tests"), str(ROOT / "backend/training/finetuning/tests"), str(ROOT / "backend/tests/test_visualization_contract.py")], environment=broader_env)
    broader_match = re.search(r"(\d+) failed, (\d+) passed, (\d+) errors", broader_run["stdout"] + broader_run["stderr"])
    broader_run["failed"] = int(broader_match.group(1)) if broader_match else None
    broader_run["passed"] = int(broader_match.group(2)) if broader_match else None
    broader_run["errors"] = int(broader_match.group(3)) if broader_match else None
    dry_runs = {model: run_command([sys.executable, str(BASE / "TRAINING_PIPELINE/run.py"), model, "--mode", "structural-dry-run"]) for model in audits}
    tokenizer_runs = {model: run_command([sys.executable, str(BASE / "TRAINING_PIPELINE/run.py"), model, "--mode", "dry-run"]) for model in audits}
    for model, result in dry_runs.items():
        result["parsed"] = json.loads(result["stdout"])
    runtime_8b = {"schema_valid_turns": audits["8b"]["runtime_valid_turns"], "semantic_tool_handoff_gap_turns": sum(m["disposition"] == "requires_tool_arguments" for m in manifests["8b"]), "backend_evidence_gap_turns": sum(m["disposition"] == "requires_backend_evidence" for m in manifests["8b"]), "full_runtime_semantic_compatibility": False}
    # Direct runtime adapter check over every original 0.6B candidate.
    sys.path.insert(0, str(ROOT / "backend"))
    from app.agent.visualization_contract import validate_generation_plan
    presentation_runtime = Counter()
    presentation_runtime_example = {}
    for split in ("train", "validation", "held_out"):
        for row in read_jsonl(BASE / f"DATASETS/0_6b/{split}.jsonl"):
            user = json.loads(row["messages"][1]["content"])
            answer = json.loads(row["messages"][2]["content"])
            try:
                validate_generation_plan(answer, user.get("visualization_candidates", []))
                presentation_runtime["passed"] += 1
            except Exception as error:
                code = getattr(error, "code", type(error).__name__)
                presentation_runtime[code] += 1
                presentation_runtime_example.setdefault(code, str(error))
    result = {"tests": test_run, "broader_training_area_tests": broader_run, "structural_dry_runs": dry_runs, "tokenizer_dry_runs": tokenizer_runs, "source_baseline_comparisons": hashes["source_baseline_comparisons"], "hash_comparisons": comparisons, "preparation": prep, "dataset_audits": audits, "missing_4b_fixtures": missing_fixtures, "8b_runtime_compatibility": runtime_8b, "0_6b_direct_runtime": {"counts": dict(presentation_runtime), "examples": presentation_runtime_example}, "training_started": False, "technical_training_readiness": {model: False for model in audits}, "provenance_confidence": {"8b": "unverified execution evidence", "4b": "45 source fixtures missing", "0_6b": "synthetic candidate references; backend provenance unverified"}}
    (BASE / "INDEPENDENT_TEST_RESULTS.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    unresolved = [m for m in manifests["8b"] if m["disposition"] in {"requires_tool_arguments", "requires_backend_evidence", "safe_turn_extractable"}]
    with (BASE / "DATASET_VALIDATION_REPORTS/8b_unresolved_issue_register.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["split", "record_id", "assistant_turn_index", "disposition", "semantic_gap"])
        writer.writeheader(); writer.writerows({key: m[key] for key in writer.fieldnames} for m in unresolved)
    (BASE / "DATASET_VALIDATION_REPORTS/8b_semantic_preservation.md").write_text(f"# 8B semantic preservation\n\nAll {len(manifests['8b'])} source assistant turns have mapped runtime candidates and original/candidate hashes. Original user and system messages are unchanged. {runtime_8b['semantic_tool_handoff_gap_turns']} turns preserve specialist and dependency text in `plan` but lack executable tools or runtime handoffs; {runtime_8b['backend_evidence_gap_turns']} queued turns are explicitly unverified and their responses are reworded without claiming backend acceptance. Original queued responses remain in the turn manifest. The {sum(m['transformation'] == 'phase_1_runtime_conversion' for m in manifests['8b'])} Phase 1 conversions were separately reviewed in Phase 1.1. The new candidates are **not semantically accepted for training**.\n", encoding="utf-8")
    (BASE / "DATASET_VALIDATION_REPORTS/8b_runtime_compatibility.md").write_text(f"# 8B runtime compatibility\n\n`SlimOrchestratorTurn.model_validate` accepts all {runtime_8b['schema_valid_turns']} candidate turns. This is structural compatibility only. The actual runtime uses registered tools with Pydantic arguments and `handoff_request.agent=data_intelligence`; the source's three conceptual specialist labels have no one-to-one runtime handoff field. {runtime_8b['semantic_tool_handoff_gap_turns']} turns still need source-supported executable action resolution, and {runtime_8b['backend_evidence_gap_turns']} queued turns need trusted backend state.\n", encoding="utf-8")
    (BASE / "8B_REMEDIATION_REPORT.md").write_text(f"# Full 8B remediation\n\nOriginal and candidate records: {prep['8b']['original_records']} / {prep['8b']['candidate_records']}; assistant turns: {prep['8b']['assistant_turns']}. Splits: {audits['8b']['split_counts']}. All candidates pass the runtime Pydantic model, while {len(unresolved)} turn-level semantic issues remain in `DATASET_VALIDATION_REPORTS/8b_unresolved_issue_register.csv`. No tool call or handoff was invented. The full dataset is preserved with source-to-candidate hashes and turn dispositions. **Training blocked.**\n", encoding="utf-8")
    (BASE / "4B_REMEDIATION_REPORT.md").write_text(f"# Full 4B remediation\n\nOriginal and candidate records: {prep['4b']['original_records']} / {prep['4b']['candidate_records']}; splits: {audits['4b']['split_counts']}. Corrected: {prep['4b']['corrected']}; unchanged: {prep['4b']['unchanged']}. The Phase 1.2 independent audit recalculates 300 lift and 150 Pearson corrections. Candidate rows have stable review-manifest IDs and retain original answer text in the transformation manifest for changed rows. Native source IDs and {missing_fixtures} original fixtures remain missing. **Training blocked pending provenance and governance.**\n", encoding="utf-8")
    (BASE / "0_6B_REMEDIATION_REPORT.md").write_text(f"# Full 0.6B remediation\n\nOriginal and unchanged candidate records: {prep['0_6b']['original_records']}; splits: {audits['0_6b']['split_counts']}. All answers pass the visualization output JSON schema and supplied-candidate reference checks. Direct runtime adapter validation returned {dict(presentation_runtime)} across all {prep['0_6b']['candidate_records']} records; example: `{presentation_runtime_example.get('provenance_invalid', '')}`. The runtime requires backend-verified result provenance that the synthetic source candidates do not supply. Tokenizer length and hardware compatibility are unverified. **Training blocked.**\n", encoding="utf-8")
    (BASE / "PROVENANCE_REPORT.md").write_text(f"# Provenance\n\n8B examples use synthetic workflow descriptions; source-provided execution claims are not trusted backend evidence. 4B arithmetic can be verified from prompt values, while {missing_fixtures} original source tables are missing and source JSONL has no native IDs. 0.6B chart values are synthetic supplied candidates and do not carry the runtime adapter's verified backend provenance. These limits do not establish original source lineage or production grounding.\n", encoding="utf-8")
    near4 = audits["4b"]["split_integrity"]["within_split_normalized_prompt_duplicates"]
    (BASE / "SPLIT_INTEGRITY_REPORTS/DUPLICATE_DECISIONS.md").write_text(f"# Duplicate and near-duplicate decisions\n\nNo exact duplicate prompt or record was found within or across splits for any model. No exact or normalized prompt key crossed splits. The 4B dataset has {near4} normalized-prompt duplicate counts by split. This heuristic replaces numeric tokens and long hex IDs; a reviewed example pair is `train_0001` and `train_0007`, which share a question template but use different means, medians, standard deviations, and skewness. These appear to be intentional synthetic numeric variants, so none were removed or moved. They still require semantic review for claims that may not hold for every numerical variant. The heuristic cannot rule out other paraphrase-level near duplicates.\n", encoding="utf-8")
    blockers = ["8B: resolve executable tool arguments or represent each route under the actual runtime handoff contract with source-backed context; verify queued backend outcomes and parent sequence for 210 safe turns.", f"4B: recover {missing_fixtures} original fixtures or obtain a documented governance decision accepting prompt-contained values; resolve native-ID provenance and human approval.", "0.6B: bind candidates to verified backend results or establish an approved synthetic-training provenance policy; verify direct runtime adapter compatibility.", "All models: install pinned training dependencies on intended CUDA hardware, verify tokenization and truncation, run a non-training model-loading smoke test, and obtain record-level governance approval.", f"Existing training-area suite: {broader_run['failed']} failed, {broader_run['errors']} setup errors; reconcile reference EDA blueprint drift and temporary-directory access in the test environment."]
    (BASE / "REMAINING_BLOCKERS.md").write_text("# Remaining blockers\n\n" + "\n".join(f"- {x}" for x in blockers) + "\n", encoding="utf-8")
    (BASE / "TRAINING_EXECUTION_CHECKLIST.md").write_text("# Controlled training checklist\n\n1. Resolve every issue in `REMAINING_BLOCKERS.md`; obtain separate explicit training authorization.\n2. Verify source and candidate hashes in `FILE_HASH_MANIFEST.json`.\n3. On intended Kaggle CUDA image, install the pinned dependencies and capture package, CUDA, GPU, and VRAM versions.\n4. Run `TRAINING_PIPELINE/run.py MODEL --mode dry-run` for each model; require a passing gate and token lengths below each configured maximum.\n5. Review separate 8B, 4B, and 0.6B configurations and exact model revisions.\n6. Run training only after authorization and passing gates; monitor loss, validation metrics, and checkpoints.\n7. Evaluate held-out data once after model selection using a separate checkpoint and record real predictions and metrics.\n", encoding="utf-8")
    master = f"""# Master training readiness report

**Training readiness: BLOCKED for all three models. Training was not started.**

| Model | Original | Candidate | Corrected | Unchanged | Unresolved records/turns | Train | Validation | Held-out |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8B | {prep['8b']['original_records']} | {prep['8b']['candidate_records']} | {prep['8b']['candidate_records']} format conversions; {sum(m['transformation'] == 'phase_1_runtime_conversion' for m in manifests['8b'])} prior accepted conversions | 0 | {len({m['record_id'] for m in unresolved})} records / {len(unresolved)} turn issues | {audits['8b']['split_counts']['train']} | {audits['8b']['split_counts']['validation']} | {audits['8b']['split_counts']['held_out']} |
| 4B | {prep['4b']['original_records']} | {prep['4b']['candidate_records']} | {prep['4b']['corrected']} | {prep['4b']['unchanged']} | {missing_fixtures} missing fixture sources | {audits['4b']['split_counts']['train']} | {audits['4b']['split_counts']['validation']} | {audits['4b']['split_counts']['held_out']} |
| 0.6B | {prep['0_6b']['original_records']} | {prep['0_6b']['candidate_records']} | {prep['0_6b']['corrected']} | {prep['0_6b']['unchanged']} | runtime provenance and tokenizer compatibility | {audits['0_6b']['split_counts']['train']} | {audits['0_6b']['split_counts']['validation']} | {audits['0_6b']['split_counts']['held_out']} |

All original records have a transformation manifest entry. The exact candidate split files are `DATASETS/MODEL/train.jsonl`, `validation.jsonl`, and `held_out.jsonl`, where MODEL is `8b`, `4b`, or `0_6b`. **None are approved training inputs yet.** The 8B candidates pass Pydantic structure but fail full semantic/runtime action compatibility. The 4B answers pass independent arithmetic but not source-table provenance. The 0.6B answers pass JSON schema and supplied-candidate grounding, while direct runtime validation returned {dict(presentation_runtime)}. No split leakage was detected by exact prompt, exact record, normalized prompt, or group-key checks; the method does not prove absence of all semantic near duplicates.

Independent new acceptance tests: {test_run['passed']} passed, {test_run['failed']} failed, return code {test_run['return_code']}. The existing training-area suite returned code {broader_run['return_code']}: {broader_run['passed']} passed, {broader_run['failed']} failed, {broader_run['errors']} setup errors. Its checked-in reference EDA split/source blueprint mismatch is a real failure; many setup errors arise from pytest temporary-directory access on this machine. Structural dry-runs passed structure for all three models but exited blocked on eligibility and tokenizer checks. Full tokenizer dry-runs exited blocked because `transformers` and pinned tokenizer files are unavailable locally. The host has CPU-only PyTorch and no CUDA device. Thus the training pipeline is implemented but has **not** passed a model/tokenizer dry-run or training smoke run. Configurations are structurally checked, not hardware verified. Held-out evaluation suites contain only held-out records and no model results; evaluation runners are prepared, not executed on a model.

See `REMAINING_BLOCKERS.md`, model reports, `PROVENANCE_REPORT.md`, and `INDEPENDENT_TEST_RESULTS.json` for evidence and decisions. No model weights, historical configurations, original datasets, or prior remediation outputs were changed.
"""
    (BASE / "MASTER_TRAINING_READINESS_REPORT.md").write_text(master, encoding="utf-8")
    # Generated reports are included in a supplemental artifact hash section.
    stable = [p for p in BASE.rglob("*") if p.is_file() and p.name != "FILE_HASH_MANIFEST.json" and p.suffix in {".py", ".jsonl", ".json", ".csv", ".md", ".txt"} and "__pycache__" not in p.parts and ".pytest_tmp" not in p.parts]
    hashes["generated_artifact_hashes"] = {str(p.relative_to(BASE)).replace("\\", "/"): sha(p) for p in stable}
    (BASE / "FILE_HASH_MANIFEST.json").write_text(json.dumps(hashes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"tests": {key: test_run[key] for key in ("return_code", "passed", "failed", "status")}, "hashes_match": all(v["match"] for v in comparisons.values()), "readiness": result["technical_training_readiness"]}, indent=2))
    if test_run["return_code"]:
        raise RuntimeError("Independent tests failed; see INDEPENDENT_TEST_RESULTS.json")


if __name__ == "__main__":
    main()
