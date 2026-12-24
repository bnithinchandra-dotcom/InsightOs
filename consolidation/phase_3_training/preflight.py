"""Offline acceptance, integrity and causal-LM label checks. No weight loading."""
import hashlib
import json
from pathlib import Path

from jinja2 import Environment
from tokenizers import Tokenizer


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def encode(messages, template, tokenizer):
    # The production roles use JSON content for proposals, never native Qwen tool messages.
    check(all(m["role"] in {"system", "user", "assistant"} for m in messages), "unsupported role")
    check(all(not any(s in m["content"] for s in ("<|im_start|>", "<|im_end|>", "<|endoftext|>")) for m in messages),
          "embedded boundary token")
    rendered = template.render(messages=messages, add_generation_prompt=False, enable_thinking=False)
    encoded = tokenizer.encode(rendered, add_special_tokens=False)
    labels = [-100] * len(encoded.ids)
    cursor = 0
    for message in messages:
        header = "<|im_start|>" + message["role"] + "\n"
        check(rendered.startswith(header, cursor), "unexpected role boundary")
        start = cursor + len(header)
        if message["role"] == "assistant" and rendered.startswith("<think>\n\n</think>\n\n", start):
            start += len("<think>\n\n</think>\n\n")
        stop = rendered.index("<|im_end|>", start)
        check(rendered[start:stop] == message["content"], "template changed message")
        end = stop + len("<|im_end|>")
        if message["role"] == "assistant":
            target = [i for i, (a,b) in enumerate(encoded.offsets) if start <= a < b <= end]
            ids = [encoded.ids[i] for i in target]
            check(ids[-1] == tokenizer.token_to_id("<|im_end|>"), "missing EOS")
            check(tokenizer.decode(ids, skip_special_tokens=False) == rendered[start:end], "target lost bytes")
            for i in target:
                labels[i] = encoded.ids[i]
        cursor = end + 1
    check(cursor == len(rendered), "trailing content")
    return {"input_ids": encoded.ids, "labels": labels, "attention_mask": [1]*len(labels)}


def verify(folder, snapshot, expected_manifest):
    manifest_file = folder / "manifest.json"
    check(sha(manifest_file) == expected_manifest, "manifest digest")
    manifest = json.loads(manifest_file.read_bytes())
    for name, expected in manifest["files"].items():
        check(sha(folder/name) == expected, name)
    cfg = json.loads((folder/"training_config.json").read_bytes())
    check(cfg["training_authorized"] is False, "stage 1 authorization boundary")
    tokenizer = Tokenizer.from_file(str(snapshot/"tokenizer.json"))
    for name, token_id in cfg["special_token_ids"].items():
        check(tokenizer.token_to_id("<|"+name+"|>") == token_id, "special token ID "+name)
    raw_template = json.loads((snapshot/"tokenizer_config.json").read_bytes())["chat_template"]
    template = Environment(trim_blocks=True, lstrip_blocks=True).from_string(raw_template)
    ledger = [json.loads(l) for l in (folder/"dispositions.jsonl").read_bytes().splitlines()]
    accepted = {(r["split"],r["id"]):r for r in ledger if r["disposition"] in {"ACCEPTED","CORRECTED_AND_ACCEPTED"}}
    seen, groups, contents, metrics = set(), {}, set(), {}
    for split, entry in manifest["splits"].items():
        file = folder / entry["file"]
        check(sha(file) == entry["sha256"], file.name)
        data = [json.loads(line) for line in file.read_bytes().splitlines()]
        check(len(data) == entry["records"], "split count")
        lengths, supervised = [], []
        for row in data:
            key = (split, row["id"])
            check(key in accepted and row["id"] not in seen, "identity")
            digest = hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            check(digest == accepted[key]["accepted_sha256"], "accepted payload")
            seen.add(row["id"])
            check(groups.setdefault(row["source_group"],split) == split, "source leakage")
            content = json.dumps(row["messages"], sort_keys=True)
            check(content not in contents, "duplicate messages")
            contents.add(content)
            encoded = encode(row["messages"], template, tokenizer)
            lengths.append(len(encoded["labels"]))
            supervised.append(sum(i != -100 for i in encoded["labels"]))
            check(lengths[-1] <= cfg["max_sequence_length"] and supervised[-1] > 0, "length")
        metrics[split] = dict(lengths=lengths, target_tokens=supervised)
    check(len(seen) == len(accepted), "missing accepted record")
    return dict(metrics=metrics, tokenizer_sha256=sha(snapshot/"tokenizer.json"),
                tokenizer_config_sha256=sha(snapshot/"tokenizer_config.json"),
                template_sha256=hashlib.sha256(raw_template.encode()).hexdigest())


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    links = [json.loads(l) for l in (root/"split_register.jsonl").read_bytes().splitlines()]
    results = {}
    for folder in sorted((root/"packages").iterdir()):
        cfg = json.loads((folder/"training_config.json").read_bytes())
        snap = Path.home()/".cache/huggingface/hub"/("models--"+cfg["tokenizer_id"].replace("/","--"))/"snapshots"/cfg["tokenizer_revision"]
        entries = [r for r in links if r["model"] == folder.name]
        manifest = json.loads((folder/"manifest.json").read_bytes())
        check(sorted(r["split"] for r in entries) == ["held_out","train","validation"], "register membership")
        for r in entries:
            check(all(r[k] == v for k,v in manifest["splits"][r["split"]].items()), "register split mismatch")
            check(r["manifest_sha256"] == sha(folder/"manifest.json"), "register manifest mismatch")
        results[folder.name] = verify(folder,snap,entries[0]["manifest_sha256"])
    (root/"tokenizer_results.json").write_text(json.dumps(results, indent=2)+"\n", encoding="utf8")
    print(json.dumps(results))
