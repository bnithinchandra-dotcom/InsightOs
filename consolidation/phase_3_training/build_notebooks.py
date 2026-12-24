"""Generate per-role Kaggle preparation notebooks against the frozen manifest."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def code(source):
    compile(source, "<kaggle-cell>", "exec")
    return dict(cell_type="code", metadata={}, execution_count=None, outputs=[], source=source.splitlines(True))


for folder in sorted((ROOT/"packages").iterdir()):
    digest = hashlib.sha256((folder/"manifest.json").read_bytes()).hexdigest()
    token = json.loads((ROOT/"tokenizer_results.json").read_bytes())[folder.name]
    setup = f"""from pathlib import Path
import sys, json, platform, importlib.metadata as md, hashlib
ROOT = Path('/kaggle/input/insightos-phase3')
folder = ROOT / 'packages' / {folder.name!r}
manifest_sha = {digest!r}
cfg = json.loads((folder / 'training_config.json').read_bytes())
print(platform.platform(), sys.version)
for line in (ROOT/'requirements-linux-py311.lock').read_text().splitlines():
    line = line.strip()
    if line and not line.startswith('#'):
        name, expected = line.split('==')
        actual = md.version(name).split('+')[0]
        if actual != expected:
            raise RuntimeError((name, expected, actual))
if sys.version_info[:2] != (3,11):
    raise RuntimeError('Candidate image requires Python 3.11')
import torch
if not torch.cuda.is_available() or torch.version.cuda != '12.8':
    raise RuntimeError('Candidate image requires CUDA 12.8')
print(torch.cuda.get_device_name(), torch.cuda.get_device_capability(), torch.cuda.mem_get_info())
if cfg['precision']=='bf16' and not torch.cuda.is_bf16_supported():
    raise RuntimeError('BF16 unavailable')
"""
    probe = f"""from huggingface_hub import snapshot_download
sys.path.insert(0,str(ROOT))
from preflight import verify, sha
snapshot = Path(snapshot_download(cfg['tokenizer_id'],revision=cfg['tokenizer_revision'],
                                 allow_patterns=['tokenizer.json','tokenizer_config.json']))
if sha(snapshot/'tokenizer.json') != {token['tokenizer_sha256']!r} or sha(snapshot/'tokenizer_config.json') != {token['tokenizer_config_sha256']!r}:
    raise ValueError('Tokenizer artifact digest mismatch')
print(verify(folder,snapshot,manifest_sha))
"""
    memory = """# Optional allocation/forward/backward feasibility test. No optimizer step.
RUN_MEMORY_PROBE = False
if RUN_MEMORY_PROBE:
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig, set_seed
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    set_seed(cfg['seed'])
    dtype = torch.bfloat16 if cfg['precision']=='bf16' else torch.float16
    kwargs = dict(revision=cfg['revision'], torch_dtype=dtype, device_map={'':0})
    if cfg['method']=='qlora':
        kwargs['quantization_config'] = BitsAndBytesConfig(load_in_4bit=True,
            bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype)
    model = AutoModelForCausalLM.from_pretrained(cfg['model_id'], **kwargs)
    if cfg['method']=='qlora':
        model = prepare_model_for_kbit_training(model)
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
    adapter = cfg['lora']
    model = get_peft_model(model,LoraConfig(task_type='CAUSAL_LM',r=adapter['rank'],
        lora_alpha=adapter['alpha'],lora_dropout=adapter['dropout'],target_modules=adapter['target_modules']))
    ids = torch.ones((cfg['per_device_train_batch_size'],cfg['max_sequence_length']),device='cuda',dtype=torch.long)
    torch.cuda.reset_peak_memory_stats()
    loss = model(input_ids=ids,labels=ids).loss
    loss.backward()
    torch.cuda.synchronize()
    print('peak allocated, reserved, free',torch.cuda.max_memory_allocated(),torch.cuda.max_memory_reserved(),torch.cuda.mem_get_info()[0])
    model.zero_grad(set_to_none=True)
"""
    book = dict(nbformat=4,nbformat_minor=4,metadata={"kernelspec":{"display_name":"Python 3","language":"python","name":"python3"}},
                cells=[dict(cell_type="markdown",metadata={},source=[
                    f"# Qwen3 {folder.name} preparation\n",
                    "Attach the phase_3_training directory as insightos-phase3. Use the pinned environment. The optional memory probe loads weights. Training requires a separate reviewed release."]),
                    code(setup),code(probe),code(memory),
                    code("""# Trainer construction becomes possible after accepted validation data is available.
if RUN_MEMORY_PROBE:
    from trainer_setup import build_trainer
    trainer = build_trainer(model, folder, snapshot, '/kaggle/working/phase3-adapter')
    batch = next(iter(trainer.get_train_dataloader()))
    if (batch['labels'][batch['attention_mask']==0] != -100).any():
        raise ValueError('Padding is supervised')
""")])
    (folder/f"Qwen3_{folder.name}_preparation.ipynb").write_text(json.dumps(book,indent=1)+"\n",encoding="utf8")
