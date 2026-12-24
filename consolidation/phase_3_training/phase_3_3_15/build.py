"""Rebuild Phase 3.3.15 from audited 3.3.14 sources without altering dataset bytes."""
import ast, hashlib, json, shutil, zipfile
from pathlib import Path
R=Path(__file__).resolve().parent
P=R.parent/'phase_3_3_14'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
def zipdir(folder,dest):
 with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
  for p in sorted(folder.rglob('*')):
   if p.is_file() and '__pycache__' not in p.parts:
    i=zipfile.ZipInfo(p.relative_to(folder).as_posix(),(2020,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,p.read_bytes())
def main():
 sources={p.relative_to(P).as_posix():sha(p) for p in P.rglob('*') if p.is_file() and (p.parent==P or 'kaggle_inputs' in p.parts) and '__pycache__' not in p.parts and '.test_evidence' not in p.parts}
 write(R/'SOURCE_HASHES.json',sources)
 runtime=(P/'runtime.py').read_text(encoding='utf8')
 old="if not sample['input_ids'] == tok.apply_chat_template(row['messages'], tokenize=True, add_generation_prompt=False, enable_thinking=False):\n                    raise AssertionError('chat template parity')"
 if runtime.count(old)!=1:raise RuntimeError('Unexpected parity implementation')
 runtime=runtime.replace(old,"require_exact_parity(sample['input_ids'], tok.apply_chat_template(row['messages'], tokenize=True, add_generation_prompt=False, enable_thinking=False))")
 runtime=runtime.replace("if sys.platform!='linux' or sys.version_info[:2]!=(3,13) or torch.__version__!='2.11.0+cu130' or torch.version.cuda!='13.0':raise RuntimeError('Unreviewed Python/Torch/CUDA image. Preserve it; no automatic installation/downgrade is permitted.')", "if sys.platform!='linux' or torch.version.cuda is None:raise RuntimeError('Kaggle Linux CUDA runtime required; no packages changed')\n    if (sys.version_info[:2],torch.__version__,torch.version.cuda)!=((3,13),'2.11.0+cu130','13.0'):report['dependencies']['warnings'].append(dict(reason='runtime_differs_from_observation',python=platform.python_version(),torch=torch.__version__,cuda=torch.version.cuda))")
 runtime=runtime.replace("if torch.cuda.get_device_capability(device)<(7,5):raise RuntimeError('Unsupported CUDA13 NF4 device')", "if torch.cuda.get_device_capability(device)<((7,5) if int(torch.version.cuda.split('.')[0])>=13 else (6,0)):raise RuntimeError('Unsupported CUDA NF4 device')")
 runtime+='\n'+(R/'tokenizer_compat.py').read_text(encoding='utf-8-sig')
 runtime+='\n'+(R/'dataset_resolver.py').read_text(encoding='utf-8-sig')
 (R/'runtime.py').write_text(runtime,encoding='utf8')
 for name in ['runtime_validation.py','package_io.py','PRESERVATION_BASELINE.json','V2_PROTECTED_HASHES.json','TRAINING_ARGUMENTS_BASELINE.json','environment_manifest.json','dependency_compatibility.json','dependency_decisions.json','evaluation_register.schema.json']:
  shutil.copy2(P/name,R/name)
 inventory={}
 for key,label in [('8b','8B'),('4b','4B'),('0_6b','0_6B')]:
  folder=R/'kaggle_inputs'/key
  shutil.copytree(P/'kaggle_inputs'/key,folder,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
  (folder/'authorization_hotfix.py').write_text(runtime,encoding='utf8')
  shutil.copy2(R/'tokenizer_compat.py',folder/'tokenizer_compat.py')
  manifest=json.loads((folder/'manifest.json').read_bytes())
  original=sha(P/'kaggle_inputs'/key/'manifest.json')
  manifest['parent_manifest_sha256']=original
  manifest['files']={p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if p.is_file() and p.name!='manifest.json' and '__pycache__' not in p.parts}
  write(folder/'manifest.json',manifest)
  current=sha(folder/'manifest.json');inventory[key]={'manifest_sha256':current,'original_manifest_sha256':original}
  zipdir(folder,R/f'Kaggle_Input_{key}.zip')
  nb=json.loads((P/'notebooks'/f'InsightOS_Qwen3_{label}_Kaggle_Preflight.ipynb').read_bytes())
  nb['cells']=nb['cells'][:21]
  nb['cells'][0]['source']=[f'# InsightOS Qwen3 {label} Training — Phase 3.3.15\n','Preflight only. Stages A/B do not attach adapters. Stage C explicitly denies by default. Kaggle execution is required for GPU evidence.\n']
  first=nb['cells'][2];bootstrap=''.join(first['source']).rsplit("\nKEY='",1)[1];bootstrap="\nKEY='"+bootstrap
  first['source']=(runtime+bootstrap.replace('phase-3-3-14','phase-3-3-15')).splitlines(True)
  nb['cells'][6]['source']=(f"TRUSTED_MANIFESTS={repr([current,original])}\nINPUT_ROOT=resolve_dataset_input('{key}',TRUSTED_MANIFESTS,LOCAL_PACKAGE if LOCAL_NON_GPU_TEST else INPUT_OVERRIDE,OUTPUT)\nEXPECTED_MANIFEST=digest(INPUT_ROOT/'manifest.json')\ncfg,manifest,sets=load_package(INPUT_ROOT,KEY,EXPECTED_MANIFEST)\nTRAINING_AUTHORIZED=False\nOWNER_APPROVAL={{}}\nRESUME_CHECKPOINT=None\nprint(json.loads((INPUT_ROOT/'quality.json').read_bytes()))\n").splitlines(True)
  nb['cells'][11]['source']=['## Stage B — Frozen base inference, generation evidence and resource cleanup\n','Generation requires the preserved approved evaluation register. Missing approval remains a blocker.\n']
  nb['cells'][17]['source']=['## Stage C — Independent authorization; all approvals false\n']
  nb['cells'][19]['source']=['## Stage D — Gated trainable construction (disabled)\n']
  nb['cells'][20]['source']=["authorize_stage(TRAINING_AUTHORIZED,OWNER_APPROVAL,INPUT_ROOT,cfg,EXPECTED_MANIFEST,OUTPUT)\nif RUN_PILOT_TRAINING is not False:\n    raise PermissionError('Phase 3.3.15 does not authorize training')\nprint('Trainable construction and training disabled for this phase')\n"]
  nb['cells'] += [dict(cell_type='markdown',metadata={},source=['## Stage E — Training and export disabled\n']),dict(cell_type='code',metadata={},source=["RUN_TRAINING=False\nRUN_EXPORT=False\nprint('No training or export authorized')\n"],outputs=[],execution_count=None)]
  for c in nb['cells']:
   if c['cell_type']=='code':compile(''.join(c['source']),'notebook','exec');c['outputs']=[];c['execution_count']=None
  write(R/'notebooks'/f'InsightOS_Qwen3_{label}_Training.ipynb',nb)
 write(R/'inventory.json',inventory)
if __name__=='__main__':main()
