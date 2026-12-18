# Kaggle compatibility

**Dependency resolution succeeded for the successor stack. Hardware compatibility remains unmeasured.** PyPI metadata shows two independent conflicts in the historical notebook pins. TRL 1.20.0 requires datasets >=4.7.0, while the notebooks pin 4.4.1. Unsloth 2026.12.7 excludes datasets 4.4.* and caps TRL at 1.19.0. [TRL metadata](https://pypi.org/pypi/trl/1.20.0/json) · [Unsloth metadata](https://pypi.org/pypi/unsloth/2026.12.7/json)

The successor uses Transformers Trainer and PEFT with explicitly prepared labels. TRL and Unsloth are unused. The candidate is Linux x86-64, Python 3.11, torch 2.8.0/CUDA 12.8, Transformers 4.57.3, datasets 4.4.1, PEFT 0.18.0, Accelerate 1.12.0, bitsandbytes 0.49.2 and tokenizers 0.22.2. This command resolved 64 distributions:

```text
uv pip compile consolidation/phase_3_training/requirements-kaggle.txt --python-version 3.11 --python-platform x86_64-manylinux_2_28 --output-file consolidation/phase_3_training/requirements-linux-py311.lock
```

In an isolated Linux environment install the resolved lock and attach this phase directory to each preparation notebook. Each notebook checks the installed versions, CUDA build, device, available bytes, BF16 when required, manifest, tokenizer and masking. Local torch reported 2.14.0+cpu and CUDA unavailable. The optional notebook memory probe performs a full-context forward and backward pass on synthetic token IDs without an optimizer step. Peak allocation, reserved bytes, optimizer state, checkpoint disk space and throughput must be recorded on the actual device. No Kaggle session was used.

| Role | Candidate adapter | Context | Batch × accumulation | Learning rate | Approximate base-weight storage floor |
|---|---|---:|---|---:|---:|
| 8B | NF4 double-quantized QLoRA, FP16, r16/alpha32 | 4096 | 1 × 8 | 2e-5 | 4 GB |
| 4B | NF4 double-quantized QLoRA, FP16, r24/alpha48 | 3072 | 1 × 8 | 4e-5 | 2 GB |
| 0.6B | BF16 LoRA, r32/alpha64 | 2048 | 1 × 4 | 5e-5 | about 1.5 GB from the archived base file |

The floors omit unquantized embeddings, activations, quantization metadata, CUDA workspace, adapter gradients and optimizer states. A GPU with only the floor available is insufficient. Suitability of T4, P100 or another assigned accelerator must be decided from the measured configuration. All three candidates use attention projections q/k/v/o and MLP gate/up/down, zero adapter dropout, AdamW, cosine scheduling, 3% warmup, one epoch and seed 20261212. Candidate evaluation and checkpoint intervals are 100 optimizer steps. Revisit intervals once the training set has enough batches. Current package sizes cannot yield meaningful validation curves. [bitsandbytes hardware and quantization guidance](https://huggingface.co/docs/transformers/quantization/bitsandbytes)
