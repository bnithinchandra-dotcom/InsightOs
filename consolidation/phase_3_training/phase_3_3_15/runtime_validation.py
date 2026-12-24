"""Read-only compatibility checks. No installers and no training-library imports."""
import ast
import importlib.metadata as package_metadata
import json
import platform
import sys
from pathlib import Path
from packaging.requirements import Requirement
from packaging.markers import default_environment
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name

OBSERVED_VERSIONS={'torch':'2.11.0+cu130','bitsandbytes':'0.49.2','transformers':'5.20.2','peft':'0.21.2','accelerate':'1.15.0','datasets':'4.8.5','safetensors':'0.8.0','tokenizers':'0.23.3','huggingface-hub':'1.33.0'}
INFERENCE_ROOTS=('torch','transformers','accelerate','bitsandbytes','safetensors','tokenizers','huggingface-hub','jinja2','jsonschema','packaging')
TRAINING_ROOTS=('peft','datasets')
TRAINING_ARGUMENT_KEYWORDS=('output_dir','num_train_epochs','per_device_train_batch_size','per_device_eval_batch_size','gradient_accumulation_steps','learning_rate','lr_scheduler_type','warmup_ratio','weight_decay','optim','fp16','bf16','gradient_checkpointing','gradient_checkpointing_kwargs','eval_strategy','save_strategy','logging_steps','save_total_limit','load_best_model_at_end','metric_for_best_model','greater_is_better','seed','data_seed','report_to','dataloader_num_workers','eval_accumulation_steps')

def installed_metadata():
    return {canonicalize_name(d.metadata['Name']):dict(version=d.version,requires_python=d.metadata.get('Requires-Python'),requires_dist=d.requires or []) for d in package_metadata.distributions()}

def dependency_report(records,marker_environment=None):
    records={canonicalize_name(k):v for k,v in records.items()}
    env=dict(default_environment(),**(marker_environment or {}))
    results=dict(inference_blockers=[],training_blockers=[],warnings=[],optional=['trl','unsloth','sentencepiece','torchvision','torchaudio','librosa','xformers'])
    for stage,roots in [('inference',INFERENCE_ROOTS),('training',TRAINING_ROOTS)]:
        queue=[(name,frozenset(('torch','chat-template')) if name=='transformers' else frozenset()) for name in roots];seen=set();problems=results[stage+'_blockers']
        while queue:
            name,extras=queue.pop();name=canonicalize_name(name)
            if (name,extras) in seen:continue
            seen.add((name,extras));record=records.get(name)
            if record is None:problems.append(dict(package=name,reason='missing'));continue
            requirement=record.get('requires_python')
            if requirement and env['python_full_version'] not in SpecifierSet(requirement):problems.append(dict(package=name,reason='python_incompatible',requires_python=requirement))
            for raw in record.get('requires_dist',[]):
                try:req=Requirement(raw)
                except Exception as exc:problems.append(dict(package=name,reason='invalid_metadata',requirement=raw,error=str(exc)));continue
                if req.marker and not any(req.marker.evaluate(dict(env,extra=extra)) for extra in ('',*extras)):continue
                target=canonicalize_name(req.name);actual=records.get(target)
                if actual is None or actual['version'] not in req.specifier:
                    problems.append(dict(package=name,dependency=target,reason='unsatisfied_requirement',requirement=raw,installed=None if actual is None else actual['version']))
                queue.append((target,frozenset(req.extras)))
    for name,version in OBSERVED_VERSIONS.items():
        if name in records and records[name]['version']!=version:results['warnings'].append(dict(package=name,reason='differs_from_user_observed_profile',installed=records[name]['version'],observed=version))
    results.update(installation_policy='NO_AUTOMATIC_INSTALL_OR_DOWNGRADE',global_pip_check_policy='archive raw output; unrelated reverse-consumer conflicts are warnings; active closure conflicts above are blockers',observed_versions=OBSERVED_VERSIONS)
    return results

def api_report_from_source(training_args_source,trainer_source):
    tree=ast.parse(training_args_source)
    klass=next((n for n in ast.walk(tree) if isinstance(n,ast.ClassDef) and n.name=='TrainingArguments'),None)
    if klass is None:return dict(status='BLOCKED',reason='TrainingArguments declaration unavailable')
    fields={n.target.id for n in klass.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
    missing=sorted(set(TRAINING_ARGUMENT_KEYWORDS)-fields)
    trainer=next((n for n in ast.walk(ast.parse(trainer_source)) if isinstance(n,ast.ClassDef) and n.name=='Trainer'),None)
    init=next((n for n in trainer.body if isinstance(n,ast.FunctionDef) and n.name=='__init__'),None) if trainer else None
    params=set(a.arg for a in (*init.args.args,*init.args.kwonlyargs)) if init else set()
    required={'model','args','train_dataset','eval_dataset','processing_class','data_collator','callbacks'}
    return dict(status='PASS_STATIC_ONLY' if not missing and required<=params else 'BLOCKED',missing_training_arguments=missing,missing_trainer_arguments=sorted(required-params),constructed_objects=0,reason='No hyperparameter translation is authorized')

def inspect_training_api():
    try:
        dist=package_metadata.distribution('transformers')
        report=api_report_from_source(Path(dist.locate_file('transformers/training_args.py')).read_text(encoding='utf8'),Path(dist.locate_file('transformers/trainer.py')).read_text(encoding='utf8'))
        report['transformers_version']=dist.version;return report
    except Exception as exc:return dict(status='BLOCKED',reason='Static training API inspection unavailable',error=str(exc),constructed_objects=0)

def environment_compatibility(records=None):
    records=installed_metadata() if records is None else records
    return dict(python=sys.version,platform=platform.platform(),packages=records,dependencies=dependency_report(records),training_api=inspect_training_api(),torch_cuda_preservation='mandatory',hardware_testing='NOT_TESTED_BY_METADATA')

if __name__=='__main__':print(json.dumps(environment_compatibility(),indent=2))
