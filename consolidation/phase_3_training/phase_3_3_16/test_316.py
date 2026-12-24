import ast
import copy
import hashlib
import importlib.util
import json
import math
import types
from pathlib import Path
import pytest

R=Path(__file__).resolve().parent

def module():
    spec=importlib.util.spec_from_file_location('phase316_runtime',R/'runtime.py')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    return m

def config():return json.loads((R/'baseline_metadata'/'config.json').read_bytes())

def evidence():return copy.deepcopy(json.loads((R/'baseline_evidence'/'SAVED_OUTPUTS.json').read_bytes())['15'])

def bound_config():
    cfg=config();e=evidence()
    cfg['_dataset_manifest_sha256']=e['dataset_manifest_sha256'];cfg['_config_sha256']=e['config_sha256']
    return cfg

@pytest.mark.parametrize('mechanism,key',[('DIRECT_WARMUP_RATIO','warmup_ratio'),('WARMUP_STEPS_FLOAT_RATIO','warmup_steps')])
def test_config_not_mutated_and_ratio_not_steps(monkeypatch,mechanism,key):
    m=module();cfg=config();before=copy.deepcopy(cfg)
    monkeypatch.setattr(m,'inspect_training_api',lambda:dict(status='PASS_STATIC_ONLY',warmup_mechanism=mechanism))
    assert m.warmup_api_kwargs(cfg)=={key:0.03}
    assert cfg==before

@pytest.mark.parametrize('ratio',[None,True,0,1.0,-.03,float('nan'),float('inf'),'0.03'])
def test_invalid_warmup_denied(ratio):
    m=module();cfg=config();cfg['warmup_ratio']=ratio
    with pytest.raises(PermissionError):m.warmup_api_kwargs(cfg)

@pytest.mark.parametrize('report',[{'status':'BLOCKED'},{'status':'PASS_STATIC_ONLY','warmup_mechanism':'UNKNOWN'}])
def test_unknown_warmup_fails_closed(monkeypatch,report):
    m=module();monkeypatch.setattr(m,'inspect_training_api',lambda:report)
    with pytest.raises(PermissionError):m.warmup_api_kwargs(config())

def installed_source_gate(monkeypatch,m,version='5.20.2',alter=False):
    monkeypatch.setattr(m,'_phase315_inspect_training_api',lambda:dict(status='BLOCKED',transformers_version=version,missing_training_arguments=['warmup_ratio'],missing_trainer_arguments=[],constructed_objects=0))
    monkeypatch.setattr(m.package_metadata,'distribution',lambda name:types.SimpleNamespace(locate_file=lambda name:R/'api_source'/Path(name).name))
    if alter:
        original=m.digest
        monkeypatch.setattr(m,'digest',lambda path:'0'*64 if Path(path).name=='training_args.py' else original(path))

def test_exact_5202_source_recognized_without_training_imports(monkeypatch):
    m=module();installed_source_gate(monkeypatch,m)
    import builtins
    original=builtins.__import__
    def guard(name,*args,**kwargs):
        if name.split('.')[0] in ('transformers','peft','torch','datasets'):raise AssertionError('Training import')
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',guard)
    report=m.inspect_training_api()
    assert report['status']=='PASS_STATIC_ONLY'
    assert report['raw_missing_training_arguments']==['warmup_ratio']
    assert report['warmup_mechanism']=='WARMUP_STEPS_FLOAT_RATIO'
    assert m.warmup_api_kwargs(config())=={'warmup_steps':.03}

def test_modified_5202_source_blocked(monkeypatch):
    m=module();installed_source_gate(monkeypatch,m,alter=True)
    assert m.inspect_training_api()['status']=='BLOCKED'
    with pytest.raises(PermissionError):m.warmup_api_kwargs(config())

def test_unknown_version_stays_blocked(monkeypatch):
    m=module();installed_source_gate(monkeypatch,m,version='5.21.0')
    assert m.inspect_training_api()['status']=='BLOCKED'

@pytest.mark.parametrize('steps',[0,1,2,33,34,100,101,1000,12345])
def test_actual_warmup_method_matches_original_semantics(steps):
    m=module();source=(R/'api_source'/'training_args.py').read_text(encoding='utf8')
    tree=ast.parse(source);klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='TrainingArguments')
    method=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=='get_warmup_steps')
    scope={'math':math};exec(compile(ast.Module(body=[method],type_ignores=[]),'actual get_warmup_steps','exec'),scope)
    # Execute the exact installed pure method with a namespace, never a TrainingArguments instance.
    actual=scope['get_warmup_steps'](types.SimpleNamespace(warmup_steps=.03),steps)
    assert actual==m.expected_warmup_steps(config(),steps)==math.ceil(steps*.03)

def test_expected_total_steps_from_actual_trainer_method():
    source=(R/'api_source'/'trainer.py').read_text(encoding='utf8');tree=ast.parse(source)
    klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Trainer')
    method=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=='set_initial_training_values')
    method=copy.deepcopy(method);method.returns=None
    for arg in method.args.args:arg.annotation=None
    scope={'math':math,'has_length':lambda value:hasattr(value,'__len__'),'sys':types.SimpleNamespace(maxsize=2**63-1)}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),'actual step accounting','exec'),scope)
    cfg=config();dataloader=range(270) # length-only mock, no dataset generation
    args=types.SimpleNamespace(max_steps=-1,gradient_accumulation_steps=cfg['gradient_accumulation_steps'],num_train_epochs=cfg['epochs'])
    surrogate=types.SimpleNamespace(get_total_train_batch_size=lambda args:8,get_sp_size=lambda:1,num_examples=lambda loader:270)
    values=scope['set_initial_training_values'](surrogate,args,dataloader)
    assert values[-1]==34 and module().expected_warmup_steps(cfg,values[-1])==2

def cosine_lambda():
    tree=ast.parse((R/'api_source'/'optimization.py').read_text(encoding='utf8'))
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_get_cosine_schedule_with_warmup_lr_lambda')
    scope={'math':math};exec(compile(ast.Module(body=[node],type_ignores=[]),'actual cosine lambda','exec'),scope)
    return scope[node.name]

@pytest.mark.parametrize('total',[34,100,101,1000])
def test_actual_cosine_warmup_schedule_preserved(total):
    fn=cosine_lambda();warmup=module().expected_warmup_steps(config(),total)
    for step in range(total+1):
        expected=step/max(1,warmup) if step<warmup else max(0.,.5*(1.+math.cos(math.pi*(step-warmup)/max(1,total-warmup))))
        assert fn(step,num_warmup_steps=warmup,num_training_steps=total,num_cycles=.5)==pytest.approx(expected)

def test_trainer_scheduler_uses_warmup_method():
    source=(R/'api_source'/'trainer.py').read_text(encoding='utf8');tree=ast.parse(source)
    klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Trainer')
    method=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=='create_scheduler')
    calls=[n for n in ast.walk(method) if isinstance(n,ast.Call)]
    call=next(n for n in calls if ast.unparse(n.func)=='get_scheduler')
    kw={k.arg:ast.unparse(k.value) for k in call.keywords}
    assert kw['num_warmup_steps']=='self.args.get_warmup_steps(num_training_steps)'

@pytest.mark.parametrize('single',[False,True])
def test_inference_evidence_never_claims_training(tmp_path,single):
    m=module();e=evidence()
    if single:
        e['device_map']={'model':0}
        e['memory_after_load']['devices']=e['memory_after_load']['devices'][:1]
    m.write_json(tmp_path/'gpu_forward.json',e)
    result=m.feasibility(bound_config(),tmp_path)
    assert result['inference_multi_gpu_status']==('INFERENCE_SINGLE_GPU_VERIFIED' if single else 'INFERENCE_MULTI_GPU_VERIFIED')
    assert result['training_multi_gpu_status']=='TRAINING_MULTI_GPU_UNVERIFIED'
    assert result['backward_status']=='BACKWARD_PASS_UNTESTED'
    assert result['optimizer_memory_status']=='OPTIMIZER_MEMORY_UNTESTED'
    assert result['devices']==e['memory_after_load']['devices']
    assert result['training_authorized'] is False and result['training_fit']=='UNVERIFIED'
    assert 'unified_vram' not in result

@pytest.mark.parametrize('field,value',[('model_id','wrong'),('revision','wrong'),('dataset_manifest_sha256','wrong'),('config_sha256','wrong'),('trainable_parameters',1),('optimizer_steps',1),('trainable_parameters',False),('optimizer_steps',False),('cleanup_status','FAIL')])
def test_invalid_inference_evidence_not_verified(tmp_path,field,value):
    m=module();e=evidence();e[field]=value;m.write_json(tmp_path/'gpu_forward.json',e)
    assert m.feasibility(bound_config(),tmp_path)['inference_status']=='BLOCKED_INVALID_EVIDENCE'

def test_no_evidence_no_inference_claim(tmp_path):
    assert module().feasibility(bound_config(),tmp_path)['inference_status']=='NOT_RUN'

def test_stale_wording_absent_in_corrected_definitions():
    source=(R/'runtime.py').read_text(encoding='utf8')
    assert 'Two-device placement is not implemented' not in source
    assert 'single CUDA:0; no DDP or automatic multi-device map' not in source

@pytest.mark.parametrize('change',['model','dataset','unapproved','record_hash','held_out','missing_review'])
def test_evaluation_register_rejected(tmp_path,change):
    m=module();folder=R/'kaggle_inputs'/'8b';cfg,_,sets=m.load_package(folder,'8b',m.digest(folder/'manifest.json'))
    register=dict(human_approved=True,review_reference='TEST_ONLY_NOT_AN_APPROVAL',model_key='8b',model_id=cfg['model_id'],revision=cfg['revision'],dataset_manifest_sha256=cfg['_dataset_manifest_sha256'],config_sha256=cfg['_config_sha256'],records=[dict(split='validation',line=1,record_sha256=hashlib.sha256((folder/'validation.jsonl').read_bytes().splitlines()[0]).hexdigest())])
    if change=='model':register['model_id']='wrong'
    elif change=='dataset':register['dataset_manifest_sha256']='0'*64
    elif change=='unapproved':register['human_approved']=False
    elif change=='record_hash':register['records'][0]['record_sha256']='0'*64
    elif change=='held_out':register['records'][0]['split']='held_out'
    elif change=='missing_review':register['review_reference']=''
    p=tmp_path/'test_rejected_register.json';m.write_json(p,register)
    with pytest.raises(PermissionError):m.approved_evaluation_records(cfg,sets,p,m.digest(p))

def test_installed_introspection_receipt():
    receipt=json.loads((R/'INSTALLED_API_INTROSPECTION.json').read_bytes())
    assert receipt['version']=='5.20.2' and not receipt['has_warmup_ratio'] and receipt['has_warmup_steps']
    assert 'warmup_steps:' in receipt['signature'] and 'warmup_ratio:' not in receipt['signature']
    assert receipt['constructed_objects']==0 and receipt['trainer_imported'] is False
    assert receipt['source_sha256']==json.loads((R/'API_SOURCE_PINS.json').read_bytes())
