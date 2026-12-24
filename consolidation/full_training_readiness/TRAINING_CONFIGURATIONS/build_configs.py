"""Versioned preparation configs; no training is authorized by these files."""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
COMMON = {"config_version": "full-readiness-v1", "method": "QLoRA", "quantization": {"load_in_4bit": True, "type": "nf4", "double_quantization": True, "compute_dtype": "bfloat16_if_supported_else_float16"}, "lora": {"target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"], "dropout": 0.05}, "scheduler": "cosine", "warmup_ratio": 0.03, "weight_decay": 0.01, "epochs": 1, "batch_size": 1, "eval_batch_size": 1, "gradient_checkpointing": True, "seed": 20261212, "save_steps": 100, "eval_steps": 100, "logging_steps": 10, "packing": False, "assistant_completion_only_loss": True, "truncation": "reject", "report_to": "none", "training_authorized": False, "hardware_verified": False}
MODELS = {
    "8b": {"model_id": "Qwen/Qwen3-8B", "revision": "b968826d9c46dd6066d109eabc6255188de91218", "role": "orchestrator", "max_sequence_length": 4096, "lora_rank": 16, "lora_alpha": 32, "learning_rate": 2e-5, "gradient_accumulation_steps": 8, "minimum_vram_gb_estimate": 32},
    "4b": {"model_id": "Qwen/Qwen3-4B", "revision": "1cfa9a7208912126459214e8b04321603b3df60c", "role": "analytics", "max_sequence_length": 2048, "lora_rank": 8, "lora_alpha": 16, "learning_rate": 2e-5, "gradient_accumulation_steps": 8, "minimum_vram_gb_estimate": 24},
    "0_6b": {"model_id": "Qwen/Qwen3-0.6B", "revision": "c1899de289a04d12100db370d81485cdf75e47ca", "role": "presentation", "max_sequence_length": 8192, "lora_rank": 8, "lora_alpha": 16, "learning_rate": 5e-5, "gradient_accumulation_steps": 4, "minimum_vram_gb_estimate": 16},
}


def build():
    for model, specific in MODELS.items():
        config = {**COMMON, **specific, "dataset": {split: (BASE / f"DATASETS/{model}/{split}.jsonl").relative_to(BASE).as_posix() for split in ("train", "validation", "held_out")}, "output_directory": f"artifacts/{model}", "evaluation_suite": f"EVALUATION_PIPELINES/{model}_suite.json", "held_out_policy": "final evaluation only; never train or select hyperparameters"}
        (OUT / f"{model}_qlora_v1.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return len(MODELS)


if __name__ == "__main__":
    print(build())
