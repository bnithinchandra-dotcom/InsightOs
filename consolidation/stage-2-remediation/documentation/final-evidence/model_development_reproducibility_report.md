# Model-Development Reproducibility Assessment

## Conclusion

**The inspected WSL model setup is not presently reproducible.** The checkout
contains training/evaluation source and several candidate configurations, and a
synthetic smoke adapter is preserved. However, the production/final-training
manifests explicitly block training; approved train/evaluation examples are
absent; one base-model revision is unresolved; model libraries and pip are
absent from every checked WSL Python environment; GPU/CUDA capability is
unverified; and no final model checkpoint or run/evaluation logs were found.

The smoke adapter is not evidence of a reproducible or production-quality
InsightOS model. Its archive describes a short synthetic QLoRA smoke test,
reports a Tesla T4, and explicitly says `production_training=false`,
`approved_insightos_data_used=false`, and `production_ready=false`.

## Separately identified training tracks

### Reference EDA Qwen3-0.6B

`backend/training/reference_eda/train_lora.py` and
`evaluate_adapter.py` are present. The config
`backend/training/reference_eda/configs/qwen3-0.6b.json` pins
`Qwen/Qwen3-0.6B` revision `c1899de289a04d12100db370d81485cdf75e47ca`,
but its `dataset_v3` has 250 draft examples and zero human-approved examples.
The dataset/review manifests state `training_ready=false` and
`fine_tuning_run_authorized=false`. No corresponding adapter/checkpoint,
`run_manifest.json`, or metrics file was found in the configured WSL output
directory.

The config describes Linux CUDA QLoRA NF4 with double quantization, automatic
compute dtype, LoRA rank 8/alpha 16/dropout 0.05, sequence length 2048, batch 1,
gradient accumulation 8, learning rate `2e-5`, one epoch, gradient
checkpointing and seed 20260616. These are configuration values, not verified
run parameters.

### Proposed Qwen3-8B QLoRA v1

`backend/training/milestone5/qlora_v1/qlora_config.yaml` pins Qwen3-8B and a
tokenizer revision, with NF4/double quantization, FP16, rank 8/alpha 16,
dropout 0.05, sequence length 2048, batch 1, gradient accumulation 8,
learning rate `2e-5`, one epoch and seed 20261108. It is explicitly
`proposed_unverified` and `training_authorized: false`. The config says it was
not GPU-tested, no QLoRA run was performed, no model weights were downloaded,
and package compatibility is unverified. It estimates 32 GiB minimum / 40 GiB
recommended VRAM, which cannot be checked against the observed WSL hardware.

### Qwen3-0.6B final-training notebook

The source notebook
`backend/training/finetuning/notebooks/qwen3_0_6b_final_training.ipynb`
contains a model/data approval gate, a package-install cell, a training cell
and evaluation code. All 10 code cells have null execution counts and no saved
outputs. The notebook targets a Kaggle input mount and `/kaggle/working`; it
does not document a completed WSL run.

Its unexecuted training cell uses
`unsloth/Qwen3-0.6B-unsloth-bnb-4bit`, 4-bit FP16, sequence length 2048, rank
16/alpha 32/dropout 0.05, batch 2, gradient accumulation 8, learning rate
`2e-4`, warmup 0.03, three epochs and seed 3407. The accompanying reference
YAML sets `execute_training: false`, `execution_status: blocked`, and requires
human approval; the base-model revision is to be recorded before training.
The notebook itself checks that the bundle is approved and the splits are
non-empty before proceeding. The direct final-training manifest reports zero
approved train/evaluation examples and training not started.

The WSL and Windows `training_ready_bundle.zip` archives have the same 43
member names but different SHA-256 values and four differing member contents.
Both archive manifests still say human approval is false, training was not
executed, and readiness is blocked. The direct WSL final-training directory's
complete-target count also disagrees with the archived bundle's count. Until
these snapshots are reconciled, neither should be treated as an authoritative
reproducibility input.

## Minimum requirements before a reproducible run could be claimed

1. Select one experiment/configuration and record an immutable base-model and
   tokenizer revision. The final Unsloth manifest currently leaves that
   revision unresolved; the separate reference-EDA and 8B tracks name
   different models/configurations.
2. Produce a versioned, checksum-verified dataset with explicit human-approved
   training and independent evaluation splits. The inspected final package,
   reference-EDA dataset and QLoRA v2 manifests all report no approved training
   records; the final package also has no approved evaluation split.
3. Reconcile the direct WSL and Windows bundle variants and record the exact
   authoritative archive/member hashes.
4. Provision a supported Python environment with exact compatible versions
   of PyTorch, Transformers, PEFT, bitsandbytes, Accelerate, TRL, Datasets and
   Unsloth. The current checked WSL interpreters have none of these packages,
   and pip is absent.
5. Verify an NVIDIA driver, CUDA toolkit/runtime, GPU model and available VRAM
   against the selected configuration. Only `/dev/dxg` was observed; neither
   `nvidia-smi` nor `nvcc` was available, so GPU/CUDA readiness is unknown.
6. Make the exact base model/tokenizer artifacts available and capture a run
   manifest with source revision, environment/package versions, dataset hashes,
   arguments, output paths, training/evaluation logs and final artifact hashes.
   No full base model or final trained checkpoint was found in WSL.
7. Run the independent evaluation protocol on a non-empty held-out split and
   retain its raw metrics and comparison evidence. No final-model evaluation
   result is available.

No installation, training, inference, notebook execution, archive extraction,
or environment modification was performed as part of this assessment.
