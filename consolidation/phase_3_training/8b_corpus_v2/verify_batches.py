"""Independent label checks on all splits; pad only within individual splits."""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from preflight import encode, verify, sha, check
from jinja2 import Environment
from tokenizers import Tokenizer
from transformers import AutoTokenizer, DataCollatorForSeq2Seq


def main():
    cfg=json.loads((ROOT/"training_config.json").read_bytes())
    snap=Path.home()/".cache/huggingface/hub/models--Qwen--Qwen3-8B/snapshots"/cfg["revision"]
    digest=sha(ROOT/"manifest.json")
    verified=verify(ROOT,snap,digest)
    tok=AutoTokenizer.from_pretrained(str(snap),local_files_only=True,padding_side="right")
    raw=Tokenizer.from_file(str(snap/"tokenizer.json"))
    template=Environment(trim_blocks=True,lstrip_blocks=True).from_string(tok.chat_template)
    collate=DataCollatorForSeq2Seq(tok,label_pad_token_id=-100)
    metrics={}
    for split in ("train","validation","held_out"):
        samples=[]
        for line in (ROOT/(split+".jsonl")).read_bytes().splitlines():
            msg=json.loads(line)["messages"]
            sample=encode(msg,template,raw)
            check(sample["input_ids"]==tok.apply_chat_template(msg,tokenize=True,add_generation_prompt=False,enable_thinking=False),"Transformers template parity")
            samples.append(sample)
        batch=collate(samples)
        padding=0
        for i,sample in enumerate(samples):
            length=len(sample["input_ids"])
            check(batch["labels"][i,:length].tolist()==sample["labels"],"collator changed supervision")
            check(batch["input_ids"][i,:length].tolist()==sample["input_ids"],"collator changed tokens")
            check((batch["labels"][i,length:]==-100).all(),"supervised padding")
            check((batch["attention_mask"][i,length:]==0).all(),"padding attention")
            padding+=int(batch["labels"].shape[1])-length
        metrics[split]=dict(shape=list(batch["labels"].shape),masked_padding_tokens=padding)
    for name,result in (("tokenizer_verification",verified),("collator_verification",metrics)):
        (ROOT/(name+".json")).write_text(json.dumps(dict(manifest_sha256=digest,result=result),indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
