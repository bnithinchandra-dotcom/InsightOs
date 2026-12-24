"""Executable notebook stage tests; no real model/PEFT/Trainer/optimizer is constructed."""
import ast,builtins,json,sys,types,uuid
from pathlib import Path
import pytest
from test_hotfix import case,KEYS,ROOT

@pytest.mark.parametrize('entry',['prepare_trainable_model','create_trainer','train_authorized','export_and_reload'])
@pytest.mark.parametrize('failure',['disabled','owner','dataset','gpu_review','synthetic','evidence_hash','evidence_model','evidence_revision','evidence_manifest','evidence_config','evidence_status','environment','cleanup'])
def test_all_constructors_recheck_boundary(case,entry,failure):
    authorized=failure!='disabled'
    fields={'owner':'explicit_owner_training_authorization','dataset':'dataset_approved','gpu_review':'gpu_preflight_reviewed','synthetic':'synthetic_dataset_approved'}
    if failure=='synthetic' and case.key=='8b':
        case.runtime.authorize_stage(True,{k:v for k,v in case.approval.items() if k!='synthetic_dataset_approved'},case.folder,case.cfg,case.manifest,case.output)
        return  # positive authorization validation only
    if failure in fields:case.approval.pop(fields[failure])
    elif failure=='evidence_hash':case.approval['gpu_preflight_sha256']='wrong'
    elif failure.startswith('evidence_'):
        field={'evidence_model':'model_id','evidence_revision':'revision','evidence_manifest':'dataset_manifest_sha256','evidence_config':'config_sha256','evidence_status':'status'}[failure]
        case.evidence[field]='wrong'
        case.runtime.write_json(case.output/'gpu_forward.json',case.evidence)
        case.approval['gpu_preflight_sha256']=case.runtime.digest(case.output/'gpu_forward.json')
    elif failure in ('environment','cleanup'):
        case.evidence['environment_sha256' if failure=='environment' else 'cleanup_status']='wrong'
        case.runtime.write_json(case.output/'gpu_forward.json',case.evidence)
        case.approval['gpu_preflight_sha256']=case.runtime.digest(case.output/'gpu_forward.json')
    args=[authorized,case.approval,case.folder,case.cfg,case.manifest]
    args+= [case.output] if entry=='prepare_trainable_model' else [None,case.output] if entry=='export_and_reload' else [None,None,None,{},case.output]
    with pytest.raises(PermissionError):getattr(case.runtime,entry)(*args)


@pytest.mark.parametrize('key',KEYS)
def test_notebook_ast_boundary_and_preserved_hyperparameters(key):
    label={'8b':'8B','4b':'4B','0_6b':'0_6B'}[key]
    nb=json.loads((ROOT/'notebooks'/f'InsightOS_Qwen3_{label}_Training.ipynb').read_bytes())
    cells=[c for c in nb['cells'] if c['cell_type']=='code']
    scope={};exec(''.join(cells[0]['source']).rsplit("\nKEY='",1)[0],scope)
    module=ast.parse(''.join(cells[0]['source']).rsplit("\nKEY='",1)[0])
    functions={n.name:n for n in module.body if isinstance(n,ast.FunctionDef)}
    forbidden={'get_peft_model','prepare_model_for_kbit_training','LoraConfig','Trainer','TrainingArguments','backward','save_pretrained','prepare_trainable_model','create_trainer','train_authorized','export_and_reload'}
    def reachable(name,seen):
        if name in seen or name not in functions:return
        seen.add(name)
        for node in ast.walk(functions[name]):
            if isinstance(node,ast.Call):
                target=ast.unparse(node.func);assert target.split('.')[-1] not in forbidden,(name,target)
                reachable(target,seen)
    for name in ('load_inference_model','inference_forward_check','run_inference_preflight'):reachable(name,set())
    for cell in cells[1:8]:
        for node in ast.walk(ast.parse(''.join(cell['source']))):
            if isinstance(node,ast.Call):assert ast.unparse(node.func).split('.')[-1] not in forbidden
    for name in ('prepare_trainable_model','create_trainer','train_authorized','export_and_reload'):
        first=functions[name].body[0]
        assert isinstance(first,ast.Expr) and isinstance(first.value,ast.Call) and ast.unparse(first.value.func)=='authorize_stage'
    # The factory keeps the original exact TrainingArguments configuration call.
    call=next(n for n in ast.walk(module) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='TrainingArguments')
    baseline=json.loads((ROOT/'TRAINING_ARGUMENTS_BASELINE.json').read_bytes())['ast']
    original=ast.parse((ROOT/'baseline_evidence'/'ORIGINAL_RUNTIME.py').read_text(encoding='utf8'))
    old=next(n for n in ast.walk(original) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='TrainingArguments')
    assert ast.dump(old,include_attributes=False)==baseline
    assert sum(k.arg is None and ast.unparse(k.value)=='warmup_api_kwargs(cfg)' for k in call.keywords)==1
    call.keywords=[k for k in call.keywords if k.arg is not None]
    old.keywords=[k for k in old.keywords if k.arg!='warmup_ratio']
    assert ast.dump(call,include_attributes=False)==ast.dump(old,include_attributes=False)
    assert json.loads((ROOT/'kaggle_inputs'/key/'quality.json').read_bytes())['production_approved'] is False


@pytest.mark.parametrize('key',KEYS)
def test_execute_actual_pre_authorization_cells_with_instrumented_inference(key,monkeypatch):
    label={'8b':'8B','4b':'4B','0_6b':'0_6B'}[key]
    nb=json.loads((ROOT/'notebooks'/f'InsightOS_Qwen3_{label}_Training.ipynb').read_bytes());cells=[c for c in nb['cells'] if c['cell_type']=='code']
    code,bootstrap=''.join(cells[0]['source']).rsplit("\nKEY='",1)
    scope={};exec(code,scope)
    output=ROOT/'.test_evidence'/uuid.uuid4().hex;output.mkdir(parents=True)
    calls=[];params=[types.SimpleNamespace(requires_grad=True)]
    class Context:
        def __enter__(self):calls.append('inference_mode_enter')
        def __exit__(self,*args):calls.append('inference_mode_exit')
    class Tensor:
        shape=(1,3)
        def to(self,device):return self
    class Model:
        config=types.SimpleNamespace(model_type='qwen3',use_cache=False,quantization_config={'bnb_4bit_quant_type':'nf4','bnb_4bit_use_double_quant':True,'bnb_4bit_compute_dtype':'float16'})
        is_loaded_in_4bit=True
        hf_device_map={'embedding':0,'blocks':1} if key=='8b' else {'':0}
        device='cuda:0'
        def parameters(self):return iter(params)
        def requires_grad_(self,value):
            calls.append('freeze')
            for p in params:p.requires_grad=value
            return self
        def eval(self):calls.append('eval');return self
        def __call__(self,**kw):
            assert all(p.requires_grad is False for p in params)
            calls.append('forward');return types.SimpleNamespace(logits=types.SimpleNamespace(shape=(1,3,10)))
    def from_pretrained(*args,**kw):calls.append('inference_base_load');return Model()
    cuda=types.SimpleNamespace(is_available=lambda:True,device_count=lambda:2,reset_peak_memory_stats=lambda *args:None,
        synchronize=lambda *args:None,max_memory_allocated=lambda:123,max_memory_reserved=lambda:456,
        empty_cache=lambda:calls.append('empty_cache'),mem_get_info=lambda device:(16*1024**3,16*1024**3))
    torch=types.ModuleType('torch');torch.cuda=cuda;torch.float16='float16';torch.inference_mode=Context
    torch.isfinite=lambda value:types.SimpleNamespace(all=lambda:True)
    tf=types.ModuleType('transformers');tf.AutoModelForCausalLM=types.SimpleNamespace(from_pretrained=from_pretrained)
    tf.BitsAndBytesConfig=lambda **kw:kw
    hub=types.ModuleType('huggingface_hub');hub.snapshot_download=lambda *a,**kw:'mock-snapshot'
    monkeypatch.setitem(sys.modules,'torch',torch);monkeypatch.setitem(sys.modules,'transformers',tf);monkeypatch.setitem(sys.modules,'huggingface_hub',hub)
    class Weight:name='mock-weight'
    class Snapshot:
        def glob(self,pattern):return [Weight()]
    original_path=scope['Path'];original_digest=scope['digest']
    scope['Path']=lambda p:Snapshot() if p=='mock-snapshot' else original_path(p)
    scope['digest']=lambda p:'mock-weight-hash' if isinstance(p,Weight) else original_digest(p)
    def environment(path):scope['write_json'](Path(path)/'environment.json',dict(test_only=True));return dict(cuda_available=True)
    scope['environment']=environment
    scope['gpu_memory']=lambda stage,path:dict(stage=stage,devices=[dict(device=0)],test_only=True)
    scope['setup_dependencies']=lambda path:dict(test_only=True)
    scope['tokenize_records']=lambda *a,**kw:(None,lambda rows:dict(input_ids=Tensor(),attention_mask=Tensor()),{s:[dict(input_ids=[1,2,3])] for s in ('train','validation','held_out')},dict(splits={s:dict(records=1) for s in ('train','validation','held_out')}))
    original_import=builtins.__import__
    def guard(name,*a,**kw):
        if name.split('.')[0] in ('peft','datasets'):raise AssertionError('Training import reached during preflight')
        return original_import(name,*a,**kw)
    monkeypatch.setattr(builtins,'__import__',guard)
    # Only output-directory assignment is instrumented; execute the actual remaining cells.
    tree=ast.parse("KEY='"+bootstrap)
    for node in tree.body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='OUTPUT':node.value=ast.Call(func=ast.Name(id='Path',ctx=ast.Load()),args=[ast.Constant(str(output))],keywords=[])
    scope.update(LOCAL_NON_GPU_TEST=False,INPUT_OVERRIDE=str(ROOT/'kaggle_inputs'/key))
    exec(compile(ast.fix_missing_locations(tree),'bootstrap','exec'),scope)
    for cell in cells[1:8]:exec(''.join(cell['source']),scope)
    assert calls.count('inference_base_load')==1 and calls.count('forward')==2
    assert calls.index('freeze')<calls.index('forward')<calls.index('empty_cache')
    assert all(p.requires_grad is False for p in params)
    assert scope['TRAINING_AUTHORIZED'] is False
    report=json.loads((output/'gpu_forward.json').read_bytes())
    assert report['trainable_parameters']==0 and report['training_feasibility']=='NOT_TESTED' and report['cleanup_status']=='PASS'
    # Manual later-cell execution and fresh-kernel defaults deny before PEFT/Trainer imports.
    for cell_index in (8,9):
        with pytest.raises(PermissionError):exec(''.join(cells[cell_index]['source']),scope)
    exec(''.join(cells[10]['source']),scope)
    assert scope['RUN_TRAINING'] is False and scope['RUN_EXPORT'] is False
    assert len(cells)==11
    with pytest.raises(PermissionError):scope['load_model'](scope['cfg'])


@pytest.mark.parametrize('key',KEYS)
def test_actual_notebook_gate_precedes_instrumented_training_constructors(key,monkeypatch):
    label={'8b':'8B','4b':'4B','0_6b':'0_6B'}[key]
    nb=json.loads((ROOT/'notebooks'/f'InsightOS_Qwen3_{label}_Training.ipynb').read_bytes())
    bootstrap=next(c for c in nb['cells'] if c['cell_type']=='code')
    scope={};exec(''.join(bootstrap['source']).rsplit("\nKEY='",1)[0],scope)
    calls=[];gate=scope['authorize_stage']
    def recorded_gate(*args):calls.append('authorization');return gate(*args)
    scope['authorize_stage']=recorded_gate
    def forbidden_constructor(*args,**kwargs):calls.append('training_constructor');raise AssertionError('Training constructor reached')
    peft=types.ModuleType('peft')
    peft.LoraConfig=peft.get_peft_model=peft.prepare_model_for_kbit_training=forbidden_constructor
    tf=types.ModuleType('transformers');tf.AutoModelForCausalLM=types.SimpleNamespace(from_pretrained=forbidden_constructor)
    tf.Trainer=tf.TrainingArguments=forbidden_constructor
    monkeypatch.setitem(sys.modules,'peft',peft);monkeypatch.setitem(sys.modules,'transformers',tf)
    cfg=json.loads((ROOT/'kaggle_inputs'/key/'config.json').read_bytes())
    folder=ROOT/'kaggle_inputs'/key;manifest=scope['digest'](folder/'manifest.json')
    # A true run flag cannot stand in for the separate owner/dataset reviews.
    with pytest.raises(PermissionError):scope['prepare_trainable_model'](True,{},folder,cfg,manifest,ROOT)
    assert calls==['authorization']


@pytest.mark.parametrize('mode',['unbound','bound_frozen'])
def test_trainer_rejects_inference_or_unbound_model_before_imports(case,mode):
    model=types.SimpleNamespace()
    if mode=='bound_frozen':
        model._phase3312_identity=(case.manifest,case.runtime.digest(case.folder/'config.json'),case.cfg['model_id'],case.cfg['revision'])
        model.named_parameters=lambda:iter([('base.weight',types.SimpleNamespace(requires_grad=False))])
    with pytest.raises(PermissionError):
        case.runtime.create_trainer(True,case.approval,case.folder,case.cfg,case.manifest,model,None,None,{},case.output)


@pytest.mark.parametrize('field',['model_key','model_id','revision'])
def test_inference_identity_rejected_before_imports(case,field):
    case.cfg[field]='wrong'
    with pytest.raises(PermissionError):case.runtime.load_inference_model(case.cfg)
