# Stage 2.1 Model Artifact Verification

## Scope and status

Read-only verification was performed on the Qwen3 0.6B primary weight and adapter weight at the primary original and both primary preservation snapshots. No model file was loaded, modified, converted, merged, retrained, or quantized.

## Qwen3 0.6B base weight

Expected SHA-256: `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b`

| Location | Size bytes | SHA-256 | Result |
|---|---:|---|---|
| `C:\Users\NITHIN\Desktop\InsightOs\backend\artifacts\qwen3-0.6b-hf-c1899de\model.safetensors` | 1503300328 | `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` | VERIFIED |
| `C:\Users\NITHIN\Desktop\InsightOs2\_preservation\primary-20261208T173808Z\backend\artifacts\qwen3-0.6b-hf-c1899de\model.safetensors` | 1503300328 | `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` | VERIFIED |
| `C:\Users\NITHIN\Desktop\InsightOs2\_preservation\primary-20261208T174303Z\backend\artifacts\qwen3-0.6b-hf-c1899de\model.safetensors` | 1503300328 | `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` | VERIFIED |

## Adapter weight

Expected SHA-256: `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab`

| Location | Size bytes | SHA-256 | Result |
|---|---:|---|---|
| `C:\Users\NITHIN\Desktop\InsightOs\temp-06b-audit\adapter\adapter_model.safetensors` | 20236472 | `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab` | VERIFIED |
| `C:\Users\NITHIN\Desktop\InsightOs2\_preservation\primary-20261208T173808Z\temp-06b-audit\adapter\adapter_model.safetensors` | 20236472 | `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab` | VERIFIED |
| `C:\Users\NITHIN\Desktop\InsightOs2\_preservation\primary-20261208T174303Z\temp-06b-audit\adapter\adapter_model.safetensors` | 20236472 | `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab` | VERIFIED |

## Associated model package

### Base model directory

| File | Primary | Snapshot 173808Z | Snapshot 174303Z | Classification |
|---|---|---|---|---|
| `config.json` | 726 bytes / `660db3b73d788119c04535e48cf9be5f55bc3100841a718637ae695b442f27dd` | 726 bytes / `660db3b73d788119c04535e48cf9be5f55bc3100841a718637ae695b442f27dd` | 726 bytes / `660db3b73d788119c04535e48cf9be5f55bc3100841a718637ae695b442f27dd` | Verified metadata |
| `tokenizer.json` | 11422654 bytes / `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` | 11422654 bytes / `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` | 11422654 bytes / `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` | Verified metadata |
| `tokenizer_config.json` | 9732 bytes / `d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101` | 9732 bytes / `d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101` | 9732 bytes / `d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101` | Verified metadata |
| `generation_config.json` | 239 bytes / `2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2` | 239 bytes / `2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2` | 239 bytes / `2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2` | Verified metadata |
| `special_tokens_map.json` | MISSING | MISSING | MISSING | Missing metadata |

Additional verified base-model files present in all three locations:

| File | Size | SHA-256 |
|---|---:|---|
| `LICENSE` | 11343 | `832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e` |
| `merges.txt` | 1671853 | `8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5` |
| `vocab.json` | 2776833 | `ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910` |
| `README.md` | 13965 | `1ab64a26fcb3b461423b89a433a8c858f1bf8d4086f979cbb3ff878d47cf20e9` |
| `.gitattributes` | 1570 | `34448b82c17d60fec9b65b1f093c115ddbaadc04beb1b0140b6bfed2e012a930` |

### Adapter directory

| File | Primary | Snapshot 173808Z | Snapshot 174303Z | Classification |
|---|---|---|---|---|
| `adapter_config.json` | 1324 bytes / `ba3b267378ebb36c5467e9a69ba3d5dcebf9530001e2643c6a9ebe189cce0aea` | 1324 bytes / `ba3b267378ebb36c5467e9a69ba3d5dcebf9530001e2643c6a9ebe189cce0aea` | 1324 bytes / `ba3b267378ebb36c5467e9a69ba3d5dcebf9530001e2643c6a9ebe189cce0aea` | Verified metadata |
| `README.md` | 5246 bytes / `8b5ad534b9cebde4d5c0974459448399ee00593bbd8490811ece9cedde679c16` | 5246 bytes / `8b5ad534b9cebde4d5c0974459448399ee00593bbd8490811ece9cedde679c16` | 5246 bytes / `8b5ad534b9cebde4d5c0974459448399ee00593bbd8490811ece9cedde679c16` | Verified metadata |
| `chat_template.jinja` | 4905 bytes / `5da44855ab7e0641774d5ed0ff0b4f89671d01df7d316e54d06557a962211cb4` | 4905 bytes / `5da44855ab7e0641774d5ed0ff0b4f89671d01df7d316e54d06557a962211cb4` | 4905 bytes / `5da44855ab7e0641774d5ed0ff0b4f89671d01df7d316e54d06557a962211cb4` | Verified metadata |

- `chat_template.jinja`: 4905 bytes, SHA-256 `5da44855ab7e0641774d5ed0ff0b4f89671d01df7d316e54d06557a962211cb4` in all three locations.

`temp-06b-audit/experiment_manifest.json` is present and identical in all three locations. Its primary size is 1689 bytes and SHA-256 is `a40e8beee091778c01b4ba0f708c925224345f89c1e69c3490ac7ffb2b03d73a`. It identifies the run as `synthetic_qlora_smoke_test`, three steps, four synthetic examples, no approved InsightOS data, no production training, and `production_ready: false`.

## Coherence and provenance assessment

- **Verified weights:** the 1,503,300,328-byte base weight and 20,236,472-byte adapter weight match their expected hashes in the primary and both primary snapshots.
- **Verified metadata:** the base model directory has `config.json`, tokenizer files, generation configuration, README, license and vocabulary/merge files. The adapter directory has `adapter_config.json`, tokenizer files, chat template and README.
- **Missing metadata:** `special_tokens_map.json` is absent from the inspected base directory. No adapter-side `special_tokens_map.json` or adapter `generation_config.json` was found.
- **Historical training artifacts:** the synthetic smoke manifest and incomplete template model card describe a synthetic adapter experiment, not a production fine-tune.
- **Evaluation-only artifacts:** the adapter README contains placeholder model-card fields and no training/evaluation results. The manifest explicitly marks the experiment non-production.
- **Unverified provenance:** the base README identifies `Qwen/Qwen3-0.6B-Base`; the adapter configuration names `unsloth/Qwen3-0.6B-unsloth-bnb-4bit`. The exact relationship between that 4-bit Unsloth base and the preserved full Hugging Face weight is not established. The immutable model revision for the adapter is not recorded.

**Package interpretation:** the files form a potentially coherent local base-and-adapter artifact set, but they do not establish a reproducible or deployable trained InsightOS checkpoint. Deployment status is UNVERIFIED, and Ollama tags are not used to infer a Hugging Face checkpoint identity.

## Verification result

**VERIFIED WITH LIMITATIONS**
