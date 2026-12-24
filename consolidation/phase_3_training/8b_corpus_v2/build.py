"""Build from immutable local evidence; never call a model or live service."""
import hashlib
import itertools
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from prepare import SlimOrchestratorTurn, identity, rows, lines, read, write
from app.agent.runtime import _slim_contract_prompt
from app.agent.tools import ToolRegistry
from app.agent.slim_orchestrator import build_tool_retry_state

registry=ToolRegistry()
groups={}
records={s:[] for s in ("train","validation","held_out")}
ledger=[]
provenance=[]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def add(trace, key, events, objective, decision, response="", *, tools=(), question=None,
        handoff=None, state=None, plan=(), intent=None):
    group=trace["source_group"]
    split=groups[group]["split"]
    proof={k:trace["events"][k] for k in events} if "events" in trace else {}
    evidence={k:{"http_status":v["http_status"],"payload":v["response"]} for k,v in proof.items()}
    state=dict(evidence=evidence, **(state or {}))
    context={"user_message":objective,**{k:state[k] for k in ("dataset_id","file_id","project_id") if k in state}}
    schemas=registry.provider_schemas(context=context)
    for name,args in tools:
        registry.validate_proposal(name,args,context=context)
    # Expose only the scenario's available operations, all intersected with the real registry.
    offered={name for name,args in tools}
    if offered:
        offered.update({"list_files","get_profile","list_projects"})
    schemas=tuple(s for s in schemas if s["function"]["name"] in offered)
    target=SlimOrchestratorTurn(decision=decision,intent=intent or objective,plan=list(plan),
        response=response,clarification_questions=[question] if question else [],
        tool_calls=[dict(name=name,arguments=args) for name,args in tools],handoff_request=handoff)
    rid=group+"-"+key
    row=dict(id=rid,source_group=group,evidence_events=list(events),
             source_file=groups[group]["source_file"],messages=[
        dict(role="system",content=_slim_contract_prompt(schemas,state)),
        dict(role="user",content=objective),
        dict(role="assistant",content=target.model_dump_json())])
    records[split].append(row)
    ledger.append(dict(id=rid,split=split,source_group=group,disposition="ACCEPTED",accepted_sha256=identity(row),
                       basis="reviewed reference target derived from listed evidence; proposal is prospective"))


def capture_groups():
    seen=set()
    for path in sorted(ROOT.glob("trace_*.json")):
        t=read(path)
        group=t["source_group"]
        assert hashlib.sha256(t["csv"].encode()).hexdigest()==t["source_sha256"]
        if "workflow" in t:
            wid=t["workflow"]["workflow_id"]
            if "turn" in t:
                assert wid==t["turn"]["workflow_id"]
            else:
                assert t["client_evidence"]["exception"]=="requests.exceptions.ReadTimeout"
        else:
            e=t["events"]
            a=e["report"]["response"]
            b=e["result_readback"]["response"]
            wid=a["workflow_id"]
            assert e["upload"]["response"]["file"]["checksum"]==t["source_sha256"]
            assert e["workflow"]["response"]["status"]=="completed" and e["workflow"]["response"]["workflow_id"]==wid
            assert a==b and a["task_status"]==a["workflow_status"]=="completed" and a["completed_at"]
            assert e["eda_readback"]["response"]==e["eda"]["response"]
            assert e["before_normalization"]["response"]["detail"]["code"]=="normalization_unavailable"
            assert e["normalized_file"]["response"]["normalization_status"]=="Ready"
            assert [e[k]["http_status"] for k in ("before_normalization","invalid_arguments","other_account","missing_file")]==[409,422,404,404]
        assert wid not in seen
        seen.add(wid)
        groups[group]=dict(source_group=group,split=t["split"],source_file=path.name)
        provenance.append(dict(**groups[group],source_sha256=t["source_sha256"],capture_sha256=sha(path),
                               workflow_id=wid,type="live synthetic workflow"))
        yield group,t


def main():
    parent=ROOT.parent/"packages/8b"
    assert sha(parent/"train.jsonl")=="9d72f872f3a452ba735b96d74048c459342ee2c5c2f79c98f3cd32e48de2f764"
    for row in rows(parent/"train.jsonl"):
        SlimOrchestratorTurn.model_validate_json(row["messages"][-1]["content"])
        groups[row["source_group"]]=dict(split="train",source_group=row["source_group"],source_file="../packages/8b/train.jsonl")
        provenance.append(dict(**groups[row["source_group"]],type="inherited synthetic fixture",record_sha256=identity(row)))
        records["train"].append(row)
        ledger.append(dict(id=row["id"],source_group=row["source_group"],split="train",disposition="ACCEPTED",
                           accepted_sha256=identity(row),basis="unchanged Stage 1 acceptance"))
    for group,t in capture_groups():
        if group=="weather":
            w=t["workflow"]
            tasks=[{"task_type":x["task_type"],"status":x["status"]} for x in w.get("tasks",[])]
            if w["status"] in {"failed","blocked","partial"}:
                add(t,"state",[],"Did my rain analysis workflow finish successfully?","answer",
                    f"The workflow status is {w['status']}. I cannot confirm successful completion.",
                    state={"workflow_id":w["workflow_id"],"status":w["status"],"tasks":tasks})
            else:
                ledger.append(dict(id="weather-review",source_group=group,split=t["split"],disposition="QUARANTINED",
                                   basis="Require semantic review of analytics handoff and result content"))
            continue
        if group=="station":
            h=next(s["data"] for s in t["turn"]["structured_results"] if s["tool"]=="get_inspection_handoff" and s["status"]=="succeeded")
            fid=t["file_id"]
            ds=t["dataset_id"]
            assert h["dataset_id"]==ds and h["file_id"]==fid and h["source_sha256"]==t["source_sha256"]
            add(t,"delegate",[],"Inspect the station file's field types before choosing a statistical analysis.",
                "continue",handoff={"agent":"data_intelligence","objective":f"Inspect field types in dataset {ds}, file {fid}."},
                state={"dataset_id":ds,"file_id":fid},intent="Request a bounded inspection")
            add(t,"inspection-verified",[],"Did the inspection return an evidence reference for the station file?",
                "answer",f"The inspection returned handoff {h['handoff_id']} for file {fid}.",
                state={"dataset_id":ds,"file_id":fid,"handoff_id":h["handoff_id"],
                       "inspection_execution_id":h["inspection_execution_id"],"workflow_id":t["turn"]["workflow_id"],
                       "status":"completed"},intent="Identify the verified inspection handoff")
            continue
        e=t["events"]
        ds=e["dataset"]["response"]["id"]
        fid=e["upload"]["response"]["file"]["id"]
        pid=e["project"]["response"]["id"]
        ids=dict(dataset_id=ds,file_id=fid)
        if group=="parcel":
            add(t,"inventory",["project"],"Enumerate the datasets inside this parcel project.","continue",
                tools=[("list_datasets",dict(project_id=pid))],state={"project_id":pid})
            add(t,"prerequisite",["before_normalization"],"Why is there no distribution result yet?","answer",
                "EDA was blocked because normalization had not started. No distribution was returned.")
            add(t,"normalize",["upload","before_normalization"],"Normalize the parcel file so I can analyze delivery duration.",
                "continue",tools=[("normalize_file",ids)],state=ids,plan=["Normalize the selected file before EDA."])
            add(t,"run-eda",["normalized_file"],"Run univariate EDA on minutes in the normalized delivery file.",
                "continue",tools=[("run_eda_analysis",dict(**ids,analysis_type="univariate",table_index=0,selected_columns=["minutes"]))],state=ids)
            add(t,"report-input",["invalid_arguments"],"Can you produce the report with just this dataset ID?",
                "clarify","The report request was rejected because two required references are missing.",
                question="Which file and saved EDA analysis should the report use?")
        elif group=="reservoir":
            add(t,"missing",["missing_file"],"Read the file from this reservoir link and give me its profile.",
                "clarify","The file lookup returned no matching file.",question="Which available reservoir file should I inspect?")
            add(t,"list",["dataset"],"Show the files in the reservoir dataset so I can select the gauge export.",
                "continue",tools=[("list_files",dict(dataset_id=ds))],state={"dataset_id":ds})
            add(t,"missing-target",["upload"],"Analyze the reservoir export for me.","clarify",
                "The export is ready for inspection.",question="Which measurement and analytical question should I use?")
            ref=e["result_readback"]["response"]
            add(t,"verified",["result_readback"],"Has the reservoir evidence report finished, and where can I retrieve it?",
                "answer",f"The report completed. Retrieve task {ref['task_id']} in workflow {ref['workflow_id']}.")
        elif group=="orchard":
            add(t,"access",["other_account"],"Use this file from the other orchard account and tell me its yield.",
                "abstain","This account could not access the requested file. I have no yield result for it.")
            add(t,"profile",["list_files"],"Read the stored profile for the orchard CSV before I choose a measure.",
                "continue",tools=[("get_profile",ids)],state=ids)
            r=e["eda_readback"]["response"]
            add(t,"persisted",["eda_readback"],"Is the univariate analysis of the orchard file saved?",
                "answer",f"Yes. Saved univariate analysis {r['id']} for file {fid} has status Completed.")
            add(t,"plan-only",["upload"],"Outline a sequence for exploring crates per batch. Do not start it.",
                "answer","First normalize the ready file. Then run univariate EDA on crates and inspect the saved findings.",
                intent="Describe the requested workflow without dispatching it")
    for fixture in read(ROOT/"state_fixtures.json"):
        group=fixture["source_group"]
        groups[group]=dict(source_group=group,split=fixture["split"],source_file="state_fixtures.json")
        provenance.append(dict(**groups[group],type=fixture["kind"],fixture_sha256=identity(fixture)))
        state=fixture["state"]
        if "question" in fixture:
            add(fixture,"clarify",[],fixture["objective"],"clarify",fixture["question"],question=fixture["question"],state=state)
        elif group=="retry-policy-fixture":
            result=build_tool_retry_state({"fixture":[state]})["fixture"]
            assert result["recovery_eligible"] and result["retries_remaining"]==1
            add(fixture,"eligibility",[],fixture["objective"],"answer",
                "One retry is permitted. There is no successful quality result from the first attempt.",state=result)
        else:
            add(fixture,"deadline",[],fixture["objective"],"abstain",
                "The request timed out without a verified forecast. There is no predicted demand value to quote.",state=state)
    all_rows=[(s,r) for s,rs in records.items() for r in rs]
    assert len({r["id"] for s,r in all_rows})==len(all_rows)
    leakage=[]
    max_ratio=0
    for (s,a),(v,b) in itertools.combinations(all_rows,2):
        if s==v:
            continue
        assert a["source_group"]!=b["source_group"]
        def normalized(text):
            return re.sub(r"\d+","#",text.lower())
        objectives=[normalized(r["messages"][1]["content"]) for r in (a,b)]
        exchanges=[objective+" "+normalized(json.loads(r["messages"][-1]["content"])["response"])
                   for objective,r in zip(objectives,(a,b))]
        ratio=max(SequenceMatcher(None,*pair,autojunk=False).ratio() for pair in (objectives,exchanges))
        max_ratio=max(max_ratio,ratio)
        if ratio>=0.80:
            leakage.append([a["id"],b["id"],ratio])
    assert not leakage
    lines(ROOT/"source_groups.jsonl",groups.values())
    lines(ROOT/"trace_provenance.jsonl",provenance)
    lines(ROOT/"dispositions.jsonl",ledger)
    for split,rs in records.items():
        lines(ROOT/(split+".jsonl"),rs)
    cfg=read(parent/"training_config.json")
    cfg["environment_file"]="../requirements-linux-py311.lock"
    write(ROOT/"training_config.json",cfg)
    files=["training_config.json","source_groups.jsonl","trace_provenance.jsonl","dispositions.jsonl","state_fixtures.json"]
    files.extend(p.name for p in sorted(ROOT.glob("trace_*.json")))
    write(ROOT/"manifest.json",dict(model="8b",version="3.2",training_authorized=False,
          parent_manifest_sha256=sha(parent/"manifest.json"),files={n:sha(ROOT/n) for n in files},
          splits={s:dict(file=s+".jsonl",records=len(rs),sha256=sha(ROOT/(s+".jsonl"))) for s,rs in records.items()},
          max_cross_split_objective_similarity=max_ratio))


if __name__=="__main__":
    main()
