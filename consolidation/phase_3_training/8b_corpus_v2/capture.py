"""Capture fresh, owner-isolated HTTP evidence. Existing captures are immutable."""
import hashlib
import json
import secrets
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
SCENARIOS = {
    "train": ("parcel", "minutes", [13, 18, 21, 19, 14, 16]),
    "validation": ("reservoir", "litres", [211, 218, 224, 201, 193]),
    "held_out": ("orchard", "crates", [8, 19, 6, 23, 11, 26, 9]),
}


def account():
    session = requests.Session()
    session.trust_env = False
    session.headers["X-InsightOS-Request"] = "1"
    r = session.post("http://127.0.0.1:8000/api/v1/auth/register", timeout=20, json={
        "display_name":"Phase 3 synthetic fixture", "email":secrets.token_hex(12)+"@example.invalid",
        "password":secrets.token_urlsafe(32)})
    r.raise_for_status()
    # requests does not treat HTTP loopback as a secure cookie origin.
    # Replay only this test account's issued cookie, only to the fixed local API.
    session.headers["Cookie"] = "; ".join(c.name+"="+c.value for c in session.cookies)
    return session


def capture(split, scenario):
    group, column, values = scenario
    destination = ROOT / ("trace_"+group+".json")
    if destination.exists():
        raise FileExistsError(destination)
    client = account()
    csv = "batch,"+column+"\n"+"".join(f"{group}{i},{n}\n" for i,n in enumerate(values))
    trace = dict(split=split,source_group=group,source_type="controlled synthetic HTTP session",
                 csv=csv, source_sha256=hashlib.sha256(csv.encode()).hexdigest(),events={})
    def request(key, method, path, *, session=client, **kwargs):
        r = session.request(method,"http://127.0.0.1:8000/api/v1"+path,timeout=90,allow_redirects=False,**kwargs)
        data = r.json()
        safe = ("id","dataset_id","file_id","project_id","status","name","filename","checksum","normalization_status",
                "analysis_type","configuration_sha256","completed_at","workflow_id","task_id","execution_id",
                "task_status","workflow_status","result_sha256","parameters","detail","error","operation")
        def fields(obj):
            return {k:v for k,v in obj.items() if k in safe}
        projected = fields(data) if isinstance(data,dict) else [fields(x) for x in data]
        if isinstance(data,dict) and isinstance(data.get("file"),dict):
            projected["file"]=fields(data["file"])
        event = dict(method=method,path=path,http_status=r.status_code,response=projected,
                     response_sha256=hashlib.sha256(r.content).hexdigest())
        if "json" in kwargs:
            event["request"]=kwargs["json"]
        trace["events"][key]=event
        return data

    project = request("project","POST","/projects",json={"name":"Synthetic "+group})["id"]
    ds = request("dataset","POST",f"/projects/{project}/datasets",json={"name":group})["id"]
    request("inventory","GET",f"/projects/{project}/datasets")
    request("conversation","POST","/chat/conversations",json={"title":"Synthetic "+group,"project_id":project,"dataset_id":ds})
    base=f"/datasets/{ds}/files"
    uploaded=request("upload","POST",base,files={"file":(group+".csv",csv,"text/csv")})
    fid=uploaded["file"]["id"]
    path=base+f"/{fid}"
    request("list_files","GET",base)
    request("profile","GET",path+"/profile")
    params=dict(analysis_type="univariate",selected_columns=[column],schema_version=1,table_index=0)
    request("before_normalization","POST",path+"/eda",json=params)
    request("normalize","POST",path+"/normalize")
    request("normalized_file","GET",path)
    analysis=request("eda","POST",path+"/eda",json=params)
    if analysis.get("id"):
        aid=analysis["id"]
        request("eda_readback","GET",path+f"/eda/{aid}")
        arguments=dict(dataset_id=ds,file_id=fid,analysis_id=aid)
        result=request("report","POST","/chat/analytics/executions",json={
            "operation":"generate_eda_evidence_report","parameters":arguments})
        if result.get("workflow_id") and result.get("task_id"):
            wf="/chat/workflows/"+result["workflow_id"]
            request("workflow","GET",wf)
            request("result_readback","GET",wf+"/tasks/"+result["task_id"]+"/analytics-result")
    request("invalid_arguments","POST","/chat/analytics/executions",json={
        "operation":"generate_eda_evidence_report","parameters":{"dataset_id":ds}})
    request("missing_file","GET",base+"/2147483647")
    request("other_account","GET",path,session=account())
    destination.write_text(json.dumps(trace,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(group,[(k,v["http_status"]) for k,v in trace["events"].items()],flush=True)


if __name__=="__main__":
    for split,scenario in SCENARIOS.items():
        capture(split,scenario)
