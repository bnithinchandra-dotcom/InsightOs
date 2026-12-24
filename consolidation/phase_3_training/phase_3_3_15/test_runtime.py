import copy,hashlib,importlib.util,json,shutil,sys,types,uuid
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parent
def runtime():
    spec=importlib.util.spec_from_file_location('runtime_'+uuid.uuid4().hex,ROOT/'runtime.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

@pytest.mark.parametrize('key',['8b','4b','0_6b'])
def test_missing_approved_register_blocks_generation_without_calling_model(key):
    m=runtime();cfg=json.loads((ROOT/'kaggle_inputs'/key/'config.json').read_bytes())
    class Model:
        def generate(self,*a,**kw):raise AssertionError('Unapproved evaluation was generated')
    result=m.profile_generation(Model(),None,None,cfg,{})
    assert result['status']=='BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER' and result['generated_tokens']==0
    assert result['artifact']==f'approved_evaluation_{key}.json'

@pytest.mark.parametrize('key',['8b','4b','0_6b'])
def test_changed_protected_bytes_detected_even_under_optimized_python(key):
    m=runtime();source=ROOT/'kaggle_inputs'/key;target=ROOT/'.test_evidence'/uuid.uuid4().hex/key
    before=m.digest(source/'train.jsonl');shutil.copytree(source,target,ignore=shutil.ignore_patterns('__pycache__'))
    with (target/'train.jsonl').open('ab') as f:f.write(b'\n')
    with pytest.raises(PermissionError):m.load_package(target,key,m.digest(source/'manifest.json'))
    assert m.digest(source/'train.jsonl')==before

@pytest.mark.parametrize('key,mapping,valid',[('8b',{'a':0,'b':1},True),('8b',{'a':0},False),('8b',{'a':0,'b':'cpu'},False),('8b',{'a':0,'b':'disk'},False),('4b',{'a':0},True),('4b',{'a':1},False),('0_6b',{'a':'cuda:0'},True),('0_6b',{'a':0,'b':1},False)])
def test_model_specific_device_maps(key,mapping,valid):
    m=runtime()
    if valid:m.check_device_map({'model_key':key},mapping)
    else:
        with pytest.raises(RuntimeError):m.check_device_map({'model_key':key},mapping)

@pytest.mark.parametrize('mutation',['none','disabled','wrong_type','no_double','wrong_dtype','no_config'])
def test_loaded_quantization_is_verified_not_assumed(mutation):
    m=runtime();quant=dict(bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype='float16')
    model=types.SimpleNamespace(is_loaded_in_4bit=True,config=types.SimpleNamespace(quantization_config=quant))
    if mutation=='disabled':model.is_loaded_in_4bit=False
    if mutation=='wrong_type':quant['bnb_4bit_quant_type']='fp4'
    if mutation=='no_double':quant['bnb_4bit_use_double_quant']=False
    if mutation=='wrong_dtype':quant['bnb_4bit_compute_dtype']='bfloat16'
    if mutation=='no_config':model.config.quantization_config=None
    if mutation=='none':assert m.verify_nf4_model(model)['double_quant'] is True
    else:
        with pytest.raises(RuntimeError):m.verify_nf4_model(model)

@pytest.mark.parametrize('key',['8b','4b','0_6b'])
def test_preflight_failure_exports_failure_and_blocks_construction(key,monkeypatch):
    m=runtime();folder=ROOT/'kaggle_inputs'/key;cfg,manifest,sets=m.load_package(folder,key,m.digest(folder/'manifest.json'))
    output=ROOT/'.test_evidence'/uuid.uuid4().hex;output.mkdir(parents=True);m.write_json(output/'environment.json',dict(test_only=True))
    torch=types.ModuleType('torch');torch.cuda=types.SimpleNamespace(is_available=lambda:True,device_count=lambda:2,empty_cache=lambda:None)
    monkeypatch.setitem(sys.modules,'torch',torch)
    monkeypatch.setattr(m,'gpu_memory',lambda stage,output:dict(devices=[dict(device=0,allocated_bytes=0)],test_only=True))
    def fail(cfg):raise RuntimeError('Instrumented inference loading failure')
    monkeypatch.setattr(m,'load_inference_model',fail)
    with pytest.raises(RuntimeError,match='Instrumented'):m.run_inference_preflight(cfg,None,{},output)
    evidence=json.loads((output/'gpu_forward.json').read_bytes())
    assert evidence['status']=='FAIL' and m._INFERENCE_ACTIVE is False
    approval={k:True for k in ('explicit_owner_training_authorization','dataset_approved','dataset_policy_approved','synthetic_dataset_approved','gpu_preflight_reviewed','pilot_contract_reviewed')}
    approval.update(dataset_manifest_sha256=m.digest(folder/'manifest.json'),config_sha256=m.digest(folder/'config.json'),gpu_preflight_sha256=m.digest(output/'gpu_forward.json'))
    with pytest.raises(PermissionError,match='GPU evidence'):m.prepare_trainable_model(True,approval,folder,cfg,m.digest(folder/'manifest.json'),output)

@pytest.mark.parametrize('text',['{','[]','{"contract_version":1.0,"finding_ids":[0]}','{"contract_version":true,"finding_ids":[0]}','{"contract_version":1,"finding_ids":[0,0]}','{"contract_version":1,"finding_ids":[999999]}','{"contract_version":1,"finding_ids":[NaN]}','{"contract_version":1,"contract_version":1,"finding_ids":[0]}'])
def test_analytics_validator_negative_unit_controls_not_model_evaluation(text):
    m=runtime();folder=ROOT/'kaggle_inputs/4b';row=json.loads((folder/'validation.jsonl').read_bytes().splitlines()[0])
    result=m.strict_production_score(folder,'4b',row,text)
    assert result['production_contract'] is False

@pytest.mark.parametrize('mutation',['truncated','missing_wrapper','invented_reference','altered_specification'])
def test_presentation_validator_binding_unit_controls(mutation):
    m=runtime();folder=ROOT/'kaggle_inputs/0_6b';row=json.loads((folder/'validation.jsonl').read_bytes().splitlines()[0]);target=json.loads(row['messages'][-1]['content'])
    if mutation=='truncated':text=row['messages'][-1]['content'][:-1]
    elif mutation=='missing_wrapper':text=json.dumps({'components':target['components']})
    elif mutation=='invented_reference':target['components'][0]['result_reference']='invented';text=json.dumps(target)
    else:target['components'][0]['specification']['data_mappings']['measure']='invented';text=json.dumps(target)
    result=m.strict_production_score(folder,'0_6b',row,text)
    assert result.get('production_contract') is False or result.get('generation_semantics') is False

def test_register_schema_is_not_an_approval_register():
    schema=json.loads((ROOT/'evaluation_register.schema.json').read_bytes())
    assert schema['properties']['human_approved']['const'] is True
    assert not list(ROOT.glob('approved_evaluation_*.json'))
    status=json.loads((ROOT/'evaluation_approval_status.json').read_bytes())
    assert all(v['status']=='BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER' for v in status.values())

@pytest.mark.parametrize('key',['8b','4b','0_6b'])
@pytest.mark.parametrize('approval',[False,'true',1,None])
def test_unapproved_or_nonboolean_register_rejected(key,approval):
    m=runtime();folder=ROOT/'kaggle_inputs'/key;cfg,_,sets=m.load_package(folder,key,m.digest(folder/'manifest.json'))
    output=ROOT/'.test_evidence'/uuid.uuid4().hex;output.mkdir(parents=True)
    # Test-only rejected approval metadata; no new evaluation/training record is created.
    record=dict(human_approved=approval,review_reference='TEST_REJECTION_ONLY',model_key=key,model_id=cfg['model_id'],revision=cfg['revision'],dataset_manifest_sha256=cfg['_dataset_manifest_sha256'],config_sha256=cfg['_config_sha256'],records=[dict(split='validation',line=1,record_sha256=hashlib.sha256((folder/'validation.jsonl').read_bytes().splitlines()[0]).hexdigest())])
    path=output/'rejected_register.json';m.write_json(path,record)
    with pytest.raises(PermissionError):m.approved_evaluation_records(cfg,sets,path,m.digest(path))

@pytest.mark.parametrize('key',['8b','4b','0_6b'])
def test_configurations_and_approval_defaults_unchanged(key):
    m=runtime();folder=ROOT/'kaggle_inputs'/key;cfg=json.loads((folder/'config.json').read_bytes())
    assert cfg['model_id']=={'8b':'Qwen/Qwen3-8B','4b':'Qwen/Qwen3-4B','0_6b':'Qwen/Qwen3-0.6B'}[key]
    assert cfg['lora']['rank']==(32 if key=='0_6b' else 16) and cfg['lora']['alpha']==(64 if key=='0_6b' else 32)
    assert cfg['training_authorized'] is False and json.loads((folder/'quality.json').read_bytes())['production_approved'] is False
