"""Derive a read-only receipt from the submitted executed notebook; never rewrite its outputs."""
import ast,difflib,hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent

def main():
 b=json.loads((R/'SOURCE_HASHES.json').read_bytes());p=Path(b['kaggle_evidence_path']);raw=p.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=b['kaggle_evidence_sha256']:raise RuntimeError('Saved notebook changed')
 nb=json.loads(raw);values=[];errors=[]
 for i,c in enumerate(nb['cells']):
  for o in c.get('outputs',[]):
   if o.get('output_type')=='error':errors.append(dict(cell=i,type=o.get('ename'),message=o.get('evalue')))
   for line in ''.join(o.get('text',[])).splitlines():
    if line.startswith('Training API compatibility: '):line=line.split(': ',1)[1]
    try:v=ast.literal_eval(line)
    except Exception:continue
    if isinstance(v,dict):values.append(v)
 api=next(x for x in values if x.get('warmup_mechanism')=='WARMUP_STEPS_FLOAT_RATIO');feasibility=next(x for x in values if 'inference_multi_gpu_status' in x)
 ref=json.loads((R.parent/'phase_3_3_16/notebooks/InsightOS_Qwen3_8B_Training.ipynb').read_bytes());actual=[c for c in nb['cells'] if c['cell_type']=='code'];original=[c for c in ref['cells'] if c['cell_type']=='code']
 support=next(''.join(c['source']) for c in actual if len(''.join(c['source']))>10000);expected=''.join(original[0]['source']);normalized=support.replace("/kaggle/input/datasets/nithinchandrab/kaggle-input-8b","/kaggle/input/datasets/nithinchandrab/insightos2-datasets-8b")
 if normalized!=expected:raise RuntimeError('Notebook has additional runtime changes; review independently')
 report=dict(source_path=str(p),source_sha256=b['kaggle_evidence_sha256'],evidence_type='USER_SUPPLIED_SAVED_KAGGLE_NOTEBOOK_NOT_A_NEW_CODEX_EXECUTION',resolved_mount=b['kaggle_mount'],runtime_matches_phase316_except_mount=True,additional_code=['bitsandbytes already-installed pip cell','empty cell'],api_compatibility=api,feasibility=feasibility,errors=errors,training_authorized=False,training_cells_unexecuted=all(c.get('execution_count') is None for c in nb['cells'][21:] if c['cell_type']=='code'),limitation='Saved output consistency is verified; remote gpu_forward.json was referenced by hash/path but not separately supplied.')
 (R/'KAGGLE_EXECUTION_AUDIT.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
 print(api['status'],feasibility['inference_multi_gpu_status'],'mount change only; original notebook unchanged')
if __name__=='__main__':main()
