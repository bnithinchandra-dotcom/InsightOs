"""Generate provisional, model-specific experiment cards; no training is run."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = {
    "8b": ("Qwen/Qwen3-8B", "b968826d9c46dd6066d109eabc6255188de91218", "orchestrator"),
    "4b": ("Qwen/Qwen3-4B", "1cfa9a7208912126459214e8b04321603b3df60c", "analytics"),
    "0_6b": ("Qwen/Qwen3-0.6B", "c1899de289a04d12100db370d81485cdf75e47ca", "presentation"),
}
EXPERIMENTS = [
    ("8b", "qlora", "fp16", 16, 32, 2e-5, 4096, 1, 8, ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]),
    ("4b", "qlora", "fp16", 24, 48, 4e-5, 3072, 1, 8, ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]),
    ("4b", "lora", "bf16", 16, 32, 2e-5, 3072, 1, 4, ["q_proj", "k_proj", "v_proj", "o_proj"]),
    ("0_6b", "lora", "bf16", 32, 64, 5e-5, 2048, 4, 4, ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]),
    ("0_6b", "full", "bf16", None, None, 5e-6, 2048, 2, 4, []),
]
OUT = ROOT / "v2"
OUT.mkdir(exist_ok=True)
for key, method, precision, rank, alpha, lr, context, batch, accumulation, modules in EXPERIMENTS:
    model_id, revision, role = MODELS[key]
    config = {
        "config_version": "training-framework-v2", "status": "provisional_unverified", "training_authorized": False,
        "model_key": key, "model_id": model_id, "revision": revision, "role": role,
        "method": method, "precision": precision, "framework": "unsloth+trl+peft" if method != "full" else "trl+transformers",
        "quantization": {"load_in_4bit": method == "qlora", "quant_type": "nf4", "double_quant": True} if method == "qlora" else None,
        "lora": {"rank": rank, "alpha": alpha, "dropout": 0.0, "target_modules": modules} if rank else None,
        "learning_rate": lr, "max_sequence_length": context, "per_device_train_batch_size": batch,
        "gradient_accumulation_steps": accumulation, "per_device_eval_batch_size": 1,
        "assistant_only_loss": True, "packing": False, "truncation_policy": "reject_overlength_before_training",
        "chat_template": "pinned Qwen3 tokenizer template with TRL generation markers", "eos_token": "<|im_end|>",
        "special_token_ids": {"im_start": 151644, "im_end": 151645, "endoftext": 151643},
        "dataset": {split: f"DATASETS/{key}/{split}.jsonl" for split in ("train", "validation", "held_out")},
        "held_out_policy": "final evaluation only; never train or select hyperparameters",
        "environment_file": "TRAINING_PIPELINE/requirements-kaggle-v2.txt",
        "output_directory": f"artifacts/v2/{key}_{method}_{precision}",
        "required_before_training": ["record_level_acceptance", "actual_kaggle_gpu_and_package_probe", "tokenizer_mask_probe", "measured_model_memory", "explicit_training_authorization"],
        "experiment_note": "Initial comparison candidate only; tune rank, modules, learning rate, context, and batch from measured memory and validation evidence.",
    }
    (OUT / f"{key}_{method}_{precision}.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
