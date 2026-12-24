"""Standalone Kaggle support. Import and preflight never construct an optimizer."""
import copy
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf8')

def load_package(folder, key, expected_manifest):
    folder = Path(folder)
    if not digest(folder / 'manifest.json') == expected_manifest:
        raise AssertionError('Wrong package manifest')
    manifest = json.loads((folder / 'manifest.json').read_bytes())
    if not (manifest['model_key'] == key and manifest['training_authorized'] is False):
        raise AssertionError('Preflight invariant failed')
    actual = {str(p.relative_to(folder)).replace('\\', '/') for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    if not actual == set(manifest['files']) | {'manifest.json'}:
        raise AssertionError('Unexpected or missing files')
    for name, h in manifest['files'].items():
        if not digest(folder / name) == h:
            raise AssertionError(name)
    cfg = json.loads((folder / 'config.json').read_bytes())
    if not (cfg['model_key'] == key and cfg['model_id'] == manifest['model_id']):
        raise AssertionError('Preflight invariant failed')
    sets = {}
    for split in ('train', 'validation', 'held_out'):
        sets[split] = [json.loads(line) for line in (folder / f'{split}.jsonl').read_bytes().splitlines()]
        if not len(sets[split]) == manifest['splits'][split]['records']:
            raise AssertionError('Preflight invariant failed')
    return (cfg, manifest, sets)

def tokenize_records(folder, cfg, sets, output, local_only=False):
    from transformers import AutoTokenizer, DataCollatorForSeq2Seq
    from huggingface_hub import snapshot_download
    from tokenizers import Tokenizer
    from jinja2 import Environment
    spec = importlib.util.spec_from_file_location('phase339_masking', Path(folder) / 'masking.py')
    masking = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(masking)
    snap = Path(snapshot_download(cfg['model_id'], revision=cfg['revision'], local_files_only=local_only, allow_patterns=['tokenizer.json', 'tokenizer_config.json', 'vocab.json', 'merges.txt', 'config.json', 'special_tokens_map.json', 'added_tokens.json', 'chat_template.jinja']))
    tok = AutoTokenizer.from_pretrained(snap, local_files_only=True, padding_side='right')
    if not (tok.eos_token_id == 151645 and tok.pad_token_id == 151643):
        raise AssertionError('Preflight invariant failed')
    if not digest(snap / 'tokenizer.json') == cfg['tokenizer_sha256']:
        raise AssertionError('Preflight invariant failed')
    if not digest(snap / 'tokenizer_config.json') == cfg['tokenizer_config_sha256']:
        raise AssertionError('Preflight invariant failed')
    low = Tokenizer.from_str(tok.backend_tokenizer.to_str())
    tpl = Environment(trim_blocks=True, lstrip_blocks=True).from_string(tok.chat_template)
    collator = DataCollatorForSeq2Seq(tok, label_pad_token_id=-100)
    encoded = {}
    metrics = {}
    failures = []
    for split, rows in sets.items():
        samples = []
        lengths = []
        targets = []
        for index, row in enumerate(rows, 1):
            try:
                sample = masking.encode(row['messages'], tpl, low)
                require_exact_parity(sample['input_ids'], tok.apply_chat_template(row['messages'], tokenize=True, add_generation_prompt=False, enable_thinking=False))
                if not any((x != -100 for x in sample['labels'])):
                    raise AssertionError('empty target')
                lengths.append(len(sample['labels']))
                targets.append(sum((x != -100 for x in sample['labels'])))
                if lengths[-1] > cfg['max_sequence_length']:
                    failures.append(dict(split=split, line=index, reason='overlength', length=lengths[-1]))
                samples.append(sample)
            except Exception as exc:
                failures.append(dict(split=split, line=index, reason=str(exc)))
        for i in range(0, len(samples), 2):
            small = samples[i:i + 2]
            batch = collator(copy.deepcopy(small))
            for j, sample in enumerate(small):
                n = len(sample['labels'])
                if not batch['labels'][j, :n].tolist() == sample['labels']:
                    raise AssertionError('Preflight invariant failed')
                if not ((batch['labels'][j, n:] == -100).all() and (batch['attention_mask'][j, n:] == 0).all()):
                    raise AssertionError('Preflight invariant failed')
        encoded[split] = samples
        metrics[split] = dict(records=len(rows), tokenized=len(samples), lengths=lengths, target_tokens=targets, min=min(lengths, default=0), max=max(lengths, default=0), mean=sum(lengths) / max(1, len(lengths)), overlength=sum((x > cfg['max_sequence_length'] for x in lengths)), truncated=0)
    report = dict(status='PASS' if not failures else 'FAIL', splits=metrics, failures=failures, template_sha256=hashlib.sha256(tok.chat_template.encode()).hexdigest(), model_revision=cfg['revision'])
    write_json(Path(output) / 'tokenization.json', report)
    if not not failures:
        raise AssertionError('Tokenization failures recorded; no records dropped or truncated')
    return (tok, collator, encoded, report)

def require_authorization(authorized, folder, cfg, manifest_hash, approval):
    if authorized is not True:
        raise PermissionError('TRAINING_AUTHORIZED=False; training and optimizer construction blocked')
    if not approval.get('explicit_owner_training_authorization') is True:
        raise AssertionError('Separate later owner approval required')
    if not approval.get('dataset_manifest_sha256') == manifest_hash == digest(Path(folder) / 'manifest.json'):
        raise AssertionError('Preflight invariant failed')
    if not approval.get('config_sha256') == digest(Path(folder) / 'config.json'):
        raise AssertionError('Preflight invariant failed')
    if not approval.get('gpu_preflight_reviewed') is True:
        raise AssertionError('Preflight invariant failed')
    if not approval.get('pilot_contract_reviewed') is True:
        raise AssertionError('Preflight invariant failed')
    quality = json.loads((Path(folder) / 'quality.json').read_bytes())
    if not quality['production_contract_status'] == 'PASS':
        raise AssertionError('Existing target contract mismatch cannot be overridden')
    if not quality['split_isolation'] == 'PASS':
        raise AssertionError('Preflight invariant failed')

def production_score(folder, key, row, text):
    from jsonschema import Draft202012Validator
    try:
        target = json.loads(text)
    except ValueError:
        return dict(json_parse=False, production_contract=False, reason='not_json')
    schema = json.loads((Path(folder) / 'schemas' / f'{key}.json').read_bytes())
    errors = list(Draft202012Validator(schema).iter_errors(target))
    result = dict(json_parse=True, production_contract=not errors, reason=errors[0].message if errors else None)
    if key == '4b' and (not errors):
        ids = target['finding_ids']
        result['production_contract'] = len(ids) == len(set(ids))
        try:
            context = json.loads(row['messages'][-2]['content'])
            result['eligible_ids'] = ids == [f['id'] for f in context['context']['findings']]
        except (ValueError, KeyError, TypeError):
            result['eligible_ids'] = False
    if key == '0_6b' and (not errors):
        user = json.loads(row['messages'][-2]['content'])
        candidates = user['visualization_candidates']
        spec = importlib.util.spec_from_file_location('phase339_visualization', Path(folder) / 'backend/app/agent/visualization_contract.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        try:
            validated = module.validate_generation_plan(target, candidates)
            module.adapt_visualization_plan(validated, candidates, [c['chart'] for c in candidates])
            result.update(generation_semantics=True, adapter=True)
        except (ValueError, KeyError, TypeError) as exc:
            result.update(generation_semantics=False, adapter=False, semantic_error=getattr(exc, 'code', str(exc)))
    return result

def evaluate_heldout(trainer, model, tok, folder, cfg, sets, output):
    """Only call after best-checkpoint selection. Never feeds held-out to Trainer."""
    import torch
    evaluation_precheck(folder, cfg['model_key'], sets)
    results = []
    model.eval()
    model.gradient_checkpointing_disable()
    model.config.use_cache = True
    for index, row in enumerate(sets['held_out'], 1):
        prefix = row['messages'][:-1]
        prompt = tok.apply_chat_template(prefix, tokenize=True, add_generation_prompt=True, enable_thinking=False, return_tensors='pt').to(model.device)
        with torch.no_grad():
            tokens = model.generate(prompt, attention_mask=torch.ones_like(prompt), max_new_tokens=cfg['max_new_tokens'], do_sample=False, pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id, use_cache=True)
        text = tok.decode(tokens[0, prompt.shape[-1]:], skip_special_tokens=True)
        expected = row['messages'][-1]['content']
        result = dict(line=index, output=text, exact_target=text == expected, metrics=production_score(folder, cfg['model_key'], row, text))
        try:
            a = json.loads(text)
            b = json.loads(expected)
            result['target_json_equal'] = a == b
            if cfg['model_key'] == '8b':
                result['orchestration_fields'] = {k: k in a and k in b and (a[k] == b[k]) for k in ('decision', 'intent', 'tool_calls', 'handoff_request', 'clarification_questions', 'plan')}
            if cfg['model_key'] == '4b':
                result['finding_selection_exact'] = 'finding_ids' in a and 'finding_ids' in b and (a['finding_ids'] == b['finding_ids'])
            if cfg['model_key'] == '0_6b':
                result['presentation_fields'] = {k: a.get(k) == b.get(k) for k in ('contract_name', 'contract_version', 'mode', 'components', 'layout', 'unsupported_requests')}
        except (ValueError, TypeError, AttributeError):
            result['target_json_equal'] = False
        results.append(result)
    report = dict(records=results, policy='Final-only held-out; target agreement is not independent semantic correctness. Production renderer UI execution is a separate gate. Do not tune on these outcomes.')
    write_json(Path(output) / 'held_out_evaluation.json', report)
    return report

def verified_zip(folder, archive):
    folder = Path(folder)
    archive = Path(archive)
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob('*')):
            if p.is_file():
                if not not p.is_symlink():
                    raise AssertionError('Preflight invariant failed')
                name = p.relative_to(folder).as_posix()
                info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 33188 << 16
                z.writestr(info, p.read_bytes())
    with zipfile.ZipFile(archive) as z:
        if not z.testzip() is None:
            raise AssertionError('Preflight invariant failed')
        expected = {p.relative_to(folder).as_posix(): digest(p) for p in folder.rglob('*') if p.is_file()}
        if not set(z.namelist()) == set(expected):
            raise AssertionError('Preflight invariant failed')
        for name, h in expected.items():
            if not hashlib.sha256(z.read(name)).hexdigest() == h:
                raise AssertionError('Preflight invariant failed')
    return dict(path=str(archive), sha256=digest(archive), files=len(expected))
'Missing-only installation policy; no command may alter installed binaries.'
import importlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from pathlib import Path
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name

def installed_versions():
    return {canonicalize_name(d.metadata['Name']): d.version for d in importlib.metadata.distributions()}

def gpu_memory(stage, output):
    import torch
    rows = []
    for i in range(torch.cuda.device_count()):
        free, total = torch.cuda.mem_get_info(i)
        rows.append(dict(device=i, name=torch.cuda.get_device_name(i), capability=list(torch.cuda.get_device_capability(i)), total_bytes=total, free_bytes=free, allocated_bytes=torch.cuda.memory_allocated(i), reserved_bytes=torch.cuda.memory_reserved(i), peak_allocated_bytes=torch.cuda.max_memory_allocated(i), peak_reserved_bytes=torch.cuda.max_memory_reserved(i)))
    result = dict(stage=stage, devices=rows, placement='single process, CUDA:0 only; GPU VRAM is never pooled')
    write_json(Path(output) / f'gpu_memory_{stage}.json', result)
    return result

def environment(output):
    import shutil
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    result = dict(python=sys.version, platform=platform.platform(), glibc=platform.libc_ver(), machine=platform.machine(), packages=installed_versions(), disk=dict(zip(('total', 'used', 'free'), shutil.disk_usage(output))), devices=[], owner_reported_baseline=dict(python='3.13.16', torch='2.11.0+cu130', cuda='13.0', gpus=['Tesla T4', 'Tesla T4']), baseline_source='User-provided runtime measurements; this session is independently detected')
    try:
        import torch
        result.update(torch_version=torch.__version__, cuda_build=torch.version.cuda, cuda_available=torch.cuda.is_available())
        result['devices'] = gpu_memory('environment', output)['devices']
        for row in result['devices']:
            x = torch.ones((16, 16), device=f"cuda:{row['device']}")
            if not (x @ x).sum().item() == 4096:
                raise AssertionError('Preflight invariant failed')
            torch.cuda.synchronize(row['device'])
            row['tensor_smoke'] = 'PASS'
        try:
            result['nvidia_smi'] = subprocess.run(['nvidia-smi'], capture_output=True, text=True, timeout=20).stdout
        except OSError:
            result['nvidia_smi'] = None
    except ImportError as exc:
        result['torch_error'] = str(exc)
    write_json(output / 'environment.json', result)
    return result
_base_load_package = load_package

def load_package(folder, key, expected_manifest):
    cfg, manifest, sets = _base_load_package(folder, key, expected_manifest)
    ledger = [json.loads(x) for x in (Path(folder) / 'lineage.jsonl').read_bytes().splitlines()]
    groups = {}
    seen = set()
    messages = set()
    for split, rows in sets.items():
        entries = [r for r in ledger if r['split'] == split]
        if not len(entries) == len(rows):
            raise AssertionError('Preflight invariant failed')
        raw_lines = (Path(folder) / f'{split}.jsonl').read_bytes().splitlines()
        for index, (row, entry, raw) in enumerate(zip(rows, entries, raw_lines), 1):
            if not (entry['line'] == index and hashlib.sha256(raw).hexdigest() == entry['packaged_line_sha256']):
                raise AssertionError('Preflight invariant failed')
            if not (row['messages'][0]['role'] == 'system' and row['messages'][-1]['role'] == 'assistant'):
                raise AssertionError('Preflight invariant failed')
            if not all((m['role'] == ('user' if i % 2 else 'assistant') and isinstance(m['content'], str) and m['content'].strip() for i, m in enumerate(row['messages'][1:], 1))):
                raise AssertionError('Malformed or empty conversation')
            if not entry['record_id'] not in seen:
                raise AssertionError('Preflight invariant failed')
            seen.add(entry['record_id'])
            for name, value in entry['source_group'].items():
                identity = (name, str(value))
                if not groups.setdefault(identity, split) == split:
                    raise AssertionError('Source group leakage')
            h = hashlib.sha256(json.dumps(row['messages'], sort_keys=True).encode()).hexdigest()
            if not h not in messages:
                raise AssertionError('Duplicate conversation')
            messages.add(h)
    cfg['_dataset_manifest_sha256'] = expected_manifest
    cfg['_config_sha256'] = digest(Path(folder) / 'config.json')
    return (cfg, manifest, sets)
_base_tokenize_records = tokenize_records

def tokenize_records(folder, cfg, sets, output, local_only=False):
    tok, collator, encoded, report = _base_tokenize_records(folder, cfg, sets, output, local_only)
    for split, values in report['splits'].items():
        lengths = sorted(values['lengths'])

        def percentile(q):
            p = (len(lengths) - 1) * q
            lo = int(p)
            hi = min(lo + 1, len(lengths) - 1)
            return lengths[lo] + (lengths[hi] - lengths[lo]) * (p - lo)
        values.update(median=percentile(0.5), p90=percentile(0.9), p95=percentile(0.95), p99=percentile(0.99))
    write_json(Path(output) / 'tokenization.json', report)
    return (tok, collator, encoded, report)

_base_require_authorization = require_authorization

def require_authorization(authorized, folder, cfg, manifest_hash, approval):
    _base_require_authorization(authorized, folder, cfg, manifest_hash, approval)
    quality = json.loads((Path(folder) / 'quality.json').read_bytes())
    if not quality.get('pilot_contract_validated') is True:
        raise AssertionError('Pilot contract validation required')
    if not approval.get('dataset_approved') is True:
        raise AssertionError('Explicit dataset approval is required separately from training authorization')
    if not approval.get('dataset_policy_approved') is True:
        raise AssertionError('Explicit dataset policy approval required')
    if quality.get('synthetic_replacement'):
        if not approval.get('synthetic_dataset_approved') is True:
            raise AssertionError('Synthetic replacements are unapproved alternatives until explicitly accepted')

def resolve_input_package(key, expected_manifest, explicit=None, search_root='/kaggle/input'):
    if explicit:
        folder = Path(explicit)
        if not (folder / 'manifest.json').is_file():
            raise AssertionError(f'Manifest missing at explicit mount {folder}')
        if not digest(folder / 'manifest.json') == expected_manifest:
            raise AssertionError('Explicit mount has wrong manifest')
        return folder
    matches = []
    for manifest in Path(search_root).rglob('manifest.json'):
        if digest(manifest) == expected_manifest and json.loads(manifest.read_bytes()).get('model_key') == key:
            matches.append(manifest.parent)
    if len(matches) != 1:
        raise RuntimeError(f'Expected one exact {key} package, found {len(matches)} under {search_root}. Attach/extract its private dataset or set INPUT_OVERRIDE to the directory containing its manifest.json. Kaggle slugs are not assumed.')
    return matches[0]

def evaluation_precheck(folder, key, sets):
    quality = json.loads((Path(folder) / 'quality.json').read_bytes())
    if quality['production_contract_status'] != 'PASS' or quality.get('pilot_contract_validated') is not True:
        raise RuntimeError(f'{key}: held-out scoring blocked: pilot targets/inputs have not passed contract validation. No generation or misleading not-JSON score was produced.')
    for index, row in enumerate(sets['held_out'], 1):
        if key == '4b':
            try:
                user = json.loads(row['messages'][-2]['content'])
                if not isinstance(user['context']['findings'], list):
                    raise AssertionError('Preflight invariant failed')
            except (ValueError, KeyError, TypeError, AssertionError) as exc:
                raise RuntimeError(f'4B held-out line {index}: context.findings missing') from exc

def new_export_attempt(output, identity):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    stem = 'release-' + identity['config_sha256'][:12]
    for number in range(1, 10000):
        payload = output / f'{stem}-{number:04d}'
        try:
            payload.mkdir(exist_ok=False)
        except FileExistsError:
            continue
        write_json(payload / 'export_attempt.json', dict(identity=identity, attempt=number))
        return payload
    raise RuntimeError('Too many retained export attempts; choose a new output directory')

def require_authorization(authorized, folder, cfg, manifest_hash, approval):
    if authorized is not True:
        raise PermissionError('Training remains disabled')
    for field in ('explicit_owner_training_authorization', 'dataset_approved', 'dataset_policy_approved', 'gpu_preflight_reviewed', 'pilot_contract_reviewed'):
        if approval.get(field) is not True:
            raise PermissionError('Independent approval required: ' + field)
    key = cfg.get('model_key')
    if key not in ('8b', '4b', '0_6b'):
        raise PermissionError('Unknown model identity')
    if key in ('4b', '0_6b') and approval.get('synthetic_dataset_approved') is not True:
        raise PermissionError('Independent approval required: synthetic_dataset_approved')
    folder = Path(folder)
    if approval.get('dataset_manifest_sha256') != manifest_hash or manifest_hash != digest(folder / 'manifest.json'):
        raise PermissionError('Reviewed manifest hash mismatch')
    if approval.get('config_sha256') != digest(folder / 'config.json'):
        raise PermissionError('Reviewed configuration hash mismatch')
    actual_cfg = json.loads((folder / 'config.json').read_bytes())
    if any((cfg.get(k) != v for k, v in actual_cfg.items())):
        raise PermissionError('In-memory configuration differs from reviewed configuration')
    manifest = json.loads((folder / 'manifest.json').read_bytes())
    if manifest.get('model_key') != key or manifest.get('model_id') != cfg.get('model_id'):
        raise PermissionError('Manifest model identity mismatch')
    quality = json.loads((folder / 'quality.json').read_bytes())
    if quality.get('production_approved') is not False:
        raise PermissionError('Pilot must retain production_approved=false')
    if quality.get('pilot_contract_validated') is not True or quality.get('production_contract_status') != 'PASS' or quality.get('split_isolation') != 'PASS':
        raise PermissionError('Pilot contract or split validation missing')
PINNED_IDENTITIES = {'8b': ('Qwen/Qwen3-8B', 'b968826d9c46dd6066d109eabc6255188de91218'), '4b': ('Qwen/Qwen3-4B', '1cfa9a7208912126459214e8b04321603b3df60c'), '0_6b': ('Qwen/Qwen3-0.6B', 'c1899de289a04d12100db370d81485cdf75e47ca')}
_v2_require_authorization = require_authorization

def require_authorization(authorized, folder, cfg, manifest_hash, approval):
    _v2_require_authorization(authorized, folder, cfg, manifest_hash, approval)
    if PINNED_IDENTITIES.get(cfg.get('model_key')) != (cfg.get('model_id'), cfg.get('revision')):
        raise PermissionError('Model identity or pinned revision is not approved')

def validate_gpu_evidence(approval, folder, cfg, manifest_hash, output):
    preflight = Path(output) / 'gpu_forward.json'
    if not preflight.is_file() or approval.get('gpu_preflight_sha256') != digest(preflight):
        raise PermissionError('Reviewed GPU evidence hash mismatch')
    measured = json.loads(preflight.read_bytes())
    expected = dict(status='PASS', model_id=cfg['model_id'], revision=cfg['revision'], dataset_manifest_sha256=manifest_hash, config_sha256=digest(Path(folder) / 'config.json'))
    if any((measured.get(k) != v for k, v in expected.items())):
        raise PermissionError('GPU evidence does not match approved dataset/config/model')
'Strict inference preflight / authorized training lifecycle. Embedded into runtime.'

def validate_environment_evidence(output):
    evidence = json.loads((Path(output) / 'gpu_forward.json').read_bytes())
    path = Path(output) / 'environment.json'
    if not path.is_file() or evidence.get('environment_sha256') != digest(path):
        raise PermissionError('GPU evidence environment identity mismatch')
    if evidence.get('preflight_kind') != 'frozen_base_inference' or evidence.get('trainable_parameters') != 0 or evidence.get('training_feasibility') != 'NOT_TESTED':
        raise PermissionError('Inference-only preflight evidence required')
    if evidence.get('cleanup_status') != 'PASS':
        raise PermissionError('Inference preflight cleanup incomplete')

def authorize_stage(authorized, approval, folder, cfg, manifest_hash, output):
    require_authorization(authorized, folder, cfg, manifest_hash, approval)
    validate_gpu_evidence(approval, folder, cfg, manifest_hash, output)
    validate_environment_evidence(output)

def load_inference_model(cfg):
    if PINNED_IDENTITIES.get(cfg.get('model_key')) != (cfg.get('model_id'), cfg.get('revision')):
        raise PermissionError('Inference model identity or pinned revision mismatch')
    import torch
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig
    from huggingface_hub import snapshot_download
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA GPU required for inference preflight')
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16)
    snapshot = Path(snapshot_download(cfg['model_id'], revision=cfg['revision'], allow_patterns=['*.safetensors', '*.json', '*.txt', '*.jinja']))
    weights = {p.name: digest(p) for p in sorted(snapshot.glob('*.safetensors'))}
    if not weights:
        raise RuntimeError('No safetensors weights at pinned revision')
    with torch.inference_mode():
        model = AutoModelForCausalLM.from_pretrained(snapshot, local_files_only=True, quantization_config=quant, torch_dtype=torch.float16, device_map={'': 0}, attn_implementation='sdpa')
        model.requires_grad_(False)
        model.eval()
    if any((p.requires_grad for p in model.parameters())):
        raise RuntimeError('Inference base is not frozen')
    if model.config.model_type != 'qwen3':
        raise RuntimeError('Unexpected model family')
    model.config.use_cache = True
    model._phase3310_weight_hashes = weights
    return model

def inference_forward_check(model, collator, encoded, cfg, output):
    import torch, time
    if any((p.requires_grad for p in model.parameters())):
        raise RuntimeError('Trainable model rejected by preflight')
    model.eval()
    torch.cuda.reset_peak_memory_stats()
    results = {}
    for split in ('train', 'validation'):
        sample = max(encoded[split], key=lambda x: len(x['input_ids']))
        batch = {k: v.to(model.device) for k, v in collator(copy.deepcopy([sample])).items() if k != 'labels'}
        torch.cuda.synchronize()
        start = time.perf_counter()
        with torch.inference_mode():
            out = model(**batch)
        torch.cuda.synchronize()
        latency = time.perf_counter() - start
        if not torch.isfinite(out.logits).all():
            raise RuntimeError('Non-finite inference output')
        if tuple(out.logits.shape[:2]) != tuple(batch['input_ids'].shape):
            raise RuntimeError('Inference logits shape mismatch')
        results[split] = dict(latency_seconds=latency, logits_shape=list(out.logits.shape), peak_allocated=torch.cuda.max_memory_allocated(), peak_reserved=torch.cuda.max_memory_reserved())
        del out, batch
    return dict(status='PASS', model_id=cfg['model_id'], revision=cfg['revision'], dataset_manifest_sha256=cfg['_dataset_manifest_sha256'], config_sha256=cfg['_config_sha256'], environment_sha256=digest(Path(output) / 'environment.json'), preflight_kind='frozen_base_inference', results=results, trainable_parameters=0, training_feasibility='NOT_TESTED', base_weight_sha256=model._phase3310_weight_hashes, optimizer_steps=0)

def run_inference_preflight(cfg, collator, encoded, output):
    import torch, gc
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    report = dict(status='FAIL', model_id=cfg['model_id'], revision=cfg['revision'], training_feasibility='NOT_TESTED', cuda_available=torch.cuda.is_available(), gpu_count=torch.cuda.device_count(), model_load='NOT_TESTED', inference_forward='NOT_TESTED')
    model = None
    try:
        report['memory_before_load'] = gpu_memory('before_inference_model', output)
        model = load_inference_model(cfg)
        report['model_load'] = 'PASS'
        report.update(inference_forward_check(model, collator, encoded, cfg, output), inference_forward='PASS')
    except Exception as exc:
        report.update(status='FAIL', error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        model = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        report['memory_after_cleanup'] = gpu_memory('after_inference_cleanup', output)
        report['cleanup_status'] = 'PASS'
        write_json(output / 'gpu_forward.json', report)
    return report

def load_model(*args, **kwargs):
    raise PermissionError('Legacy trainable loader disabled; use authorized prepare_trainable_model')

def verify_recovery(output, folder, manifest_hash, resume):
    if resume is None:
        return
    checkpoint = Path(resume).resolve()
    if not checkpoint.is_relative_to((Path(output) / 'checkpoints').resolve()):
        raise PermissionError('Recovery checkpoint is outside this run')
    if not (checkpoint / 'trainer_state.json').is_file() or not (checkpoint / 'optimizer.pt').is_file():
        raise PermissionError('Incomplete recovery checkpoint')
    identity_path = Path(output) / 'run_identity.json'
    identity = dict(manifest_sha256=manifest_hash, config_sha256=digest(Path(folder) / 'config.json'))
    if not identity_path.is_file() or json.loads(identity_path.read_bytes()) != identity:
        raise PermissionError('Recovery evidence identity mismatch')

def prepare_trainable_model(authorized, approval, folder, cfg, manifest_hash, output):
    authorize_stage(authorized, approval, folder, cfg, manifest_hash, output)
    import torch
    torch.set_grad_enabled(True)
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig, set_seed
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from huggingface_hub import snapshot_download
    if not torch.cuda.is_available():
        raise AssertionError('CUDA GPU required; CPU success is not GPU feasibility')
    set_seed(cfg['seed'])
    precision = torch.float16
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=precision)
    snapshot = Path(snapshot_download(cfg['model_id'], revision=cfg['revision'], allow_patterns=['*.safetensors', '*.json', '*.txt', '*.jinja']))
    weights = {p.name: digest(p) for p in sorted(snapshot.glob('*.safetensors'))}
    if not weights:
        raise AssertionError('No safetensors weights at pinned revision')
    model = AutoModelForCausalLM.from_pretrained(snapshot, local_files_only=True, quantization_config=quant, torch_dtype=precision, device_map={'': 0}, attn_implementation='sdpa')
    if not model.config.model_type == 'qwen3':
        raise AssertionError('Preflight invariant failed')
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True, gradient_checkpointing_kwargs={'use_reentrant': False})
    l = cfg['lora']
    model = get_peft_model(model, LoraConfig(r=l['rank'], lora_alpha=l['alpha'], lora_dropout=l['dropout'], target_modules=l['target_modules'], task_type='CAUSAL_LM'))
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant': False})
    if not model.is_gradient_checkpointing:
        raise AssertionError('Preflight invariant failed')
    model._phase3310_weight_hashes = weights
    trainable = [name for name, p in model.named_parameters() if p.requires_grad]
    if not trainable or any(('lora_' not in name for name in trainable)):
        raise RuntimeError('Expected only trainable LoRA adapter parameters')
    model.train()
    model._phase3312_identity = (manifest_hash, digest(Path(folder) / 'config.json'), cfg['model_id'], cfg['revision'])
    return model

def create_trainer(authorized, approval, folder, cfg, manifest_hash, model, tok, collator, encoded, output, resume=None):
    authorize_stage(authorized, approval, folder, cfg, manifest_hash, output)
    verify_recovery(output, folder, manifest_hash, resume)
    expected = (manifest_hash, digest(Path(folder) / 'config.json'), cfg['model_id'], cfg['revision'])
    if model is None or getattr(model, '_phase3312_identity', None) != expected:
        raise PermissionError('Trainable model identity does not match approved artifacts')
    if not any((p.requires_grad and 'lora_' in name for name, p in model.named_parameters())):
        raise PermissionError('Authorized LoRA training model required')
    from datasets import Dataset
    from transformers import Trainer, TrainingArguments, EarlyStoppingCallback
    output = Path(output)
    if resume is not None:
        resume = Path(resume).resolve()
        if not resume.is_relative_to((output / 'checkpoints').resolve()):
            raise AssertionError('Preflight invariant failed')
        if not ((resume / 'trainer_state.json').is_file() and (resume / 'optimizer.pt').is_file()):
            raise AssertionError('Incomplete recovery checkpoint')
        identity = json.loads((output / 'run_identity.json').read_bytes())
        if not identity == dict(manifest_sha256=manifest_hash, config_sha256=digest(Path(folder) / 'config.json')):
            raise AssertionError('Preflight invariant failed')
    write_json(output / 'run_identity.json', dict(manifest_sha256=manifest_hash, config_sha256=digest(Path(folder) / 'config.json')))
    args = TrainingArguments(output_dir=str(output / 'checkpoints'), num_train_epochs=cfg['epochs'], per_device_train_batch_size=1, per_device_eval_batch_size=1, gradient_accumulation_steps=cfg['gradient_accumulation_steps'], learning_rate=cfg['learning_rate'], lr_scheduler_type='cosine', **warmup_api_kwargs(cfg), weight_decay=0.01, optim='adamw_torch', fp16=True, bf16=False, gradient_checkpointing=True, gradient_checkpointing_kwargs={'use_reentrant': False}, eval_strategy='epoch', save_strategy='epoch', logging_steps=1, save_total_limit=2, load_best_model_at_end=True, metric_for_best_model='eval_loss', greater_is_better=False, seed=cfg['seed'], data_seed=cfg['seed'], report_to=[], dataloader_num_workers=0, eval_accumulation_steps=1)
    trainer = Trainer(model=model, args=args, train_dataset=Dataset.from_list(encoded['train']), eval_dataset=Dataset.from_list(encoded['validation']), processing_class=tok, data_collator=collator, callbacks=[EarlyStoppingCallback(early_stopping_patience=1)])
    return trainer

def train_authorized(authorized, approval, folder, cfg, manifest_hash, model, tok, collator, encoded, output, resume=None):
    authorize_stage(authorized, approval, folder, cfg, manifest_hash, output)
    trainer = create_trainer(authorized, approval, folder, cfg, manifest_hash, model, tok, collator, encoded, output, resume)
    output = Path(output)
    result = trainer.train(resume_from_checkpoint=str(resume) if resume else None)
    trainer.save_state()
    trainer.save_model(str(output / 'adapter'))
    tok.save_pretrained(output / 'adapter')
    write_json(output / 'train_metrics.json', result.metrics)
    write_json(output / 'validation_metrics.json', trainer.evaluate())
    write_json(output / 'best_checkpoint.json', dict(path=trainer.state.best_model_checkpoint, metric=trainer.state.best_metric))
    return trainer

def export_and_reload(authorized, approval, folder, cfg, manifest_hash, tok, output):
    authorize_stage(authorized, approval, folder, cfg, manifest_hash, output)
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig
    import torch
    output = Path(output)
    payload = new_export_attempt(output, dict(manifest_sha256=manifest_hash, config_sha256=digest(Path(folder) / 'config.json')))
    shutil.copytree(output / 'adapter', payload / 'adapter')
    for name in ('config.json', 'manifest.json', 'quality.json', 'lineage.jsonl', 'source_dataset_manifest.json', 'source_review_manifest.json'):
        shutil.copyfile(Path(folder) / name, payload / name)
    for name in ('environment.json', 'gpu_forward.json', 'train_metrics.json', 'validation_metrics.json', 'best_checkpoint.json', 'held_out_evaluation.json', 'run_identity.json'):
        shutil.copyfile(output / name, payload / name)
    write_json(payload / 'dependencies.json', {d.metadata['Name']: d.version for d in importlib.metadata.distributions()})
    write_json(payload / 'checkpoint_metadata.json', dict(base=cfg['model_id'], revision=cfg['revision'], adapter_only=True, production_promotion=False))
    torch.cuda.empty_cache()
    base = AutoModelForCausalLM.from_pretrained(cfg['model_id'], revision=cfg['revision'], device_map={'': 0}, quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16))
    reloaded = PeftModel.from_pretrained(base, payload / 'adapter', is_trainable=False)
    reloaded.eval()
    probe = tok('Adapter reload verification', return_tensors='pt').to(reloaded.device)
    with torch.no_grad():
        if not torch.isfinite(reloaded(**probe).logits).all():
            raise AssertionError('Preflight invariant failed')
    files = {str(p.relative_to(payload)).replace('\\', '/'): digest(p) for p in sorted(payload.rglob('*')) if p.is_file()}
    write_json(payload / 'hashes.json', files)
    archive = output / (payload.name + '.zip')
    verified_zip(payload, archive)
    return archive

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

def _phase315_inspect_training_api():
    try:
        dist=package_metadata.distribution('transformers')
        report=api_report_from_source(Path(dist.locate_file('transformers/training_args.py')).read_text(encoding='utf8'),Path(dist.locate_file('transformers/trainer.py')).read_text(encoding='utf8'))
        report['transformers_version']=dist.version;return report
    except Exception as exc:return dict(status='BLOCKED',reason='Static training API inspection unavailable',error=str(exc),constructed_objects=0)

def environment_compatibility(records=None):
    records=installed_metadata() if records is None else records
    return dict(python=sys.version,platform=platform.platform(),packages=records,dependencies=dependency_report(records),training_api=inspect_training_api(),torch_cuda_preservation='mandatory',hardware_testing='NOT_TESTED_BY_METADATA')



"""Inference/environment successor. Appended after preserved gated training definitions."""

def load_package(folder,key,expected_manifest):
    folder=Path(folder)
    if digest(folder/'manifest.json')!=expected_manifest:raise PermissionError('Wrong package manifest digest')
    manifest=json.loads((folder/'manifest.json').read_bytes())
    if manifest.get('model_key')!=key or manifest.get('training_authorized') is not False:raise PermissionError('Package identity/default mismatch')
    actual={p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    if actual!=set(manifest['files'])|{'manifest.json'}:raise PermissionError('Unexpected/missing package member')
    for name,expected in manifest['files'].items():
        path=folder/name
        if Path(name).is_absolute() or '..' in Path(name).parts or '\\' in name or ':' in name or path.is_symlink() or digest(path)!=expected:
            raise PermissionError('Protected member mismatch: '+name)
    cfg=json.loads((folder/'config.json').read_bytes())
    if cfg['model_key']!=key or PINNED_IDENTITIES.get(key)!=(cfg['model_id'],cfg['revision']) or manifest['model_id']!=cfg['model_id'] or cfg.get('training_authorized') is not False:raise PermissionError('Pinned configuration mismatch')
    sets={};ledger=[json.loads(x) for x in (folder/'lineage.jsonl').read_bytes().splitlines()];seen=set();groups={};conversations=set()
    for split in ('train','validation','held_out'):
        path=folder/f'{split}.jsonl';raw=path.read_bytes().splitlines();entries=[r for r in ledger if r['split']==split]
        if digest(path)!=manifest['splits'][split]['sha256'] or len(raw)!=manifest['splits'][split]['records'] or len(entries)!=len(raw):raise PermissionError('Split identity mismatch: '+split)
        rows=[]
        for index,(line,entry) in enumerate(zip(raw,entries),1):
            if entry['line']!=index or hashlib.sha256(line).hexdigest()!=entry['packaged_line_sha256'] or entry['record_id'] in seen:raise PermissionError('Lineage mismatch')
            seen.add(entry['record_id']);row=json.loads(line);messages=row['messages']
            if messages[0]['role']!='system' or messages[-1]['role']!='assistant' or any(m['role']!=('user' if i%2 else 'assistant') or not isinstance(m['content'],str) or not m['content'].strip() for i,m in enumerate(messages[1:],1)):raise PermissionError('Malformed conversation')
            for name,value in entry['source_group'].items():
                identity=(name,str(value))
                if groups.setdefault(identity,split)!=split:raise PermissionError('Source group leakage')
            identity=hashlib.sha256(json.dumps(messages,sort_keys=True).encode()).hexdigest()
            if identity in conversations:raise PermissionError('Duplicate conversation')
            conversations.add(identity);rows.append(row)
        sets[split]=rows
    cfg['_dataset_manifest_sha256']=expected_manifest;cfg['_config_sha256']=digest(folder/'config.json');cfg['_package_path']=str(folder)
    return cfg,manifest,sets


def setup_dependencies(output):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    report=environment_compatibility();write_json(output/'dependency_compatibility.json',report)
    check=subprocess.run([sys.executable,'-m','pip','check'],capture_output=True,text=True,timeout=90)
    (output/'pip_check.txt').write_text(check.stdout+check.stderr,encoding='utf8')
    if check.returncode:report['dependencies']['warnings'].append(dict(reason='global_pip_check_nonzero',interpretation='Inspect active dependency closure; unrelated consumers do not fail inference'))
    write_json(output/'dependency_decisions.json',report['dependencies'])
    if report['dependencies']['inference_blockers']:raise RuntimeError('Inference dependency blockers: inspect dependency_decisions.json. No installed package was changed.')
    import torch
    if sys.platform!='linux' or torch.version.cuda is None:raise RuntimeError('Kaggle Linux CUDA runtime required; no packages changed')
    if (sys.version_info[:2],torch.__version__,torch.version.cuda)!=((3,13),'2.11.0+cu130','13.0'):report['dependencies']['warnings'].append(dict(reason='runtime_differs_from_observation',python=platform.python_version(),torch=torch.__version__,cuda=torch.version.cuda))
    for name in ('transformers','accelerate','bitsandbytes','safetensors','tokenizers','huggingface_hub','jinja2','jsonschema'):
        try:importlib.import_module(name)
        except Exception as exc:raise RuntimeError('Inference import failed for '+name+': '+str(exc)+'. Inspect optional-package conflicts; no packages were replaced.') from exc
    from transformers import AutoConfig
    if AutoConfig.for_model('qwen3').model_type!='qwen3':raise RuntimeError('Qwen3 architecture mapping unavailable')
    import bitsandbytes as bnb
    results=[]
    for device in range(torch.cuda.device_count()):
        if torch.cuda.get_device_capability(device)<((7,5) if int(torch.version.cuda.split('.')[0])>=13 else (6,0)):raise RuntimeError('Unsupported CUDA NF4 device')
        with torch.inference_mode():
            layer=bnb.nn.Linear4bit(16,16,bias=False,compute_dtype=torch.float16,compress_statistics=True,quant_type='nf4').to(f'cuda:{device}')
            layer.requires_grad_(False);layer.eval()
            value=layer(torch.ones((1,16),device=f'cuda:{device}',dtype=torch.float16))
            if not torch.isfinite(value).all():raise RuntimeError('NF4 forward is non-finite')
        results.append(dict(device=device,nf4_linear_forward='PASS'));del layer,value
    if not results:raise RuntimeError('No CUDA GPU available')
    torch.cuda.empty_cache();write_json(output/'nf4_validation.json',dict(devices=results,training_feasibility='NOT_TESTED'))
    return report


def gpu_memory(stage,output):
    import torch
    rows=[]
    for i in range(torch.cuda.device_count()):
        free,total=torch.cuda.mem_get_info(i)
        rows.append(dict(device=i,name=torch.cuda.get_device_name(i),capability=list(torch.cuda.get_device_capability(i)),total_bytes=total,free_bytes=free,allocated_bytes=torch.cuda.memory_allocated(i),reserved_bytes=torch.cuda.memory_reserved(i),peak_allocated_bytes=torch.cuda.max_memory_allocated(i),peak_reserved_bytes=torch.cuda.max_memory_reserved(i)))
    result=dict(stage=stage,devices=rows,placement='Separate CUDA memory pools; inspect model device map. No unified VRAM assumption.')
    write_json(Path(output)/f'gpu_memory_{stage}.json',result);return result


def inference_device_policy(cfg,torch):
    if cfg['model_key']=='8b':
        if torch.cuda.device_count()<2:raise RuntimeError('8B reviewed inference requires two CUDA devices; training placement remains unchanged')
        return dict(device_map='balanced',max_memory={i:int(torch.cuda.mem_get_info(i)[0]*0.8) for i in (0,1)})
    return dict(device_map={'':0})


def check_device_map(cfg,mapping):
    devices=set()
    for value in mapping.values():
        if isinstance(value,int):devices.add(value)
        elif str(value).startswith('cuda:'):devices.add(int(str(value).split(':')[1]))
        else:raise RuntimeError('CPU/disk/unrecognized offload is outside this inference profile')
    required={0,1} if cfg['model_key']=='8b' else {0}
    if devices!=required:raise RuntimeError('Model device map does not match model-specific inference policy')
    return sorted(devices)


def verify_nf4_model(model):
    if getattr(model,'is_loaded_in_4bit',False) is not True:raise RuntimeError('Loaded model did not confirm 4-bit quantization')
    quant=getattr(model.config,'quantization_config',None)
    if hasattr(quant,'to_dict'):quant=quant.to_dict()
    if not isinstance(quant,dict) or quant.get('bnb_4bit_quant_type')!='nf4' or quant.get('bnb_4bit_use_double_quant') is not True or str(quant.get('bnb_4bit_compute_dtype')) not in ('float16','torch.float16'):
        raise RuntimeError('Loaded NF4/double-quant/FP16 configuration differs from the protected configuration')
    return dict(load_in_4bit=True,type='nf4',double_quant=True,compute_dtype='float16')


def load_inference_model(cfg):
    if PINNED_IDENTITIES.get(cfg.get('model_key'))!=(cfg.get('model_id'),cfg.get('revision')):raise PermissionError('Inference model identity or pinned revision mismatch')
    import torch
    from transformers import AutoModelForCausalLM,BitsAndBytesConfig
    from huggingface_hub import snapshot_download
    if not torch.cuda.is_available():raise RuntimeError('CUDA required for model preflight')
    policy=inference_device_policy(cfg,torch)
    snapshot=Path(snapshot_download(cfg['model_id'],revision=cfg['revision'],allow_patterns=['*.safetensors','*.json','*.txt','*.jinja']))
    weights={p.name:digest(p) for p in sorted(snapshot.glob('*.safetensors'))}
    if not weights:raise RuntimeError('No pinned safetensors weights')
    quant=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.float16)
    with torch.inference_mode():
        model=AutoModelForCausalLM.from_pretrained(snapshot,local_files_only=True,quantization_config=quant,dtype=torch.float16,attn_implementation='sdpa',**policy)
        model.requires_grad_(False);model.eval()
    if any(p.requires_grad for p in model.parameters()):raise RuntimeError('Inference parameters are trainable')
    if model.config.model_type!='qwen3':raise RuntimeError('Unexpected architecture')
    model._phase3314_quantization=verify_nf4_model(model)
    mapping=getattr(model,'hf_device_map',{})
    check_device_map(cfg,mapping)
    model.config.use_cache=True;model._phase3310_weight_hashes=weights
    return model


def approved_evaluation_records(cfg,sets,register_path=None,register_sha256=None):
    if not register_path or not register_sha256:return [],dict(status='BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER',artifact=f'approved_evaluation_{cfg["model_key"]}.json',override='EVALUATION_REGISTER_OVERRIDE and EVALUATION_REGISTER_SHA256',generated_examples=0)
    if digest(Path(register_path))!=register_sha256:raise PermissionError('Evaluation register digest mismatch')
    register=json.loads(Path(register_path).read_bytes())
    from jsonschema import Draft202012Validator
    schema=json.loads((Path(cfg['_package_path'])/'evaluation_register.schema.json').read_bytes())
    errors=list(Draft202012Validator(schema).iter_errors(register))
    if errors:raise PermissionError('Evaluation register schema/approval invalid: '+errors[0].message)
    expected=dict(model_key=cfg['model_key'],model_id=cfg['model_id'],revision=cfg['revision'],dataset_manifest_sha256=cfg['_dataset_manifest_sha256'],config_sha256=cfg['_config_sha256'])
    if register.get('human_approved') is not True or not register.get('review_reference') or any(register.get(k)!=v for k,v in expected.items()):raise PermissionError('Evaluation approval/identity incomplete')
    selected=[]
    for selector in register.get('records',[]):
        if selector.get('split')!='validation' or type(selector.get('line')) is not int or not 1<=selector['line']<=len(sets['validation']):raise PermissionError('Only pre-registered existing validation rows are allowed; no held-out tuning')
        raw=(Path(cfg['_package_path'])/'validation.jsonl').read_bytes().splitlines()[selector['line']-1]
        if hashlib.sha256(raw).hexdigest()!=selector.get('record_sha256'):raise PermissionError('Evaluation record identity mismatch')
        selected.append(sets['validation'][selector['line']-1])
    if not selected:raise PermissionError('Approved register selects no existing records')
    return selected,dict(status='APPROVED_REGISTER_VERIFIED',records=len(selected),register_sha256=register_sha256)


def strict_production_score(folder,key,row,text):
    def constants(value):raise ValueError('Non-finite JSON literal')
    def pairs(items):
        output={}
        for name,value in items:
            if name in output:raise ValueError('Duplicate JSON object key')
            output[name]=value
        return output
    try:parsed=json.loads(text,parse_constant=constants,object_pairs_hook=pairs)
    except (ValueError,TypeError):return dict(json_parse=False,production_contract=False,reason='invalid_strict_json')
    if not isinstance(parsed,dict):return dict(json_parse=True,production_contract=False,reason='expected_outer_object')
    result=production_score(folder,key,row,text)
    if not result.get('json_parse'):return result
    target=json.loads(text)
    if key in ('4b','0_6b') and (type(target.get('contract_version')) is not int or target.get('contract_version')!=1):result.update(production_contract=False,reason='contract_version_must_be_integer_one')
    if key=='4b' and result.get('production_contract'):
        ids=target.get('finding_ids',[])
        user=json.loads(row['messages'][-2]['content'])
        eligible={f['id'] for f in user['context']['findings']}
        valid=all(type(i) is int and i in eligible for i in ids) and len(ids)==len(set(ids))
        result['grounded_ids']=valid
        if not valid:result.update(production_contract=False,reason='duplicate_or_invented_finding_ids')
    return result


def profile_generation(model,tok,folder,cfg,sets,register_path=None,register_sha256=None):
    records,approval=approved_evaluation_records(cfg,sets,register_path,register_sha256)
    if not records:return dict(**approval,records=[],generated_tokens=0,total_generation_seconds=None,tokens_per_second=None,first_token_latency='NOT_MEASURED')
    import time,torch
    results=[]
    for row in records:
        inputs=tok.apply_chat_template(row['messages'][:-1],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_tensors='pt').to(model.device)
        if inputs.shape[-1]+cfg['max_new_tokens']>cfg['max_sequence_length']:raise RuntimeError('Approved prompt plus preserved generation budget exceeds configured sequence length; no truncation or limit change was applied')
        for device in range(torch.cuda.device_count()):torch.cuda.synchronize(device)
        start=time.perf_counter()
        with torch.inference_mode():output=model.generate(inputs,attention_mask=torch.ones_like(inputs),do_sample=False,max_new_tokens=cfg['max_new_tokens'],use_cache=True,pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id)
        for device in range(torch.cuda.device_count()):torch.cuda.synchronize(device)
        elapsed=time.perf_counter()-start;new=output[0,inputs.shape[-1]:];text=tok.decode(new,skip_special_tokens=True);count=int(new.shape[-1])
        results.append(dict(output=text,generated_tokens=count,generation_seconds=elapsed,tokens_per_second=count/elapsed if elapsed else None,metrics=strict_production_score(folder,cfg['model_key'],row,text),semantic_evaluation='Mechanical contract/grounding only; not independent production-quality proof'))
        del inputs,output,new
    total=sum(r['generation_seconds'] for r in results);count=sum(r['generated_tokens'] for r in results)
    return dict(status='COMPLETED',approval=approval,records=results,generated_tokens=count,total_generation_seconds=total,tokens_per_second=count/total if total else None,first_token_latency='NOT_MEASURED_NO_STREAMER',deterministic_generation=True)


_INFERENCE_ACTIVE=False
def inference_forward_check(model,collator,encoded,cfg,output):
    import torch,time
    if any(p.requires_grad for p in model.parameters()):raise RuntimeError('Trainable model rejected by preflight')
    model.eval();results={}
    for device in range(torch.cuda.device_count()):torch.cuda.reset_peak_memory_stats(device)
    for split in ('train','validation'):
        sample=max(encoded[split],key=lambda x:len(x['input_ids']))
        batch={k:v.to(model.device) for k,v in collator(copy.deepcopy([sample])).items() if k!='labels'}
        for device in range(torch.cuda.device_count()):torch.cuda.synchronize(device)
        start=time.perf_counter()
        with torch.inference_mode():out=model(**batch)
        for device in range(torch.cuda.device_count()):torch.cuda.synchronize(device)
        if not torch.isfinite(out.logits).all() or tuple(out.logits.shape[:2])!=tuple(batch['input_ids'].shape):raise RuntimeError('Invalid inference output')
        results[split]=dict(latency_seconds=time.perf_counter()-start,logits_shape=list(out.logits.shape))
        del out,batch
    return dict(status='PASS',model_id=cfg['model_id'],revision=cfg['revision'],dataset_manifest_sha256=cfg['_dataset_manifest_sha256'],config_sha256=cfg['_config_sha256'],environment_sha256=digest(Path(output)/'environment.json'),preflight_kind='frozen_base_inference',results=results,trainable_parameters=0,training_feasibility='NOT_TESTED',base_weight_sha256=model._phase3310_weight_hashes,optimizer_steps=0)


def run_inference_preflight(cfg,collator,encoded,output,tok=None,sets=None,register_path=None,register_sha256=None):
    global _INFERENCE_ACTIVE
    if _INFERENCE_ACTIVE:raise RuntimeError('Another inference preflight is active; run models sequentially')
    import torch,gc,time
    output=Path(output);output.mkdir(parents=True,exist_ok=True);model=None
    _INFERENCE_ACTIVE=True
    report=dict(status='FAIL',model_id=cfg['model_id'],revision=cfg['revision'],tokenizer_revision=cfg['tokenizer_revision'],training_feasibility='NOT_TESTED',cuda_available=torch.cuda.is_available(),gpu_count=torch.cuda.device_count(),model_load='NOT_TESTED',generation_evaluation='NOT_TESTED')
    try:
        before=gpu_memory('before_inference_model',output);report['memory_before_load']=before
        start=time.perf_counter();model=load_inference_model(cfg);report['model_loading_seconds']=time.perf_counter()-start
        report.update(model_load='PASS',quantization_verified=model._phase3314_quantization,device_map={k:str(v) for k,v in model.hf_device_map.items()},memory_after_load=gpu_memory('after_inference_model',output))
        report.update(inference_forward_check(model,collator,encoded,cfg,output))
        for device in range(torch.cuda.device_count()):torch.cuda.reset_peak_memory_stats(device)
        generation=profile_generation(model,tok,Path(cfg.get('_package_path','')),cfg,sets or {},register_path,register_sha256)
        report['generation_evaluation']=generation
        report['peak_memory_after_generation']=gpu_memory('after_generation',output) if generation.get('status')=='COMPLETED' else None
        write_json(output/'generation_evaluation.json',generation)
    except Exception as exc:
        report.update(status='FAIL',error_type=type(exc).__name__,error=str(exc));raise
    finally:
        model=None;gc.collect()
        if torch.cuda.is_available():torch.cuda.empty_cache()
        _INFERENCE_ACTIVE=False
        report['memory_after_cleanup']=gpu_memory('after_inference_cleanup',output);report['cleanup_status']='PASS'
        baseline={d['device']:d.get('allocated_bytes',0) for d in report.get('memory_before_load',{}).get('devices',[])}
        report['cleanup_retained_allocation_bytes']={d['device']:max(0,d.get('allocated_bytes',0)-baseline.get(d['device'],0)) for d in report['memory_after_cleanup']['devices']}
        if any(value>128*1024*1024 for value in report['cleanup_retained_allocation_bytes'].values()):
            report.update(status='FAIL',cleanup_status='BLOCKED_RETAINED_ALLOCATION',cleanup_error='More than 128 MiB of additional allocated tensors remain; inspect references or restart kernel')
        report['cleanup_recovery_hardware_status']='MEASURED_REPORT_ONLY_NOT_TRAINING_FEASIBILITY'
        write_json(output/'gpu_forward.json',report)
    if report['status']!='PASS':raise RuntimeError('Inference preflight/cleanup failed; inspect gpu_forward.json')
    return report


def allocate_output(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    for index in range(1,10000):
        candidate=root/f'run-{index:04d}'
        try:candidate.mkdir();return candidate
        except FileExistsError:continue
    raise RuntimeError('Too many retained runs; select another OUTPUT_OVERRIDE')


def require_training_runtime_api(output):
    report=inspect_training_api();dependencies=dependency_report(installed_metadata())
    write_json(Path(output)/'training_api_compatibility.json',report)
    if report['status']!='PASS_STATIC_ONLY' or dependencies['inference_blockers'] or dependencies['training_blockers']:
        raise PermissionError('Training runtime API/dependency incompatibility; preserved hyperparameters will not be translated. Inspect training_api_compatibility.json')


_phase312_prepare_trainable_model=prepare_trainable_model
def prepare_trainable_model(authorized,approval,folder,cfg,manifest_hash,output):
    authorize_stage(authorized,approval,folder,cfg,manifest_hash,output)
    require_training_runtime_api(output)
    return _phase312_prepare_trainable_model(authorized,approval,folder,cfg,manifest_hash,output)

_phase312_create_trainer=create_trainer
def create_trainer(authorized,approval,folder,cfg,manifest_hash,model,tok,collator,encoded,output,resume=None):
    authorize_stage(authorized,approval,folder,cfg,manifest_hash,output)
    verify_recovery(output,folder,manifest_hash,resume)
    require_training_runtime_api(output)
    return _phase312_create_trainer(authorized,approval,folder,cfg,manifest_hash,model,tok,collator,encoded,output,resume)

_phase312_train_authorized=train_authorized
def train_authorized(authorized,approval,folder,cfg,manifest_hash,model,tok,collator,encoded,output,resume=None):
    authorize_stage(authorized,approval,folder,cfg,manifest_hash,output)
    verify_recovery(output,folder,manifest_hash,resume)
    require_training_runtime_api(output)
    return _phase312_train_authorized(authorized,approval,folder,cfg,manifest_hash,model,tok,collator,encoded,output,resume)

_phase312_export_and_reload=export_and_reload
def export_and_reload(authorized,approval,folder,cfg,manifest_hash,tok,output):
    authorize_stage(authorized,approval,folder,cfg,manifest_hash,output)
    require_training_runtime_api(output)
    return _phase312_export_and_reload(authorized,approval,folder,cfg,manifest_hash,tok,output)

"""Strict adapter for HF token lists, BatchEncoding and explicitly requested batches."""
from collections.abc import Mapping
from numbers import Integral

def input_ids(result, *, batched=False):
    if isinstance(result, Mapping):
        if 'input_ids' not in result:
            raise TypeError('Tokenizer mapping lacks input_ids')
        result = result['input_ids']
    if hasattr(result, 'detach') and hasattr(result, 'tolist'):
        result = result.detach().cpu().tolist()
    elif hasattr(result, 'tolist'):
        result = result.tolist()
    def sequence(value):
        if not isinstance(value, (list, tuple)) or not value:
            raise TypeError('Expected nonempty token ID sequence')
        if any(isinstance(x, bool) or not isinstance(x, Integral) or x < 0 for x in value):
            raise TypeError('Token IDs must be nonnegative integers in a flat sequence')
        return list(value)
    if batched:
        if not isinstance(result, (list, tuple)) or not result:
            raise TypeError('Expected explicit nonempty batch')
        return [sequence(row) for row in result]
    return sequence(result)

def require_exact_parity(custom, hf_result):
    left, right = input_ids(custom), input_ids(hf_result)
    if left != right:
        first = next((i for i, (a,b) in enumerate(zip(left,right)) if a != b), min(len(left),len(right)))
        raise ValueError('chat template parity: ' + str(dict(custom_length=len(left), hf_length=len(right), first_difference=first, custom_window=left[max(0,first-3):first+4], hf_window=right[max(0,first-3):first+4])))
    return True

def resolve_dataset_input(key, trusted_manifests, explicit, output):
    """Inspect the authoritative mount; never choose a conflicting manifest."""
    if key not in PINNED_IDENTITIES:
        raise PermissionError('Unknown model identity')
    if explicit:
        root=Path(explicit)
    elif key=='8b':
        root=Path('/kaggle/input/datasets/nithinchandrab/insightos2-datasets-8b')
    else:
        raise RuntimeError('BLOCKED: supply independent '+key+' dataset directory via INPUT_OVERRIDE; no Kaggle slug established')
    if not root.is_dir():
        raise FileNotFoundError('Dataset mount missing: '+str(root))
    files=sorted(p for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    candidates=[]
    for p in files:
        if p.name=='manifest.json':
            value=json.loads(p.read_bytes())
            if value.get('splits') is not None or value.get('model_key') is not None:
                candidates.append(p)
    report=dict(model_key=key,root=str(root.resolve()),inventory=[dict(path=str(p.resolve()),bytes=p.stat().st_size) for p in files],candidate_manifests=[str(p.resolve()) for p in candidates])
    write_json(Path(output)/'dataset_inventory.json',report)
    if len(candidates)!=1:
        raise RuntimeError('Dataset ambiguity/missing manifest: '+str(report['candidate_manifests']))
    manifest=candidates[0]
    if digest(manifest) not in trusted_manifests:
        raise PermissionError('Dataset manifest is not a verified package identity; retain original files and report integration blocked: '+str(manifest))
    cfg,metadata,sets=load_package(manifest.parent,key,digest(manifest))
    report.update(manifest=str(manifest.resolve()),manifest_sha256=digest(manifest),original_manifest=metadata,resolved_splits={s:str((manifest.parent/(s+'.jsonl')).resolve()) for s in sets},counts={s:len(rows) for s,rows in sets.items()},quality=json.loads((manifest.parent/'quality.json').read_bytes()),status='INTEGRITY_VERIFIED_NOT_APPROVED')
    write_json(Path(output)/'dataset_inventory.json',report)
    return manifest.parent

API_SOURCE_PINS = {'optimization.py': '985f8bef608fa57dd2c01e93869424ad193ffe82f03390f22cfd3d3ca99dad27', 'trainer.py': '33ef308cf53cd54511823f05d8888eb25d6bd567c4ef0c777b51abd65306bbef', 'training_args.py': '79f2569ffcb0fd842e5ca827bd180dfa2f02f5ace42f6c2906c2c289c8c0bd68'}
"""Phase 3.3.16 targeted, fail-closed API adaptation and inference-only reporting."""
import math


def inspect_training_api():
    report = _phase315_inspect_training_api()
    if report.get('transformers_version') != '5.20.2':
        report['warmup_mechanism'] = 'DIRECT_WARMUP_RATIO' if report.get('status') == 'PASS_STATIC_ONLY' else 'UNESTABLISHED'
        return report
    report['raw_missing_training_arguments'] = list(report.get('missing_training_arguments', []))
    try:
        dist = package_metadata.distribution('transformers')
        actual = {name: digest(Path(dist.locate_file('transformers/' + name))) for name in API_SOURCE_PINS}
        if actual != API_SOURCE_PINS:
            raise ValueError('Installed 5.20.2 source differs from independently inspected wheel')
        if report.get('missing_training_arguments') != ['warmup_ratio'] or report.get('missing_trainer_arguments'):
            raise ValueError('Unexpected TrainingArguments or Trainer API')
        report.update(status='PASS_STATIC_ONLY', missing_training_arguments=[], warmup_mechanism='WARMUP_STEPS_FLOAT_RATIO', warmup_semantics='ceil(num_training_steps * unchanged cfg.warmup_ratio)', source_sha256=actual, reason='5.20.2 documents float warmup_steps in [0,1) as ratio; get_warmup_steps and Trainer.create_scheduler verified from pinned source', runtime_introspection='NOT_RUN_IN_PREFLIGHT_NO_TRAINING_IMPORTS', training_authorized=False)
    except Exception as exc:
        report.update(status='BLOCKED', warmup_mechanism='UNESTABLISHED', reason=str(exc))
    return report


def warmup_api_kwargs(cfg):
    """Only called by the existing authorized factory; never mutate preserved config."""
    ratio = cfg.get('warmup_ratio')
    if type(ratio) is not float or not math.isfinite(ratio) or not 0 <= ratio < 1:
        raise PermissionError('Unestablished warmup ratio semantics')
    report = inspect_training_api()
    if report.get('status') != 'PASS_STATIC_ONLY':
        raise PermissionError('Warmup API compatibility not established')
    mechanism = report.get('warmup_mechanism')
    if mechanism == 'DIRECT_WARMUP_RATIO':
        return {'warmup_ratio': ratio}
    if mechanism == 'WARMUP_STEPS_FLOAT_RATIO':
        return {'warmup_steps': ratio}
    raise PermissionError('Unknown warmup API mechanism')


def expected_warmup_steps(cfg, num_training_steps):
    if type(num_training_steps) is not int or num_training_steps < 0:
        raise ValueError('Nonnegative integer total optimizer steps required')
    ratio = cfg.get('warmup_ratio')
    if type(ratio) is not float or not math.isfinite(ratio) or not 0 <= ratio < 1:
        raise ValueError('Invalid preserved warmup ratio')
    return math.ceil(num_training_steps * ratio)


def feasibility(cfg, output):
    """Report measured inference separately from unexecuted training capabilities."""
    if PINNED_IDENTITIES.get(cfg.get('model_key')) != (cfg.get('model_id'), cfg.get('revision')):
        raise PermissionError('Unknown model identity in feasibility report')
    output = Path(output)
    report = dict(model_id=cfg['model_id'], revision=cfg['revision'], inference_status='NOT_RUN', inference_multi_gpu_status='NOT_RUN', training_status='TRAINING_UNAUTHORIZED', training_multi_gpu_status='TRAINING_MULTI_GPU_UNVERIFIED', backward_status='BACKWARD_PASS_UNTESTED', optimizer_memory_status='OPTIMIZER_MEMORY_UNTESTED', lora_construction='NOT_TESTED', gradient_checkpointing='NOT_TESTED_UNDER_TRAINING', gradient_accumulation='NOT_TESTED_UNDER_TRAINING', convergence='NOT_TESTED', adapter_export_reload='NOT_TESTED', training_fit='UNVERIFIED', training_placement=cfg['placement'], training_authorized=False, memory_accounting='Separate per-device pools; no unified VRAM claim', generation_evaluation='NOT_RUN', devices=[])
    path = output / 'gpu_forward.json'
    if path.exists():
        try:
            evidence = json.loads(path.read_bytes())
            required = dict(status='PASS', model_id=cfg['model_id'], revision=cfg['revision'], dataset_manifest_sha256=cfg['_dataset_manifest_sha256'], config_sha256=cfg['_config_sha256'], preflight_kind='frozen_base_inference', trainable_parameters=0, optimizer_steps=0, cleanup_status='PASS', training_feasibility='NOT_TESTED')
            if any(evidence.get(k) != v for k, v in required.items()):
                raise ValueError('Inference evidence identity, lifecycle or completion mismatch')
            if any(type(evidence.get(k)) is not int for k in ('trainable_parameters','optimizer_steps')):
                raise ValueError('Inference lifecycle counters must be integers, not approval-like booleans')
            if not all(s in evidence.get('results', {}) for s in ('train', 'validation')):
                raise ValueError('Missing train/validation forward evidence')
            devices = evidence.get('memory_after_load', {}).get('devices', [])
            ids = [d['device'] for d in devices]
            if not ids or any(type(i) is not int or i < 0 for i in ids) or len(ids) != len(set(ids)):
                raise ValueError('Invalid per-device memory evidence')
            for d in devices:
                if not all(type(d.get(k)) is int and d[k] >= 0 for k in ('total_bytes','allocated_bytes','reserved_bytes')):
                    raise ValueError('Invalid per-device memory counters')
            used = set()
            for value in evidence.get('device_map', {}).values():
                if type(value) is int:used.add(value)
                elif isinstance(value, str) and value.removeprefix('cuda:').isdigit():used.add(int(value.removeprefix('cuda:')))
                else:raise ValueError('Unsupported/offloaded inference device')
            if not used or not used <= set(ids):
                raise ValueError('Inference device map lacks corresponding memory evidence')
            report.update(inference_status='INFERENCE_FORWARD_VERIFIED', inference_multi_gpu_status='INFERENCE_MULTI_GPU_VERIFIED' if len(used) > 1 else 'INFERENCE_SINGLE_GPU_VERIFIED', inference_devices=sorted(used), devices=devices, device_map=evidence['device_map'], model_loading_seconds=evidence.get('model_loading_seconds'), cleanup_status='PASS', generation_evaluation=evidence.get('generation_evaluation', {}).get('status', 'NOT_RUN'), evidence_sha256=digest(path))
        except (ValueError,KeyError,TypeError) as exc:
            report.update(inference_status='BLOCKED_INVALID_EVIDENCE', inference_multi_gpu_status='UNVERIFIED', evidence_error=str(exc))
    write_json(output / 'feasibility.json', report)
    return report
