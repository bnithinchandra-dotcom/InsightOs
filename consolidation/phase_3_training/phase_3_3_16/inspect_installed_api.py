"""Isolated installed-class introspection: no instances, Trainer import, optimizer or scheduler."""
import ast,dataclasses,hashlib,inspect,json,math,sys,types
from pathlib import Path
R=Path(__file__).resolve().parent
if (R/'.api_target').is_dir():sys.path.insert(0,str(R/'.api_target'))
import transformers
from transformers import TrainingArguments
source=Path(inspect.getfile(TrainingArguments));trainer=source.parent/'trainer.py';opt=source.parent/'optimization.py'
report=dict(version=transformers.__version__,installed_package=str(source.parent),python=sys.version,signature=str(inspect.signature(TrainingArguments)),fields=[f.name for f in dataclasses.fields(TrainingArguments)],has_warmup_ratio=hasattr(TrainingArguments,'warmup_ratio'),has_warmup_steps=hasattr(TrainingArguments,'warmup_steps'),source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [source,trainer,opt]},get_warmup_steps_source=inspect.getsource(TrainingArguments.get_warmup_steps),constructed_objects=0,trainer_imported='transformers.trainer' in sys.modules)
report['warmup_results']={str(n):TrainingArguments.get_warmup_steps(types.SimpleNamespace(warmup_steps=.03),n) for n in [0,1,33,34,100,101,1000]}
if transformers.__version__ != '5.20.2':raise RuntimeError('Inspect the isolated 5.20.2 package, not the project installation')
import runtime
report['corrected_api_gate']=runtime.inspect_training_api()
cfg=json.loads((R/'baseline_metadata'/'config.json').read_bytes())
before=json.dumps(cfg,sort_keys=True)
report['factory_warmup_kwargs']=runtime.warmup_api_kwargs(cfg)
if json.dumps(cfg,sort_keys=True)!=before:raise RuntimeError('Configuration mutated')
if report['corrected_api_gate']['status']!='PASS_STATIC_ONLY':raise RuntimeError('Corrected API gate failed')
tree=ast.parse(trainer.read_text(encoding='utf8'));klass=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='Trainer')
for name in ['__init__','create_scheduler','set_initial_training_values']:
 node=next(x for x in klass.body if isinstance(x,ast.FunctionDef) and x.name==name)
 report[name+'_source']=ast.get_source_segment(trainer.read_text(encoding='utf8'),node)
(R/'INSTALLED_API_INTROSPECTION.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
print(json.dumps({k:report[k] for k in ['version','has_warmup_ratio','has_warmup_steps','warmup_results','constructed_objects','trainer_imported']},indent=2))
