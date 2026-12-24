"""Capture authenticated conversation/workflow readbacks for a synthetic inspection."""
import json
import hashlib
import sys
from capture import account, ROOT

group="weather" if "--analytics" in sys.argv else "station"
dest = ROOT/f"trace_{group}.json"
if dest.exists():
    raise FileExistsError(dest)
s=account()
api="http://127.0.0.1:8000/api/v1"
def call(method,path,**kwargs):
    r=s.request(method,api+path,timeout=210,allow_redirects=False,**kwargs)
    r.raise_for_status()
    return r.json()

pid=call("POST","/projects",json={"name":"Synthetic "+group})["id"]
ds=call("POST",f"/projects/{pid}/datasets",json={"name":group})["id"]
csv="station,visits\nNorth,3\nEast,7\nWest,5\n" if group=="station" else "hour,rain_mm\n1,2\n2,0\n3,6\n4,4\n"
f=call("POST",f"/datasets/{ds}/files",files={"file":(group+".csv",csv,"text/csv")})["file"]
if group=="weather":
    call("POST",f"/datasets/{ds}/files/{f['id']}/normalize")
cid=call("POST","/chat/conversations",json={"project_id":pid,"dataset_id":ds})["id"]
objective=("How many rows and columns are in this dataset?" if group=="station" else
           f"Run univariate EDA for rain_mm on file {f['id']} and interpret the mean from the verified result.")
turn=call("POST",f"/chat/conversations/{cid}/messages",json={"content":objective})
conversation=call("GET",f"/chat/conversations/{cid}")
workflow=call("GET","/chat/workflows/"+turn["workflow_id"])
def safe(obj):
    if isinstance(obj,list):
        return [safe(item) for item in obj]
    if isinstance(obj,dict):
        return {k:safe(v) for k,v in obj.items() if k not in
                {"owner_user_id","user_id","email","storage_key","artifact_path","content","final_response","assistant_text"}}
    return obj
trace=dict(source_group=group,split="train",csv=csv,source_sha256=hashlib.sha256(csv.encode()).hexdigest(),
           dataset_id=ds,file_id=f["id"],conversation_id=cid,objective=objective,
           messages=[{"id":m["id"],"role":m["role"]} for m in conversation["messages"]],
           turn=safe({k:turn[k] for k in ("workflow_id","execution_status","error_code","tool_activities","structured_results")}),
           workflow=safe(workflow))
dest.write_text(json.dumps(trace,indent=2)+"\n",encoding="utf8")
print(trace["turn"]["execution_status"],workflow.get("status"),len(trace["messages"]))
