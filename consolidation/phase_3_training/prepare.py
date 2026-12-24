"""Reconcile archive rows, run production validators and build accepted-only packages."""
import hashlib
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
OLD = OUT.parent / "phase_2_3"
SOURCE = ROOT.parent / "Insightos Datasets"
sys.path.insert(0, str(ROOT / "backend"))
from app.agent.slim_orchestrator import SlimOrchestratorTurn
from app.agent.specialist_agents import AnalyticsInterpretationAssessment, AnalyticsAssessment, operation_objective_findings
from app.agent.tools import TOOL_DEFINITIONS
from app.agent.visualization_contract import validate_generation_plan, build_visualization_candidates
from pydantic import ValidationError

SPLITS = ("train", "validation", "held_out")
REVIEWED_HASH = "397324473bb4746f324a5e0b80ec50fa864366aff10ffed4be2051ff08b628d5"
TOOLS = {tool.name: tool.arguments_model for tool in TOOL_DEFINITIONS}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(obj):
    return digest(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode())


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()]


def write(path, obj):
    path.write_bytes((json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode())


def lines(path, items):
    path.write_bytes(b"".join((json.dumps(x, sort_keys=True, ensure_ascii=False) + "\n").encode() for x in items))


def inspect(model, row):
    reasons = []
    for i, message in enumerate(row["messages"]):
        if message["role"] != "assistant":
            continue
        try:
            target = json.loads(message["content"])
            if model == "8b":
                turn = SlimOrchestratorTurn.model_validate(target)
                for call in turn.tool_calls:
                    TOOLS[call.name].model_validate(call.arguments)
                reason = "review objective, evidence and decision"
                if turn.decision == "continue" and not (turn.tool_calls or turn.handoff_request):
                    reason = "continuation lacks actionable proposal; review intent"
            elif model == "4b":
                validator = AnalyticsInterpretationAssessment if "finding_ids" in target else AnalyticsAssessment
                validator.model_validate(target)
                reason = "original execution findings missing"
            else:
                context = json.loads(row["messages"][i-1]["content"])
                validate_generation_plan(target, context["visualization_candidates"])
                reason = "review objective and result source"
        except (ValueError, KeyError, TypeError) as exc:
            reason = getattr(exc, "code", None) or type(exc).__name__
            if isinstance(exc, ValidationError):
                reason = str(exc.errors()[0]["loc"]) + " " + exc.errors()[0]["type"]
        reasons.append([i, reason])
    return reasons


def example(key, instruction, context, answer, fixture):
    return {"id": key, "source_group": key, "fixture": fixture, "messages": [
        {"role": "system", "content": instruction},
        {"role": "user", "content": json.dumps(context, sort_keys=True)},
        {"role": "assistant", "content": json.dumps(answer, sort_keys=True)}]}


def synthetic(model):
    if model == "8b":
        args = {"project_id": 37}
        TOOLS["list_datasets"].model_validate(args)
        turn = SlimOrchestratorTurn(decision="continue", intent="List project datasets",
            plan=["Request the datasets available in the selected project."],
            tool_calls=[{"name":"list_datasets","arguments":args}], handoff_request=None,
            response="I will check the available datasets.", clarification_questions=[])
        return example("phase3-dataset-inventory", "Return one SlimOrchestratorTurn. Propose only registered tools.",
            {"request":"Which datasets are in my selected project?", "selected_project_id":37,
             "available_tools":{"list_datasets":TOOLS["list_datasets"].model_json_schema()}},
            turn.model_dump(), {"type":"synthetic","execution_state":"no result yet"})
    if model == "4b":
        values = [2, 3, 4, 19]
        objective = "Report the median duration."
        result = {"columns": [{"name": "duration", "statistics": {
            "median": statistics.median(values), "mean": statistics.mean(values)}}]}
        findings = operation_objective_findings("run_eda_analysis", result, objective)
        assert len(findings) == 1 and findings[0]["statistic"] == "median" and findings[0]["value"] == 3.5
        answer = AnalyticsInterpretationAssessment(contract_version=1, finding_ids=[0])
        return example("phase3-duration-median", "Select only supplied finding IDs relevant to the objective. Return contract_version and finding_ids.",
                       {"objective": objective, "findings": [dict(id=0, **findings[0])]}, answer.model_dump(),
                       {"type": "synthetic", "duration": values, "result": result})
    chart = {"chart_type": "horizontal_bar", "x_field": "region", "y_field": "units",
             "data": {"labels": ["West", "East"], "series": [{"name": "units", "values": [12, 7]}]}}
    provenance = {"dataset_id": 1, "file_id": 1, "source_fingerprint": identity(chart),
                  "result_type": "automatic_dashboard", "result_identity": "phase3-synthetic-regions"}
    candidate, = build_visualization_candidates([chart], {"region": "string", "units": "number"}, provenance)
    part = {k: candidate[k] for k in ("component_id", "specification", "result_reference")}
    plan = {"contract_name": "insightos.dashboard_visualization_plan", "contract_version": 1,
            "mode": "generate", "base_revision": None, "components": [part],
            "layout": [dict(chart_index=0, x=0, y=0, width=6, height=4)],
            "unsupported_requests": [], "edit_proposals": []}
    validate_generation_plan(plan, [candidate])
    return example("phase3-regional-units", "Select supplied chart candidates and return a generation plan.",
                   {"objective": "Rank regions by units.", "visualization_candidates": [dict(renderer=candidate["renderer"], **part)]},
                   plan, {"type": "synthetic", "chart": chart, "provenance": provenance})


def main():
    prior = {(x["model"], x["split"], x["line"]): x for x in rows(OLD / "10_final_reports/record_register.jsonl")}
    report = {}
    split_register = []
    for model in ("8b", "4b", "0.6b"):
        folder = OUT / "packages" / model
        folder.mkdir(parents=True, exist_ok=True)
        old = OLD / "closure/packages" / model.replace(".", "_") / "phase2_dataset"
        source = SOURCE / model
        archive_manifest = next(source.glob("dataset_manifest*"))
        lineage = {(r["split"], r["source_ordinal"]): r for r in rows(old / "source_identity_register.jsonl")}
        ledger, split_files = [], {}
        owners = defaultdict(dict)
        overlaps = defaultdict(set)
        for split in SPLITS:
            accepted = []
            original = rows(next(source.glob(split + "*.jsonl")))
            candidates = rows(old / (split + ".jsonl"))
            for ordinal, (raw, candidate) in enumerate(zip(original, candidates, strict=True), 1):
                ref = lineage[split, ordinal]
                assert identity(raw) == ref["source_sha256"] and identity(candidate) == ref["candidate_sha256"]
                item = prior[model, split, ordinal]
                assert item["original_id"] == ref["source_id"]
                for kind, key in (("id", ref["source_id"]), ("source_group", item["source_group"]),
                                  ("messages", identity(candidate["messages"]))):
                    if owners[kind].setdefault(key, split) != split:
                        overlaps[kind].add(key)
                checks = inspect(model, candidate)
                status = "AWAITING_SOURCE_RECOVERY" if model == "4b" else "QUARANTINED"
                entry = dict(id=ref["source_id"], split=split, ordinal=ordinal, source_group=item["source_group"],
                             source_sha256=identity(raw), candidate_sha256=identity(candidate), checks=checks, disposition=status)
                if model == "8b" and ref["source_id"] == "orch_execut_f00_b2b_procurement":
                    assert split == "train" and len(checks) == 1 and checks[0][1] == "review objective, evidence and decision"
                    corrected = json.loads(json.dumps(candidate))
                    corrected["messages"][0]["content"] = "Return one SlimOrchestratorTurn JSON object. Use supplied execution evidence and ask for missing requirements."
                    turn = SlimOrchestratorTurn.model_validate_json(corrected["messages"][-1]["content"])
                    assert turn.decision == "clarify" and len(turn.clarification_questions) == 2 and not turn.tool_calls
                    assert identity(candidate) == REVIEWED_HASH
                    corrected["source_group"] = item["source_group"]
                    accepted.append(corrected)
                    entry.update(disposition="CORRECTED_AND_ACCEPTED", accepted_sha256=identity(corrected),
                                 reason="Reviewed synthetic retention request. Profiling alone cannot establish retention. Questions resolve event coverage and cutoff. Corrected obsolete system envelope.")
                ledger.append(entry)
            if split == "train":
                fresh = synthetic(model)
                accepted.append(fresh)
                ledger.append(dict(id=fresh["id"], split=split, source_group=fresh["source_group"], disposition="ACCEPTED",
                                   accepted_sha256=identity(fresh), reason="New deterministic synthetic fixture; generated and validated separately from historical sources."))
            path = folder / (split + ".jsonl")
            lines(path, accepted)
            split_files[split] = dict(file=path.name, sha256=digest(path.read_bytes()), records=len(accepted), archive_records=len(original))
        lines(folder / "dispositions.jsonl", ledger)
        cfg = read(old / "training_config.json")
        cfg.update(tokenizer_id=cfg["model_id"], tokenizer_revision=cfg["revision"], padding_side="right",
                   dataset={s: s+".jsonl" for s in SPLITS}, seed=20261212, scheduler="cosine", warmup_ratio=0.03,
                   status="preparation_only", framework="transformers+peft", environment_file="../../requirements-kaggle.txt",
                   output_directory="artifacts/phase3/"+model, chat_template="verbatim tokenizer_config.json chat_template",
                   loss_policy="assistant JSON content and im_end only; right padding labels -100")
        write(folder / "training_config.json", cfg)
        manifest = dict(model=model, training_authorized=False, splits=split_files,
                        archive_manifest=archive_manifest.name, archive_manifest_sha256=digest(archive_manifest.read_bytes()),
                        files={p.name:digest(p.read_bytes()) for p in (folder/"training_config.json",folder/"dispositions.jsonl")})
        write(folder / "manifest.json", manifest)
        for split, info in split_files.items():
            split_register.append(dict(model=model, split=split, manifest_sha256=digest((folder/"manifest.json").read_bytes()), **info))
        report[model] = dict(dispositions=dict(Counter(r["disposition"] for r in ledger)),
                             cross_split_collisions={k:sorted(v) for k,v in overlaps.items()}, splits=split_files)
    lines(OUT / "split_register.jsonl", split_register)
    write(OUT / "audit_results.json", report)


if __name__ == "__main__":
    main()
