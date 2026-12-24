"""Tokenizer-only check of Qwen3 assistant spans; downloads tokenizer files if uncached."""
from __future__ import annotations

import json
import argparse
from pathlib import Path


def probe(config_path: Path, *, max_rows: int = 8) -> dict:
    from transformers import AutoTokenizer

    base = Path(__file__).resolve().parents[1]
    config = json.loads(config_path.read_text(encoding="utf-8"))
    tokenizer = AutoTokenizer.from_pretrained(config["model_id"], revision=config["revision"], trust_remote_code=False)
    errors = []
    for name, token_id in config["special_token_ids"].items():
        token = {"im_start": "<|im_start|>", "im_end": "<|im_end|>", "endoftext": "<|endoftext|>"}[name]
        if tokenizer.convert_tokens_to_ids(token) != token_id:
            errors.append(f"special_token_mismatch:{name}")
    if "{% generation %}" not in (tokenizer.chat_template or "") or "{% endgeneration %}" not in (tokenizer.chat_template or ""):
        errors.append("generation_markers_absent")
    path = base / config["dataset"]["train"]
    checked = 0
    for line in path.read_text(encoding="utf-8").splitlines()[:max_rows]:
        messages = json.loads(line)["messages"]
        encoded = tokenizer.apply_chat_template(messages, tokenize=True, return_dict=True, return_assistant_tokens_mask=True, add_generation_prompt=False)
        ids, mask = encoded["input_ids"], encoded.get("assistant_masks", [])
        if len(ids) != len(mask) or not any(mask) or all(mask):
            errors.append(f"mask_invalid:{checked}")
        if len(ids) > config["max_sequence_length"]:
            errors.append(f"overlength:{checked}:{len(ids)}")
        checked += 1
    return {"model_id": config["model_id"], "revision": config["revision"], "rows_checked": checked, "errors": errors, "mask_valid": not errors}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("--max-rows", type=int, default=8)
    args = parser.parse_args()
    result = probe(args.config, max_rows=args.max_rows)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["mask_valid"] else 2)
