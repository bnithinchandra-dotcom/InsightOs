"""Controlled QLoRA entry point. No command in preparation invokes training."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from gate import BASE, load_rows, run_gate


def encode_record(tokenizer, messages, max_length):
    full = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=False)
    if len(full) > max_length:
        raise ValueError(f"sequence exceeds {max_length} tokens: {len(full)}")
    labels = [-100] * len(full)
    previous = []
    for message in messages:
        current = previous + [message]
        before_ids = tokenizer.apply_chat_template(previous, tokenize=True, add_generation_prompt=False) if previous else []
        after_ids = tokenizer.apply_chat_template(current, tokenize=True, add_generation_prompt=False)
        if after_ids[:len(before_ids)] != before_ids:
            raise ValueError("Chat-template prefixes are not stable; cannot mask assistant loss safely")
        if message["role"] == "assistant":
            labels[len(before_ids):len(after_ids)] = after_ids[len(before_ids):]
        previous = current
    if not any(label != -100 for label in labels):
        raise ValueError("No assistant completion tokens")
    return {"input_ids": full, "attention_mask": [1] * len(full), "labels": labels}


def collator(pad_id):
    import torch
    def pad(batch):
        length = max(len(item["input_ids"]) for item in batch)
        return {key: torch.tensor([item[key] + [value] * (length - len(item[key])) for item in batch], dtype=torch.long) for key, value in (("input_ids", pad_id), ("attention_mask", 0), ("labels", -100))}
    return pad


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=("8b", "4b", "0_6b"))
    parser.add_argument("--mode", choices=("structural-dry-run", "dry-run", "train", "evaluate-heldout"), default="structural-dry-run")
    parser.add_argument("--resume-from-checkpoint")
    args = parser.parse_args()
    config = json.loads((BASE / f"TRAINING_CONFIGURATIONS/{args.model}_qlora_v1.json").read_text(encoding="utf-8"))
    if args.mode in {"train", "evaluate-heldout"} and os.environ.get("INSIGHTOS_TRAINING_AUTHORIZED") != "YES":
        raise SystemExit("Separate training/evaluation authorization is required")
    tokenizer = None
    if args.mode != "structural-dry-run":
        try:
            from transformers import AutoTokenizer
            tokenizer = AutoTokenizer.from_pretrained(config["model_id"], revision=config["revision"], local_files_only=args.mode == "dry-run", trust_remote_code=False)
            if tokenizer.pad_token_id is None:
                tokenizer.pad_token = tokenizer.eos_token
        except Exception as error:
            print(json.dumps({"passed": False, "blocker": "tokenizer_unavailable_or_unverified", "detail": str(error)}))
            raise SystemExit(2)
    result = run_gate(args.model, tokenizer=tokenizer)
    if args.mode == "structural-dry-run":
        result["structural_checks_passed"] = not [e for e in result["errors"] if e not in {"tokenizer_compatibility_unverified", "record_approval_or_semantic_resolution_pending"}]
    print(json.dumps(result, indent=2))
    if not result["passed"]:
        raise SystemExit(2)
    if args.mode in {"structural-dry-run", "dry-run"}:
        return
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig, Trainer, TrainingArguments
    if not torch.cuda.is_available():
        raise SystemExit("CUDA is required for the configured QLoRA run")
    total_gb = torch.cuda.get_device_properties(0).total_memory / 2**30
    if total_gb < config["minimum_vram_gb_estimate"]:
        raise SystemExit(f"GPU VRAM {total_gb:.1f} GiB is below the unverified estimate; re-evaluate hardware")
    compute_dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=compute_dtype)
    model = AutoModelForCausalLM.from_pretrained(config["model_id"], revision=config["revision"], quantization_config=quant, device_map="auto", trust_remote_code=False)
    if args.mode == "train":
        model = get_peft_model(model, LoraConfig(r=config["lora_rank"], lora_alpha=config["lora_alpha"], lora_dropout=config["lora"]["dropout"], target_modules=config["lora"]["target_modules"], task_type="CAUSAL_LM"))
    else:
        if not args.resume_from_checkpoint:
            raise SystemExit("Held-out evaluation requires an explicit trained adapter path")
        model = PeftModel.from_pretrained(model, args.resume_from_checkpoint)
    rows = {split: load_rows(BASE / config["dataset"][split]) for split in ("train", "validation", "held_out")}
    encoded = {split: [encode_record(tokenizer, row["messages"], config["max_sequence_length"]) for row in items] for split, items in rows.items()}
    output_dir = BASE / config["output_directory"]
    kwargs = dict(output_dir=str(output_dir), per_device_train_batch_size=config["batch_size"], per_device_eval_batch_size=config["eval_batch_size"], gradient_accumulation_steps=config["gradient_accumulation_steps"], learning_rate=config["learning_rate"], num_train_epochs=config["epochs"], lr_scheduler_type=config["scheduler"], warmup_ratio=config["warmup_ratio"], weight_decay=config["weight_decay"], logging_steps=config["logging_steps"], save_steps=config["save_steps"], eval_steps=config["eval_steps"], save_strategy="steps", eval_strategy="steps", gradient_checkpointing=config["gradient_checkpointing"], seed=config["seed"], report_to="none", remove_unused_columns=False, bf16=compute_dtype == torch.bfloat16, fp16=compute_dtype == torch.float16)
    trainer = Trainer(model=model, args=TrainingArguments(**kwargs), train_dataset=encoded["train"], eval_dataset=encoded["validation"], data_collator=collator(tokenizer.pad_token_id))
    if args.mode == "train":
        trainer.train(resume_from_checkpoint=args.resume_from_checkpoint)
        trainer.save_model(str(output_dir / "final_adapter"))
        tokenizer.save_pretrained(str(output_dir / "final_adapter"))
        (output_dir / "validation_metrics.json").write_text(json.dumps(trainer.evaluate(encoded["validation"]), indent=2) + "\n", encoding="utf-8")
    else:
        (output_dir / "held_out_metrics.json").write_text(json.dumps(trainer.evaluate(encoded["held_out"]), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
