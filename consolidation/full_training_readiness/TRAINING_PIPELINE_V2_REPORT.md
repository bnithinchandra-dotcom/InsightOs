# Training framework v2: acceptance status

The v2 experiment cards use the pinned official Qwen3 8B, 4B, and 0.6B base revisions. The 8B plan is Unsloth 4-bit QLoRA with TRL `SFTTrainer`; the 4B plan compares QLoRA with BF16 LoRA; the 0.6B plan compares BF16 LoRA with BF16 full fine-tuning. All hyperparameters are **provisional experiment settings**, not selected values. The former v1 configurations and pipeline remain as historical artifacts.

## Acceptance result

**Training is blocked.** The candidate record manifests still have `training_eligible=false`; in particular the 8B records do not yet provide verified tool-call argument targets, 4B fixtures are incomplete, and 0.6B runtime provenance remains invalid. The v2 preflight also cannot verify CUDA, dependencies, Qwen3 tokenizer masking, or peak memory on this local CPU environment. `TRAINING_PIPELINE/v2_local_preflight.json` records the read-only probe. No model weights were loaded and no forward, backward, or optimizer step was run.

The runner requires explicit authorization for a smoke step or full training and also requires a training-enabled, accepted config. Every current config has `training_authorized=false`. The held-out split is listed for provenance checks and is never passed to `SFTTrainer`.

## Required Kaggle checks

1. Identify the actual Kaggle GPU, compute capability, free VRAM, CUDA driver/runtime, and installed PyTorch wheel. A T4 supports FP16, while BF16 experiments require a suitable Ampere or newer GPU. Dual T4 memory is not one combined device budget.
2. Install and resolve the candidate pinned stack in `TRAINING_PIPELINE/requirements-kaggle-v2.txt`, then rerun `preflight_v2.py` and `pip check`. The pinned list is a candidate lock, not a compatibility certification for an unobserved Kaggle image.
3. Use `mask_probe_v2.py` with the pinned tokenizer revision. Verify Qwen3 `<|im_start|>`, `<|im_end|>`, and `<|endoftext|>` IDs, generation markers, assistant mask coverage, and full token lengths. Check the actual TRL trainer labels before any authorized optimizer step; the tokenizer mask alone cannot prove trainer label masking.
4. Resolve record-level acceptance and 8B tool-call targets. Preserve structured JSON assistant outputs, tool calls, and handoff fields in the conversational targets. Recheck split hashes, semantic validity, and train/validation/held-out separation.
5. Benchmark loaded-model peak memory and permitted context, batch, rank, modules, and learning rate per exact model. No memory measurement or optimizer smoke step has been authorized yet.

## Sources

- Base revisions: https://huggingface.co/Qwen/Qwen3-8B/tree/b968826d9c46dd6066d109eabc6255188de91218 ; https://huggingface.co/Qwen/Qwen3-4B/tree/1cfa9a7208912126459214e8b04321603b3df60c ; https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca
- TRL SFT assistant-only masking and Qwen3 template requirements: https://huggingface.co/docs/trl/sft_trainer
- Qwen3 tokenizer special tokens: https://huggingface.co/Qwen/Qwen3-8B/blob/main/tokenizer_config.json
- Qwen3 Unsloth guidance: https://github.com/QwenLM/Qwen3/blob/main/docs/source/training/unsloth.md
- Kaggle GPU selection: https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md
