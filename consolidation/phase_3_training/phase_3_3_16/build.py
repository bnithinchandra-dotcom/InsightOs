"""Targeted successor: preserve input ZIP and dataset manifests, patch only audited definitions."""
import ast
import hashlib
import json
import shutil
from pathlib import Path

R = Path(__file__).resolve().parent
P = R.parent / 'phase_3_3_15'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    baseline = json.loads((R / 'SOURCE_HASHES.json').read_bytes())
    for name, item in baseline['files'].items():
        if sha(Path(name)) != item['sha256']:
            raise RuntimeError('Historical baseline changed: ' + name)
    source = (P / 'runtime.py').read_text(encoding='utf8')
    tree = ast.parse(source)
    nodes = {n.name:n for n in tree.body if isinstance(n, ast.FunctionDef)}
    edits = []
    lines = source.splitlines(True)
    n = nodes['feasibility']
    edits.append((n.lineno-1,n.end_lineno,''))
    n = nodes['inspect_training_api']
    edits.append((n.lineno-1,n.lineno,lines[n.lineno-1].replace('def inspect_training_api(', 'def _phase315_inspect_training_api(')))
    for start,end,new in sorted(edits, reverse=True):
        lines[start:end] = [new]
    source = ''.join(lines)
    if source.count('warmup_ratio=0.03,') != 1:
        raise RuntimeError('Unexpected factory configuration')
    source = source.replace('warmup_ratio=0.03,', '**warmup_api_kwargs(cfg),')
    pins = json.loads((R/'API_SOURCE_PINS.json').read_bytes())
    source += '\nAPI_SOURCE_PINS = '+repr(pins)+'\n'+(R/'corrections.py').read_text(encoding='utf-8-sig')
    compile(source,'runtime.py','exec')
    (R/'runtime.py').write_text(source,encoding='utf8',newline='\n')
    metadata=dict(model_id='Qwen/Qwen3-8B',revision='b968826d9c46dd6066d109eabc6255188de91218',role='orchestrator',support_sha256=sha(R/'runtime.py'),dataset_zip_sha256=sha(P/'Kaggle_Input_8b.zip'),dataset_manifest_sha256=sha(P/'kaggle_inputs'/'8b'/'manifest.json'),training_authorized=False,training_api='SUPPORTED_EQUIVALENT_SOURCE_VERIFIED_KAGGLE_RECHECK_NOT_RUN',warmup_mapping='cfg.warmup_ratio -> warmup_steps float; ceil(total_steps * unchanged ratio)',new_kaggle_validation='NOT_RUN',training_multi_gpu='TRAINING_MULTI_GPU_UNVERIFIED',evaluation='BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER')
    (R/'CURRENT_RUNTIME_MANIFEST.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf8',newline='\n')
    # The model dataset ZIP is copied verbatim: no package identity/manifest churn.
    shutil.copy2(P/'Kaggle_Input_8b.zip',R/'Kaggle_Input_8b.zip')
    for name in ['config.json','manifest.json','dependency_manifest.json','runtime_manifest.json','quality.json','evaluation_register.schema.json']:
        target=R/'baseline_metadata'/name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(P/'kaggle_inputs'/'8b'/name,target)
    nb=json.loads((P/'notebooks'/'InsightOS_Qwen3_8B_Training.ipynb').read_bytes())
    first=next(c for c in nb['cells'] if c['cell_type']=='code')
    bootstrap='\nKEY=\''+''.join(first['source']).rsplit("\nKEY='",1)[1]
    first['source']=(source+bootstrap.replace('phase-3-3-15','phase-3-3-16')).splitlines(True)
    nb['cells'][0]['source']=['# InsightOS Qwen3 8B — Phase 3.3.16\n','Sections 1–8: inference-only preflight. Saved 3.3.15 Kaggle evidence proves two-T4 inference; this new build requires verification. Training and export remain disabled.\n']
    nb['cells'][11]['source']=['## 6 Stage A — Frozen inference and resource cleanup\n','Inference evidence does not establish training feasibility. Approved generation evaluation remains independent.\n']
    nb['cells'][17]['source']=['## 9 Stage B — Independent authorization (leave unexecuted)\n']
    nb['cells'][19]['source']=['## Stage C — Gated trainable construction (disabled; leave unexecuted)\n']
    nb['cells'][21]['source']=['## Stage C — Training and export remain disabled\n']
    nb['cells'][14]['source']=["if not LOCAL_NON_GPU_TEST:\n    print({'scope':'INFERENCE_ONLY', 'environment':'INFERENCE_DEPENDENCIES_VALIDATED', 'dataset':'INTEGRITY_VERIFIED_NOT_APPROVED', 'inference':'INFERENCE_FORWARD_VERIFIED' if INFERENCE_REPORT.get('status')=='PASS' else INFERENCE_REPORT.get('status'), 'generation':INFERENCE_REPORT.get('generation_evaluation',{}).get('status','NOT_RUN'), 'training':'TRAINING_UNAUTHORIZED'})\n    print('Detailed frozen inference evidence:',OUTPUT/'gpu_forward.json')\n"]
    # Preserve all working code cells except the support integration and readiness display.
    nb['cells'][16]['source']=["print(cfg)\nFEASIBILITY=feasibility(cfg,OUTPUT)\nprint(FEASIBILITY)\nprint('Training API compatibility:',inspect_training_api())\nprint('Evidence directory:',OUTPUT)\nprint('Generation requires an existing independently approved register. Training authorization remains false.')\n"]
    for c in nb['cells']:
        if c['cell_type']=='code':
            compile(''.join(c['source']),'notebook','exec')
            c['outputs']=[]
            c['execution_count']=None
    (R/'notebooks').mkdir(exist_ok=True)
    (R/'notebooks'/'InsightOS_Qwen3_8B_Training.ipynb').write_text(json.dumps(nb,indent=2)+'\n',encoding='utf8',newline='\n')
    print('Targeted support/notebook corrected; input ZIP, config, dataset and original manifests unchanged')

if __name__=='__main__':main()
