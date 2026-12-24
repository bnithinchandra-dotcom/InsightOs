"""Construct a Trainer for a future reviewed package. Construction performs no fit."""
import json


def build_trainer(model, folder, snapshot, output_dir):
    from datasets import Dataset
    from jinja2 import Environment
    from tokenizers import Tokenizer
    from transformers import AutoTokenizer, DataCollatorForSeq2Seq, Trainer, TrainingArguments
    from preflight import check, encode

    cfg = json.loads((folder/"training_config.json").read_bytes())
    vocab = Tokenizer.from_file(str(snapshot/"tokenizer.json"))
    tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, padding_side="right")
    check(tokenizer.pad_token_id == 151643 and tokenizer.eos_token_id == 151645, "special token mapping")
    template = Environment(trim_blocks=True,lstrip_blocks=True).from_string(tokenizer.chat_template)
    sets = {}
    for split in ("train","validation"):
        examples = []
        for line in (folder/(split+".jsonl")).read_bytes().splitlines():
            row = json.loads(line)
            sample = encode(row["messages"], template, vocab)
            check(len(sample["labels"]) <= cfg["max_sequence_length"], "overlength")
            examples.append(sample)
        check(bool(examples), f"Accepted {split} split is empty")
        sets[split] = Dataset.from_list(examples)
    args = TrainingArguments(output_dir=str(output_dir),seed=cfg["seed"],data_seed=cfg["seed"],
        num_train_epochs=cfg["epochs"],learning_rate=cfg["learning_rate"],lr_scheduler_type=cfg["scheduler"],
        warmup_ratio=cfg["warmup_ratio"],per_device_train_batch_size=cfg["per_device_train_batch_size"],
        per_device_eval_batch_size=cfg["per_device_eval_batch_size"],gradient_accumulation_steps=cfg["gradient_accumulation_steps"],
        eval_strategy="steps",eval_steps=cfg["eval_steps"],save_strategy="steps",save_steps=cfg["save_steps"],
        logging_steps=cfg["logging_steps"],optim="adamw_torch",fp16=cfg["precision"]=="fp16",
        bf16=cfg["precision"]=="bf16",report_to=[],save_total_limit=2,gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant":False})
    return Trainer(model=model,args=args,train_dataset=sets["train"],eval_dataset=sets["validation"],
        processing_class=tokenizer,data_collator=DataCollatorForSeq2Seq(tokenizer,label_pad_token_id=-100))
