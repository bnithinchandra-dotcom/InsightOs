"""Guarded TRL SFT entry point. No execution without both acceptance and explicit authorization."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from preflight_v2 import inspect
from mask_probe_v2 import probe

BASE = Path(__file__).resolve().parents[1]


def assert_authorized(config_path: Path, mode: str) -> dict:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if mode == "smoke" and os.environ.get("INSIGHTOS_AUTHORIZE_SMOKE_STEP") != "YES":
        raise PermissionError("A forward/backward optimizer step needs explicit smoke-test authorization")
    if mode == "train" and os.environ.get("INSIGHTOS_AUTHORIZE_FULL_TRAINING") != "YES":
        raise PermissionError("Full training needs explicit authorization")
    if not config.get("training_authorized"):
        raise PermissionError("Configuration is deliberately training-disabled")
    result = inspect(config_path)
    if not result["training_ready"]:
        raise RuntimeError("Preflight failed: " + ", ".join(result["errors"]))
    mask = probe(config_path)
    if not mask["mask_valid"]:
        raise RuntimeError("Assistant label mask probe failed: " + ", ".join(mask["errors"]))
    return config


def run(config_path: Path, mode: str, resume_from_checkpoint: str | None = None) -> None:
    config = assert_authorized(config_path, mode)
    import torch
    from datasets import Dataset
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    if config["method"] == "full":
        model = AutoModelForCausalLM.from_pretrained(config["model_id"], revision=config["revision"], torch_dtype=torch.bfloat16, trust_remote_code=False)
        tokenizer = AutoTokenizer.from_pretrained(config["model_id"], revision=config["revision"], trust_remote_code=False)
    else:
        from unsloth import FastLanguageModel
        model, tokenizer = FastLanguageModel.from_pretrained(model_name=config["model_id"], revision=config["revision"], max_seq_length=config["max_sequence_length"], load_in_4bit=config["method"] == "qlora", dtype=torch.bfloat16 if config["precision"] == "bf16" else torch.float16)
        lora = config["lora"]
        model = FastLanguageModel.get_peft_model(model, r=lora["rank"], lora_alpha=lora["alpha"], lora_dropout=lora["dropout"], target_modules=lora["target_modules"], use_gradient_checkpointing="unsloth")
    tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token

    def read(split: str) -> Dataset:
        path = BASE / config["dataset"][split]
        return Dataset.from_list([{"messages": json.loads(line)["messages"]} for line in path.read_text(encoding="utf-8").splitlines() if line.strip()])

    output = BASE / config["output_directory"]
    args = SFTConfig(output_dir=str(output), max_length=config["max_sequence_length"], assistant_only_loss=True, packing=False, eos_token="<|im_end|>", per_device_train_batch_size=config["per_device_train_batch_size"], per_device_eval_batch_size=config["per_device_eval_batch_size"], gradient_accumulation_steps=config["gradient_accumulation_steps"], learning_rate=config["learning_rate"], bf16=config["precision"] == "bf16", fp16=config["precision"] == "fp16", save_strategy="steps", save_steps=100, eval_strategy="steps", eval_steps=100, logging_steps=10, report_to="none", seed=20261212, max_steps=1 if mode == "smoke" else -1, num_train_epochs=1)
    trainer = SFTTrainer(model=model, args=args, train_dataset=read("train"), eval_dataset=read("validation"), processing_class=tokenizer)
    trainer.train(resume_from_checkpoint=resume_from_checkpoint)
    output.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(output / "final_adapter"))
    tokenizer.save_pretrained(str(output / "final_adapter"))
    (output / "experiment_config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    (output / "trainer_log_history.json").write_text(json.dumps(trainer.state.log_history, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("--mode", choices=["smoke", "train"], required=True)
    parser.add_argument("--resume-from-checkpoint")
    cli = parser.parse_args()
    run(cli.config, cli.mode, cli.resume_from_checkpoint)
