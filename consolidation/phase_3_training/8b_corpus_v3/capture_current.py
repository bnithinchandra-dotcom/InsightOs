"""Capture an independent synthetic ETL/EDA/report workflow with idempotent readback."""
import sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'8b_corpus_v2'))
from capture import account
dest=ROOT/'trace_current_cooling.json'
if dest.exists(): raise FileExistsError(dest)
import requests,secrets
s=requests.Session()
s.trust_env=False
s.headers['X-InsightOS-Request']='1'
auth=s.post('http://127.0.0.1:8005/api/v1/auth/register',json=dict(display_name='Synthetic current cooling',email=secrets.token_hex(12)+'@example.invalid',password=secrets.token_urlsafe(32)),timeout=15)
auth.raise_for_status()
s.headers['Cookie']='; '.join(c.name+'='+c.value for c in s.cookies)
events=[]
def req(method,path,**kw):
 r=s.request(method,'http://127.0.0.1:8005/api/v1'+path,timeout=60,**kw)
 data=r.json()
 events.append(dict(method=method,path=path,status=r.status_code,request=kw.get('json'),response=data))
 return data
p=req('POST','/projects',json={'name':'Phase33 current cooling'})['id']
d=req('POST',f'/projects/{p}/datasets',json={'name':'Synthetic cooling trials'})['id']
csv='trial,temperature,pressure\nA,10,21\nB,12,24\nC,14,29\nD,16,32\nE,18,37\n'
f=req('POST',f'/datasets/{d}/files',files={'file':('cooling.csv',csv,'text/csv')})['file']['id']
base=f'/datasets/{d}/files/{f}'
params=dict(schema_version=1,analysis_type='bivariate',table_index=0,selected_columns=['temperature','pressure'])
req('POST',base+'/eda',json=params)
req('POST',base+'/normalize')
a=req('POST',base+'/eda',json=params)
req('GET',base+f"/eda/{a['id']}")
proposal=dict(operation='generate_eda_evidence_report',parameters=dict(dataset_id=d,file_id=f,analysis_id=a['id']))
one=req('POST','/chat/analytics/executions',json=proposal)
two=req('POST','/chat/analytics/executions',json=proposal)
assert one['workflow_id']==two['workflow_id'] and one['result_sha256']==two['result_sha256']
req('GET','/chat/workflows/'+one['workflow_id'])
def clean(x):
 if isinstance(x,dict): return {k:clean(v) for k,v in x.items() if k not in {'storage_key','user_id','owner_user_id','email'}}
 if isinstance(x,list): return [clean(v) for v in x]
 return x
dest.write_text(json.dumps(clean(dict(source_group='current-cooling',split='train',csv=csv,source_sha256=hashlib.sha256(csv.encode()).hexdigest(),events=events)),indent=2)+'\n')
print('Captured',len(events),'events; report identity reused',one['workflow_id'])
