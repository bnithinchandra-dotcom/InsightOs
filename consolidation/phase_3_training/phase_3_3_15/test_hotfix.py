import builtins
import importlib.util
import json
import types
import uuid
import zipfile
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parent
BASELINE=json.loads((ROOT/'PRESERVATION_BASELINE.json').read_bytes())
KEYS=['8b','4b','0_6b']

@pytest.fixture(params=[(key,surface) for key in KEYS for surface in ('runtime','notebook','package')])
def case(request,monkeypatch):
    key,surface=request.param;folder=ROOT/'kaggle_inputs'/key
    if surface=='notebook':
        label={'8b':'8B','4b':'4B','0_6b':'0_6B'}[key]
        nb=json.loads((ROOT/'notebooks'/f'InsightOS_Qwen3_{label}_Training.ipynb').read_bytes())
        cell=next(c for c in nb['cells'] if c['cell_type']=='code')
        scope={};exec(''.join(cell['source']).rsplit("\nKEY='",1)[0],scope)
        runtime=types.SimpleNamespace(**scope)
    elif surface=='package':
        with zipfile.ZipFile(ROOT/f'Kaggle_Input_{key}.zip') as z:
            scope={};exec(z.read('authorization_hotfix.py'),scope)
        runtime=types.SimpleNamespace(**scope)
    else:
        path=ROOT/'runtime.py' if surface=='runtime' else folder/'authorization_hotfix.py'
        spec=importlib.util.spec_from_file_location('hotfix_'+uuid.uuid4().hex,path)
        runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
    cfg=json.loads((folder/'config.json').read_bytes());manifest=runtime.digest(folder/'manifest.json')
    output=ROOT/'.test_evidence'/uuid.uuid4().hex;output.mkdir(parents=True)
    evidence=dict(status='PASS',model_id=cfg['model_id'],revision=cfg['revision'],
                  dataset_manifest_sha256=manifest,config_sha256=runtime.digest(folder/'config.json'))
    runtime.write_json(output/'environment.json',dict(test_only=True))
    evidence.update(environment_sha256=runtime.digest(output/'environment.json'),preflight_kind='frozen_base_inference',trainable_parameters=0,training_feasibility='NOT_TESTED',cleanup_status='PASS')
    runtime.write_json(output/'gpu_forward.json',evidence)
    approval={k:True for k in ('explicit_owner_training_authorization','dataset_approved','dataset_policy_approved',
                               'synthetic_dataset_approved','gpu_preflight_reviewed','pilot_contract_reviewed')}
    approval.update(dataset_manifest_sha256=manifest,config_sha256=runtime.digest(folder/'config.json'),
                    gpu_preflight_sha256=runtime.digest(output/'gpu_forward.json'))
    imported=[];original=builtins.__import__
    def guard(name,*args,**kwargs):
        if name.split('.')[0] in ('datasets','transformers','torch','peft'):
            imported.append(name);raise RuntimeError('Trainer/optimizer import reached')
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',guard)
    yield types.SimpleNamespace(key=key,runtime=runtime,folder=folder,cfg=cfg,manifest=manifest,
                                output=output,evidence=evidence,approval=approval,imported=imported)
    assert imported==[], 'Training imports must not occur in any focused test'

def gate(c):c.runtime.require_authorization(True,c.folder,c.cfg,c.manifest,c.approval)
def train(c):c.runtime.train_authorized(True,c.approval,c.folder,c.cfg,c.manifest,None,None,None,{},c.output)

@pytest.mark.parametrize('field',['dataset_approved','dataset_policy_approved','explicit_owner_training_authorization',
                                 'gpu_preflight_reviewed','pilot_contract_reviewed'])
@pytest.mark.parametrize('mode',['missing','false','string','integer'])
def test_each_independent_approval_blocks_before_training(case,field,mode):
    if mode=='missing':case.approval.pop(field)
    else:case.approval[field]={'false':False,'string':'true','integer':1}[mode]
    with pytest.raises(PermissionError,match=field):gate(case)
    with pytest.raises(PermissionError,match=field):train(case)

@pytest.mark.parametrize('mode',['missing','false','string','integer'])
def test_synthetic_approval_by_model(case,mode):
    if mode=='missing':case.approval.pop('synthetic_dataset_approved')
    else:case.approval['synthetic_dataset_approved']={'false':False,'string':'true','integer':1}[mode]
    if case.key=='8b':gate(case)
    else:
        with pytest.raises(PermissionError,match='synthetic_dataset_approved'):gate(case)
        with pytest.raises(PermissionError,match='synthetic_dataset_approved'):train(case)

@pytest.mark.parametrize('mode',['missing','wrong'])
@pytest.mark.parametrize('field',['dataset_manifest_sha256','config_sha256'])
def test_incorrect_reviewed_hash(case,field,mode):
    case.approval.pop(field) if mode=='missing' else case.approval.update({field:'0'*64})
    with pytest.raises(PermissionError):gate(case)
    with pytest.raises(PermissionError):train(case)

@pytest.mark.parametrize('mode',['missing','wrong'])
def test_gpu_evidence_hash_blocks_trainer(case,mode):
    if mode=='missing':case.approval.pop('gpu_preflight_sha256')
    else:case.approval['gpu_preflight_sha256']='0'*64
    with pytest.raises(PermissionError,match='GPU evidence hash'):train(case)

@pytest.mark.parametrize('field',['status','model_id','revision','dataset_manifest_sha256','config_sha256'])
def test_gpu_evidence_identity_blocks_trainer(case,field):
    case.evidence[field]='wrong'
    case.runtime.write_json(case.output/'gpu_forward.json',case.evidence)
    case.approval['gpu_preflight_sha256']=case.runtime.digest(case.output/'gpu_forward.json')
    with pytest.raises(PermissionError,match='GPU evidence does not match'):train(case)

def test_independent_positive_gate_and_disabled_training(case):
    gate(case)  # authorization validation only; no training call on a valid fixture
    case.runtime.authorize_stage(True,case.approval,case.folder,case.cfg,case.manifest,case.output)
    case.runtime.validate_gpu_evidence(case.approval,case.folder,case.cfg,case.manifest,case.output)
    with pytest.raises(PermissionError):
        case.runtime.require_authorization(False,case.folder,case.cfg,case.manifest,case.approval)
    assert json.loads((case.folder/'quality.json').read_bytes())['production_approved'] is False

@pytest.mark.parametrize('field',['model_key','model_id','revision','learning_rate'])
def test_in_memory_identity_and_config_mismatch(case,field):
    case.cfg[field]='unknown'
    with pytest.raises(PermissionError):gate(case)
    with pytest.raises(PermissionError):train(case)

def test_missing_gpu_file(case):
    (case.output/'gpu_forward.json').unlink()
    with pytest.raises(PermissionError,match='GPU evidence hash'):train(case)

def test_run_switch_cannot_grant_approval(case):
    label={'8b':'8B','4b':'4B','0_6b':'0_6B'}[case.key]
    nb=json.loads((ROOT/'notebooks'/f'InsightOS_Qwen3_{label}_Training.ipynb').read_bytes())
    cells=[c for c in nb['cells'] if c['cell_type']=='code']
    scope=dict(require_authorization=case.runtime.require_authorization,authorize_stage=case.runtime.authorize_stage,OUTPUT=case.output,INPUT_ROOT=case.folder,
               cfg=case.cfg,EXPECTED_MANIFEST=case.manifest)
    with pytest.raises(PermissionError):
        exec(''.join(cells[8]['source']).replace('RUN_PILOT_TRAINING = False','RUN_PILOT_TRAINING = True'),scope)

@pytest.mark.parametrize('mode',['outside','incomplete','stale_identity'])
def test_recovery_evidence_denied_before_imports(case,mode,monkeypatch):
    checkpoint=case.output/'outside' if mode=='outside' else case.output/'checkpoints'/'test-only'
    if mode=='stale_identity':
        original=Path.is_file
        def fake_checkpoint_files(path):
            if path in (checkpoint/'trainer_state.json',checkpoint/'optimizer.pt'):return True
            return original(path)
        monkeypatch.setattr(Path,'is_file',fake_checkpoint_files)
    with pytest.raises(PermissionError,match='Recovery|recovery'):
        case.runtime.train_authorized(True,case.approval,case.folder,case.cfg,case.manifest,None,None,None,{},case.output,resume=checkpoint)

@pytest.mark.parametrize('key',KEYS)
def test_self_contained_preservation_packages_and_notebooks(key):
    import validate
    assert validate.validate()[key]=='PASS'

def test_historical_baseline_attestation():
    import hashlib
    source=json.loads((ROOT/'baseline_evidence/v1/PARENT_HASHES.json').read_bytes())
    assert source==BASELINE['historical_records']
    for name,digest in BASELINE['evidence_hashes'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest
