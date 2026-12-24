import ast,builtins,copy,json
from pathlib import Path
import pytest
import runtime_validation as rv
ROOT=Path(__file__).resolve().parent

def minimal_profile():
    records={k:dict(version=v,requires_dist=[],requires_python='>=3.10') for k,v in rv.OBSERVED_VERSIONS.items()}
    records.update({k:dict(version=v,requires_dist=[],requires_python='>=3.10') for k,v in [('jinja2','3.1.6'),('jsonschema','4.26.0'),('packaging','26.4')]})
    records['transformers']['requires_dist']=['huggingface-hub>=1.31.0,<3','tokenizers>=0.23.1,<0.24','safetensors>=0.8','torch>=2.6; extra == "torch"','jinja2>=3.1; extra == "chat-template"']
    return records

def test_observed_hf_profile_not_rejected_by_legacy_ranges():
    report=rv.dependency_report(minimal_profile())
    assert report['inference_blockers']==[] and report['training_blockers']==[]
    assert report['installation_policy']=='NO_AUTOMATIC_INSTALL_OR_DOWNGRADE'

@pytest.mark.parametrize('name,version',[('huggingface-hub','0.36.2'),('tokenizers','0.22.2'),('safetensors','0.7.0'),('torch','2.5.0'),('jinja2','3.0.0')])
def test_genuine_inference_dependency_conflict(name,version):
    records=minimal_profile();records[name]['version']=version
    assert rv.dependency_report(records)['inference_blockers']

@pytest.mark.parametrize('name',rv.INFERENCE_ROOTS)
def test_missing_inference_package_blocks(name):
    records=minimal_profile();records.pop(name)
    assert rv.dependency_report(records)['inference_blockers']

@pytest.mark.parametrize('name',rv.TRAINING_ROOTS)
def test_missing_training_package_does_not_block_inference(name):
    records=minimal_profile();records.pop(name);report=rv.dependency_report(records)
    assert not report['inference_blockers'] and report['training_blockers']

def test_unrelated_pip_consumer_conflict_not_inference_failure():
    records=minimal_profile();records['unrelated-kaggle-consumer']=dict(version='1',requires_dist=['torch==2.0'])
    assert not rv.dependency_report(records)['inference_blockers']

def test_datasets_fsspec_conflict_training_only():
    records=minimal_profile();records['datasets']['requires_dist']=['fsspec<=2026.2.0'];records['fsspec']=dict(version='2026.9.0',requires_dist=[])
    report=rv.dependency_report(records)
    assert not report['inference_blockers']
    assert any(r.get('dependency')=='fsspec' for r in report['training_blockers'])

@pytest.mark.parametrize('literal',[False,'true',1])
def test_environment_manifest_rejects_promotion_and_pooling(literal):
    from jsonschema import Draft202012Validator
    validator=Draft202012Validator(json.loads((ROOT/'environment_manifest.schema.json').read_bytes()))
    value=json.loads((ROOT/'environment_manifest.json').read_bytes());validator.validate(value)
    value['production_approved']=True
    assert list(validator.iter_errors(value))
    value['production_approved']=False;value['gpu_memory_pooling']=True
    assert list(validator.iter_errors(value))

def test_actual_downloaded_wheel_exposes_preserved_training_api_blocker():
    evidence=json.loads((ROOT/'wheel_api_evidence.json').read_bytes())
    args=evidence['transformers']['declarations']['transformers/training_args.py']['declarations']['TrainingArguments']['fields']
    assert sorted(set(rv.TRAINING_ARGUMENT_KEYWORDS)-set(args))==['warmup_ratio']
    assert 'processing_class' in evidence['transformers']['declarations']['transformers/trainer.py']['declarations']['Trainer']['methods']['__init__']
    report=json.loads((ROOT/'baseline_metadata'/'dependency_compatibility.json').read_bytes())
    assert report['training_api']['status']=='BLOCKED' and report['training_api']['hyperparameter_translation'] is False

@pytest.mark.parametrize('missing',[True,False])
def test_static_api_probe_never_imports_or_constructs_training(missing,monkeypatch):
    original=builtins.__import__
    def guard(name,*args,**kwargs):
        if name in ('transformers','torch','peft','datasets'):raise AssertionError('Training import during static API check')
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',guard)
    fields=[k for k in rv.TRAINING_ARGUMENT_KEYWORDS if not (missing and k=='warmup_ratio')]
    source='class TrainingArguments:\n'+''.join('    '+k+': object=None\n' for k in fields)
    trainer='class Trainer:\n    def __init__(self,model=None,args=None,train_dataset=None,eval_dataset=None,processing_class=None,data_collator=None,callbacks=None): pass\n'
    result=rv.api_report_from_source(source,trainer)
    assert result['status']==('BLOCKED' if missing else 'PASS_STATIC_ONLY') and result['constructed_objects']==0

def test_no_automatic_installer_in_executable_runtime():
    tree=ast.parse((ROOT/'runtime.py').read_text(encoding='utf8'))
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and ast.unparse(node.func)=='subprocess.run':
            assert not any(isinstance(c,ast.Constant) and c.value=='install' for c in ast.walk(node))

def test_metadata_sources_have_wheel_hashes_and_no_unreviewed_upgrade():
    evidence=json.loads((ROOT/'wheel_api_evidence.json').read_bytes())
    assert all(len(v['wheel_sha256'])==64 and v['wheel_url'].startswith('https://files.pythonhosted.org/') for v in evidence.values())
    assert rv.OBSERVED_VERSIONS['transformers']=='5.20.2' and rv.OBSERVED_VERSIONS['peft']=='0.21.2'

def test_actual_setup_preserves_packages_and_freezes_each_nf4_probe(monkeypatch):
    import importlib.util,sys,types,uuid
    spec=importlib.util.spec_from_file_location('env_probe_runtime',ROOT/'runtime.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    output=ROOT/'.test_evidence'/uuid.uuid4().hex;output.mkdir(parents=True)
    report=dict(dependencies=dict(inference_blockers=[],training_blockers=[],warnings=[]),training_api=dict(status='BLOCKED'))
    monkeypatch.setattr(m,'environment_compatibility',lambda:report)
    commands=[]
    def pip_check(command,**kw):commands.append(command);return types.SimpleNamespace(returncode=1,stdout='unrelated optional consumer conflict',stderr='')
    monkeypatch.setattr(m.subprocess,'run',pip_check)
    calls=[];layers=[]
    class Context:
        def __enter__(self):pass
        def __exit__(self,*args):pass
    class Layer:
        def __init__(self,*args,**kw):self.frozen=False;layers.append(self);assert kw['quant_type']=='nf4' and kw['compress_statistics'] is True
        def to(self,device):calls.append(device);return self
        def requires_grad_(self,value):self.frozen=value is False;return self
        def eval(self):return self
        def __call__(self,value):assert self.frozen;return object()
    torch=types.ModuleType('torch');torch.__version__='2.11.0+cu130';torch.version=types.SimpleNamespace(cuda='13.0');torch.float16='float16';torch.inference_mode=Context
    torch.cuda=types.SimpleNamespace(device_count=lambda:2,get_device_capability=lambda device:(7,5),empty_cache=lambda:None)
    torch.ones=lambda *args,**kw:object();torch.isfinite=lambda value:types.SimpleNamespace(all=lambda:True)
    bnb=types.ModuleType('bitsandbytes');bnb.nn=types.SimpleNamespace(Linear4bit=Layer)
    tf=types.ModuleType('transformers');tf.AutoConfig=types.SimpleNamespace(for_model=lambda name:types.SimpleNamespace(model_type='qwen3'))
    monkeypatch.setitem(sys.modules,'torch',torch);monkeypatch.setitem(sys.modules,'bitsandbytes',bnb);monkeypatch.setitem(sys.modules,'transformers',tf)
    original=m.importlib.import_module
    monkeypatch.setattr(m.importlib,'import_module',lambda name:types.ModuleType(name) if name in ('transformers','accelerate','bitsandbytes','safetensors','tokenizers','huggingface_hub','jinja2','jsonschema') else original(name))
    monkeypatch.setattr(sys,'platform','linux');monkeypatch.setattr(sys,'version_info',(3,13,16))
    result=m.setup_dependencies(output)
    assert calls==['cuda:0','cuda:1'] and all(layer.frozen for layer in layers)
    assert len(commands)==1 and commands[0][-2:]==['pip','check'] and all('install' not in command for command in commands)
    assert result['dependencies']['warnings'][0]['reason']=='global_pip_check_nonzero'
