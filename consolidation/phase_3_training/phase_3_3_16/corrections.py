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
