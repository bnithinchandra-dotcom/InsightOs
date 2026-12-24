"""Produce Phase 2.1 notebook copies with actual-data identity preflight."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
PHASE2 = BASE.parent / "phase_2_full_resolution"
SPECS = [
    ("8b", "Qwen3_8B_Orchestrator_Training.ipynb"),
    ("4b", "Qwen3_4B_Analytics_Training.ipynb"),
    ("0_6b", "Qwen3_0_6B_Presentation_Training.ipynb"),
]


def replace_cell(book, index, source):
    book["cells"][index]["source"] = source.splitlines(keepends=True)


for model, filename in SPECS:
    package = BASE / "05_kaggle" / "packages" / model / "phase2_dataset"
    package.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for split in ("train", "validation", "held_out"):
        src = BASE / "03_datasets" / model / f"{split}.jsonl"
        dst = package / src.name
        shutil.copyfile(src, dst)
        hashes[split] = hashlib.sha256(dst.read_bytes()).hexdigest()
    shutil.copyfile(BASE / "03_datasets" / model / "record_register.jsonl", package / "record_register.jsonl")
    config = PHASE2 / "06_training_configs" / model / "phase2_dataset/training_config.json"
    shutil.copyfile(config, package / "training_config.json")
    (package / "dataset_hashes.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    old = PHASE2 / "07_kaggle_notebooks" / filename
    book = json.loads(old.read_text(encoding="utf-8"))
    replace_cell(book, 1, "## Dataset attachment\nAttach the private Phase 2.1 package for this model as `/kaggle/input/insightos-phase2/phase2_dataset`. Read-only preflight runs with training authorization disabled. Model loading and every training step remain gated.\n")
    replace_cell(book, 10, '''def canonical_sha(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def read_rows(split):
    path = DATA_ROOT / f'{split}.jsonl'
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
rows = {name: read_rows(name) for name in ('train', 'validation', 'held_out')}
register = [json.loads(line) for line in (DATA_ROOT/'record_register.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
assert len(register) == sum(len(group) for group in rows.values()), 'manifest count mismatch'
identities = set()
record_hashes = set()
for split in ('train', 'validation', 'held_out'):
    items = [item for item in register if item['split'] == split]
    assert len(items) == len(rows[split]), f'{split}: manifest split count mismatch'
    for ordinal, (row, item) in enumerate(zip(rows[split], items), 1):
        assert item['ordinal'] == ordinal, f'{split}:{ordinal}: manifest order changed'
        assert item['candidate_hash'] == canonical_sha(row), f'{split}:{ordinal}: altered record'
        assert item['candidate_hash'] not in record_hashes, f'{split}:{ordinal}: duplicate record across splits'
        record_hashes.add(item['candidate_hash'])
        identity = (split, ordinal, item['source_hash'])
        assert identity not in identities, f'{split}:{ordinal}: duplicate identity'
        identities.add(identity)
print({'split_counts':{key:len(value) for key,value in rows.items()}, 'manifest_records':len(register), 'accepted':sum(item['status'] in ('accepted','corrected_and_accepted') for item in register)})
''')
    replace_cell(book, 12, '''from transformers import AutoTokenizer
from trl.chat_template_utils import get_training_chat_template
tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, revision=REVISION, trust_remote_code=False)
assert tokenizer.convert_tokens_to_ids('<|im_start|>') == 151644
assert tokenizer.convert_tokens_to_ids('<|im_end|>') == 151645
assert tokenizer.convert_tokens_to_ids('<|endoftext|>') == 151643
training_template = get_training_chat_template(tokenizer, require_prefix_preservation=False)
if training_template is not None:
    tokenizer.chat_template = training_template
assert 'generation' in tokenizer.chat_template and 'endgeneration' in tokenizer.chat_template, 'Qwen3 assistant mask markers missing'
''')
    replace_cell(book, 16, '''CONFIG = json.loads((DATA_ROOT/'training_config.json').read_text(encoding='utf-8'))
assert CONFIG['model_id'] == MODEL_ID and CONFIG['revision'] == REVISION, 'model assignment mismatch'
accepted = all(item['status'] in ('accepted','corrected_and_accepted') for item in register)
print({'dataset_accepted':accepted, 'training_authorized':CONFIG['training_authorized']})
if not accepted or not CONFIG['training_authorized']:
    raise PermissionError('Read-only preflight complete. Dataset acceptance and training authorization are required before model loading.')
assert CONFIG['max_sequence_length'] >= max(token_probe(row) for row in rows['train']+rows['validation']), 'truncation would occur'
''')
    replace_cell(book, 24, '''SMOKE_STEP_AUTHORIZED = False  # Set true only after a separate explicit user authorization
FULL_TRAINING_AUTHORIZED = False  # Set true only after a separate explicit user authorization
RESUME_FROM_CHECKPOINT = None  # Or an existing checkpoint path under OUTPUT_ROOT
assert not (RUN_SMOKE_STEP and RUN_FULL_TRAINING)
if RUN_SMOKE_STEP:
    assert SMOKE_STEP_AUTHORIZED and CONFIG['training_authorized'], 'Smoke optimizer step is not authorized'
    trainer.args.max_steps = 1
    trainer.train(resume_from_checkpoint=RESUME_FROM_CHECKPOINT)
elif RUN_FULL_TRAINING:
    assert FULL_TRAINING_AUTHORIZED and CONFIG['training_authorized'], 'Full training is not authorized'
    trainer.train(resume_from_checkpoint=RESUME_FROM_CHECKPOINT)
else:
    print('No optimizer step executed. Training authorization is absent.')
''')
    replace_cell(book, 26, '''if RUN_SMOKE_STEP or RUN_FULL_TRAINING:
    export = OUTPUT_ROOT / 'final_adapter'
    export.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(export))
    tokenizer.save_pretrained(str(export))
    (OUTPUT_ROOT/'training_config.json').write_text(json.dumps(CONFIG, indent=2), encoding='utf-8')
    (OUTPUT_ROOT/'trainer_log_history.json').write_text(json.dumps(trainer.state.log_history, indent=2), encoding='utf-8')
    (OUTPUT_ROOT/'package_versions.json').write_text(json.dumps(installed, indent=2), encoding='utf-8')
    (OUTPUT_ROOT/'dataset_hashes.json').write_text(json.dumps(expected_hashes, indent=2), encoding='utf-8')
    (OUTPUT_ROOT/'reproducibility.json').write_text(json.dumps({'model_id': MODEL_ID, 'revision': REVISION, 'seed': SEED, 'method': CONFIG['method']}, indent=2), encoding='utf-8')
    artifact_hashes = {str(path.relative_to(OUTPUT_ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in OUTPUT_ROOT.rglob('*') if path.is_file()}
    (OUTPUT_ROOT/'artifact_hashes.json').write_text(json.dumps(artifact_hashes, indent=2), encoding='utf-8')
    print({'artifact_directory':str(OUTPUT_ROOT),'files':len(artifact_hashes)})
else:
    print('Export skipped because no training step was authorized.')
''')
    book['cells'][0]['source'] = [f"# {book['cells'][0]['source'][0].strip()} — Phase 2.1\n", "\n", "This notebook is a versioned preparation artifact. The dataset preflight can run without training authorization. No Kaggle execution is claimed.\n"]
    target = BASE / "05_kaggle" / filename
    target.write_text(json.dumps(book, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(model, target)
