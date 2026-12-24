"""Bounded two-update disposable probe on Kaggle. Never export or register a model."""
import gc
import importlib.metadata as md
import json
import math
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))


def main():
    import torch
    from huggingface_hub import snapshot_download
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig, TrainerCallback, set_seed
    from trainer_setup import build_trainer
    from preflight import sha, verify, check

    check(Path("/kaggle/working").is_dir() and torch.cuda.is_available(),"Kaggle GPU required")
    check(sys.version_info[:2]==(3,11) and torch.version.cuda=="12.8","Python/CUDA mismatch")
    for line in (ROOT.parent/"requirements-linux-py311.lock").read_text().splitlines():
        if line.strip() and not line.strip().startswith("#"):
            name,version=line.strip().split("==")
            check(md.version(name).split("+")[0]==version,name+" version mismatch")
    cfg=json.loads((ROOT/"training_config.json").read_bytes())
    expected=json.loads((ROOT/"tokenizer_verification.json").read_bytes())
    snap=Path(snapshot_download(cfg["model_id"],revision=cfg["revision"]))
    check(verify(ROOT,snap,expected["manifest_sha256"])==expected["result"],"tokenizer or corpus mismatch")
    output=Path(tempfile.mkdtemp(prefix="8b-probe-",dir="/kaggle/working"))
    metrics={"device":torch.cuda.get_device_name(),"manifest":sha(ROOT/"manifest.json"),"steps":[]}

    def trainer():
        set_seed(cfg["seed"])
        base=AutoModelForCausalLM.from_pretrained(snap,device_map={"":0},torch_dtype=torch.float16,
            quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.float16))
        base.config.use_cache=False
        base=prepare_model_for_kbit_training(base,gradient_checkpointing_kwargs={"use_reentrant":False})
        adapter=cfg["lora"]
        model=get_peft_model(base,LoraConfig(task_type="CAUSAL_LM",r=adapter["rank"],lora_alpha=adapter["alpha"],
            target_modules=adapter["target_modules"],lora_dropout=adapter["dropout"]))
        t=build_trainer(model,ROOT,snap,output)
        # Both invocations share the same two-step scheduler. The first stops after one.
        t.args.max_steps=2
        t.args.save_steps=1
        t.args.logging_steps=1
        t.data_collator.padding="max_length"
        t.data_collator.max_length=cfg["max_sequence_length"]
        return t

    class Meter(TrainerCallback):
        def __init__(self,stop):
            self.stop=stop
        def on_train_begin(self,args,state,control,optimizer=None,**kwargs):
            if not self.stop:
                check(state.global_step==1 and bool(optimizer.state),"optimizer/checkpoint resume")
        def on_step_begin(self,args,state,control,**kwargs):
            torch.cuda.synchronize()
            self.start=time.perf_counter()
            torch.cuda.reset_peak_memory_stats()
        def on_step_end(self,args,state,control,optimizer=None,**kwargs):
            torch.cuda.synchronize()
            metrics["steps"].append(dict(step=state.global_step,seconds=time.perf_counter()-self.start,
                peak_allocated_bytes=torch.cuda.max_memory_allocated(),peak_reserved_bytes=torch.cuda.max_memory_reserved(),
                optimizer_state_bytes=sum(v.numel()*v.element_size() for x in optimizer.state.values()
                                          for v in x.values() if torch.is_tensor(v))))
            if self.stop:
                control.should_training_stop=True
                control.should_save=True
            return control

    try:
        t=trainer()
        metrics["loaded_bytes"]=torch.cuda.memory_allocated()
        batch=t.data_collator([t.train_dataset[0]])
        check(batch["labels"].shape[1]==4096 and (batch["labels"][batch["attention_mask"]==0]==-100).all(),"collator")
        metrics["batch_shape"]=list(batch["labels"].shape)
        t.add_callback(Meter(True))
        first=t.train()
        check(first.global_step==1 and math.isfinite(first.training_loss),"first loss")
        metrics["first_loss"]=first.training_loss
        checkpoint=output/"checkpoint-1"
        check(all((checkpoint/n).exists() for n in ("adapter_model.safetensors","optimizer.pt","scheduler.pt","trainer_state.json")), "checkpoint incomplete")
        del t,batch
        gc.collect()
        torch.cuda.empty_cache()
        t=trainer()
        t.add_callback(Meter(False))
        second=t.train(resume_from_checkpoint=str(checkpoint))
        check(second.global_step==2 and math.isfinite(second.training_loss),"recovered loss")
        metrics.update(recovered=True,recovered_loss=second.training_loss)
    finally:
        (output/"probe_results.json").write_text(json.dumps(metrics,indent=2)+"\n")


if __name__=="__main__":
    main()
