# InsightOS 2 Model Preflight Checklist

**Date checked:** 2026-12-11  
**Weight policy:** No model weight files were downloaded. Model revisions and weight SHA-256 values below are from Hugging Face model metadata/LFS records. Tokenizer files only were fetched for length measurements.

## Common preflight results

- [x] Query model repository/revision metadata and tokenizer metadata.
- [x] Pin immutable commit revisions for verified repositories.
- [x] Record remote weight-file SHA-256 values where the exact repository is verified.
- [x] Fetch tokenizer-only assets and record the `tokenizer.json` SHA-256: `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` (11,422,654 bytes).
- [x] Tokenize every delivered split without truncation using Transformers 4.51.3 and each tokenizer's chat template (`add_generation_prompt=False`, `enable_thinking=False`).
- [ ] Confirm the 4B dataset's exact intended model repository.
- [ ] Run a Kaggle GPU/CUDA memory and OOM smoke test for the final model, sequence length, and training settings.
- [ ] Confirm an explicit truncation/packing policy in the final data collator; do not silently truncate JSON targets.
- [ ] Obtain training authorization. Nothing here authorizes training.

## 8B Orchestrator

**Manifest model:** `Qwen/Qwen3-8B`  
**Verified immutable revision:** `b968826d9c46dd6066d109eabc6255188de91218`  
**Tokenizer revision:** same commit  
**Tokenizer SHA-256:** `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4`  
**Model metadata:** public repository; Apache-2.0; BF16 checkpoint totaling 8,190,735,360 parameters.  
**Model config context limit:** `max_position_embeddings=40,960` (pinned `config.json`).  
**Repository reference:** [Qwen/Qwen3-8B pinned revision](https://huggingface.co/Qwen/Qwen3-8B/commit/b968826d9c46dd6066d109eabc6255188de91218)

Remote checkpoint shard digests:

| File | Size (bytes) | Remote LFS SHA-256 |
|---|---:|---|
| `model-00001-of-00005.safetensors` | 3,996,250,744 | `31d6a825ae35f11fb85b195b4c42c146c051e446433125a215336abdf95cbf5f` |
| `model-00002-of-00005.safetensors` | 3,993,160,032 | `5991236cea6fe21f3d43cab0f0e84448734fbbe0789816202989f2ddc9d18282` |
| `model-00003-of-00005.safetensors` | 3,959,604,768 | `c5185c4794be2d8a9784d5753c9922db38df478ce11f9ed0b415b7304d896836` |
| `model-00004-of-00005.safetensors` | 3,187,841,392 | `b5ee7de71fbf17db3d5704e0c8f2bc7d005ca9e1d7ca2aeb19827b0cfcaa917a` |
| `model-00005-of-00005.safetensors` | 1,244,659,840 | `20c2d6366ab85c90786ccdd829cd2b9e7d30ef3b2ebbb998280e7e4014b542ff` |

Tokenizer lengths, full chat template, no truncation:

| Split | n | Min | Mean | p50 | p90 | p95 | p99 | Max | Over 512 | Over 1,024 | Over 1,536 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Train | 1,440 | 335 | 553.21 | 491 | 811 | 1,028 | 1,258 | 1,288 | 596 | 73 | 0 |
| Validation | 180 | 373 | 565.16 | 488 | 767 | 1,354 | 1,394 | 1,409 | 58 | 15 | 0 |
| Held-out | 180 | 384 | 553.54 | 495 | 677 | 1,268 | 1,284 | 1,287 | 84 | 15 | 0 |

The repository's existing `backend/training/qwen3-8b/training-config.json` uses 512 tokens and `load_in_4bit: false`, but points to a different dataset. A separate existing Kaggle config uses 1,024 tokens and QLoRA. Neither config was verified for this external V2 candidate. At 512, 738/1,800 full conversations exceed the limit; at 1,024, 103/1,800 exceed it. **Measured-fit minimum: 1,409; use at least 1,536 (or 2,048 with extra headroom) and reject/avoid silent truncation.**

## 4B Analytics Specialist

**Manifest model:** `Qwen/Qwen3-4B-Instruct`  
**Exact declared repository:** not verified. The Hugging Face API returned HTTP 401 for this identifier; public search surfaced `Qwen/Qwen3-4B` and `Qwen/Qwen3-4B-Instruct-2507`, which are distinct choices. Do not silently substitute one for the other.

Two public candidates and their immutable revisions:

1. **Base model:** `Qwen/Qwen3-4B`, revision `1cfa9a7208912126459214e8b04321603b3df60c`, Apache-2.0. [Pinned base-model revision](https://huggingface.co/Qwen/Qwen3-4B/commit/1cfa9a7208912126459214e8b04321603b3df60c)
2. **Instruct model:** `Qwen/Qwen3-4B-Instruct-2507`, revision `cdbee75f17c01a7cc42f958dc650907174af0554`, Apache-2.0. [Pinned Instruct-2507 revision](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/commit/cdbee75f17c01a7cc42f958dc650907174af0554)

Remote weight digests for the **base model** candidate:

| File | Size (bytes) | Remote LFS SHA-256 |
|---|---:|---|
| `model-00001-of-00003.safetensors` | 3,957,900,840 | `328a91d3122359d5547f9d79521205bc0a46e1f79a792dfe650e99fc2d651223` |
| `model-00002-of-00003.safetensors` | 3,987,450,520 | `6cd087b316306a68c562436b5492edbcf6e16c6dba3a1308279caa5a58e21ca5` |
| `model-00003-of-00003.safetensors` | 99,630,640 | `e4bf436957184f4eeb86a80e9db394503f1f56446b2e6b7edeac5b81470f4ca1` |

Remote weight digests for the **Instruct-2507** candidate:

| File | Size (bytes) | Remote LFS SHA-256 |
|---|---:|---|
| `model-00001-of-00003.safetensors` | 3,957,900,840 | `75311d91bb08cf0b882913da464a1e722a31fb44db35208663487efb7a3d8ed6` |
| `model-00002-of-00003.safetensors` | 3,987,450,520 | `0b48adbb1f60e901153d91907ba11ce63bd4b8b584482e730f48808d055dfba1` |
| `model-00003-of-00003.safetensors` | 99,630,640 | `7dd39ccca5e4de123c74c14af44c9bf2eb75df33b4614382af0134528e060d5d` |

**Tokenizer statistics below are provisional for `Qwen/Qwen3-4B-Instruct-2507` at `cdbee75f17c01a7cc42f958dc650907174af0554`, not certified for the unresolved declared identifier.** The Qwen3 tokenizer JSON digest is byte-identical across the checked public model candidates, but their chat templates differ.
The provisional Instruct-2507 model config advertises `max_position_embeddings=262,144`; this is not a resolved limit for the dataset's undeclared exact target.

| Split | n | Min | Mean | p50 | p90 | p95 | p99 | Max | Over 512 | Over 2,048 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Train | 720 | 292 | 327.60 | 309 | 415 | 421 | 431 | 434 | 0 | 0 |
| Validation | 90 | 295 | 328.37 | 310 | 415 | 421 | 432 | 434 | 0 | 0 |
| Held-out | 90 | 295 | 328.83 | 311 | 419 | 421 | 425 | 427 | 0 | 0 |

The repository's matching QLoRA preparation config uses a 2,048 sequence length, batch size 1, gradient checkpointing, and NF4, but is preparation-only and has no Kaggle compatibility evidence. The measured candidate tokenizer maximum is 434 tokens; a 512-token cap covers the current records, conditional on model/tokenizer resolution and the final formatter.

## 0.6B Presentation Specialist

**Manifest model:** `unsloth/Qwen3-0.6B-unsloth-bnb-4bit`  
**Verified immutable revision:** `e86f5289a2ca40ab7114071959dc2079cf97cb3c`  
**Tokenizer revision:** same commit  
**Tokenizer SHA-256:** `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4`  
**Model config context limit:** `max_position_embeddings=40,960` (pinned `config.json`).  
**Repository reference:** [Unsloth Qwen3-0.6B pinned revision](https://huggingface.co/unsloth/Qwen3-0.6B-unsloth-bnb-4bit/commit/e86f5289a2ca40ab7114071959dc2079cf97cb3c)

| File | Size (bytes) | Remote LFS SHA-256 |
|---|---:|---|
| `model.safetensors` | 576,210,569 | `fe5874d661c52713581aa8d97e8c845f24f46e3699373abb3bb68a4d1b80edde` |

Tokenizer lengths, full chat template, no truncation:

| Split | n | Min | Mean | p50 | p90 | p95 | p99 | Max | Over 2,048 | Over 4,096 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Train | 1,440 | 2,481 | 2,901.04 | 2,845 | 3,143 | 3,235 | 3,357 | 3,420 | 1,440 | 0 |
| Validation | 180 | 2,535 | 2,927.03 | 2,865 | 3,156 | 3,182 | 3,386 | 3,389 | 180 | 0 |
| Held-out | 180 | 2,515 | 2,944.21 | 2,902 | 3,216 | 3,266 | 3,429 | 3,459 | 180 | 0 |

The prepared notebook sets `max_seq_length=2048`; every full record exceeds it, including every validation and held-out conversation. **Measured-fit minimum: 3,459; use at least 4,096** and test the final collator. If a 2,048-token truncation path is active, all 1,800 examples are affected and the assistant JSON can be cut. Held-out must remain evaluation-only.

## Kaggle GPU / memory assessment

No Kaggle hardware session was run; these are feasibility estimates, not certification:

- Qwen3-8B BF16 weights alone are approximately 16.4 GB, already beyond a single 16-GB Kaggle GPU before runtime/activations. Four-bit QLoRA has a raw parameter lower bound near 4.1 GB, but quantization metadata, activations, optimizer state, and sequence length add memory. A 1,536–2,048 sequence length with batch 1 and gradient checkpointing is plausible on 16 GB but tight and requires an actual Kaggle run.
- Qwen3-4B BF16 weights are approximately 8.0 GB; 4-bit raw parameters are approximately 2.0 GB. QLoRA at 2,048 with batch 1 is plausible on 16 GB, subject to correct repository selection and Kaggle package/CUDA compatibility.
- The 0.6B quantized repository's safetensors file is approximately 0.58 GB. A 4,096-token sequence raises activation memory versus the existing 2,048 configuration, but should be materially more feasible than the 8B case on 16 GB. It still needs a Kaggle smoke test.

Kaggle GPU type/VRAM, installed versions, training OOM behavior, throughput, and compatibility remain unverified. These estimates do not authorize a run.

## Remaining model preflight blockers

1. Resolve the 4B identifier with the dataset owner; do not assume Base or Instruct-2507.
2. Bind the exact 4B tokenizer revision to the chosen repository and rerun its lengths.
3. Update the 0.6B training sequence limit to at least 4,096 and test the exact formatter/collator for no silent truncation.
4. Set the 8B dataset-specific sequence limit to at least 1,536 and use an explicit memory-compatible QLoRA configuration.
5. Run Kaggle hardware, CUDA, and memory smoke checks only after separate authorization.
6. Obtain explicit dataset approval/permission and user training authorization for every candidate.
