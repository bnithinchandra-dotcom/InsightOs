"""Measure complete historical candidate conversations without truncation."""
import json
import statistics
from pathlib import Path

from jinja2 import Environment
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent


def measure(path, template, tokenizer, limit):
    samples = []
    lengths = []
    with path.open(encoding="utf8") as source:
        for line in source:
            samples.append(template.render(messages=json.loads(line)["messages"],
                                           enable_thinking=False, add_generation_prompt=False))
            if len(samples) == 32:
                lengths.extend(len(e.ids) for e in tokenizer.encode_batch(samples, add_special_tokens=False))
                samples.clear()
    if samples:
        lengths.extend(len(e.ids) for e in tokenizer.encode_batch(samples, add_special_tokens=False))
    lengths.sort()
    return dict(n=len(lengths), min=lengths[0], median=statistics.median(lengths),
                p95=lengths[(95*len(lengths)+99)//100-1], max=lengths[-1],
                over_limit=sum(n>limit for n in lengths))


if __name__ == "__main__":
    stats = {}
    for folder in sorted((ROOT/"packages").iterdir()):
        cfg = json.loads((folder/"training_config.json").read_bytes())
        snap = Path.home()/".cache/huggingface/hub"/("models--"+cfg["tokenizer_id"].replace("/","--"))/"snapshots"/cfg["tokenizer_revision"]
        template = Environment(trim_blocks=True,lstrip_blocks=True).from_string(
            json.loads((snap/"tokenizer_config.json").read_bytes())["chat_template"])
        tokenizer = Tokenizer.from_file(str(snap/"tokenizer.json"))
        old = ROOT.parent/"phase_2_3/closure/packages"/folder.name.replace(".","_")/"phase2_dataset"
        stats[folder.name] = {split:measure(old/(split+".jsonl"),template,tokenizer,cfg["max_sequence_length"])
                              for split in ("train","validation","held_out")}
    (ROOT/"historical_lengths.json").write_text(json.dumps(stats,indent=2)+"\n",encoding="utf8")
