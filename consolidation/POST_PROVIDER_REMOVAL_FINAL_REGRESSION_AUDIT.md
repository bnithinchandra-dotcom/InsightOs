# InsightOS 2 - Post-Provider-Removal Final Regression Audit

**Date:** 2026-12-10
**Repository:** `C:\Users\NITHIN\Desktop\InsightOs2`
**Mode:** Read-only audit

## 1. Full backend regression

Documented full backend command:

```text
python -m pytest backend/tests -q
```

Executed command:

```text
python -m pytest backend/tests -q -p no:cacheprovider
```

The `-p no:cacheprovider` option disables pytest cache writes. It does not reduce test discovery or execution.

Result:

| Result | Count |
|---|---:|
| Passed | 1,255 |
| Failed | 0 |
| Skipped | 4 |
| Errors | 0 |
| Subtests passed | 749 |
| Warnings | 3,166 |
| Duration | 205.22 seconds |

No unrelated test was modified to obtain this pass.

## 2. Ollama integration verification

### Reachability

`GET http://127.0.0.1:11434/api/tags` succeeded.

### Model inventory

Ollama reports:

| Model | Parameter size | Quantization | Status |
|---|---|---|---|
| `insightos-qwen3-8b:latest` | 8.2B | Q4_K_M | Available |
| `qwen3:8b` | 8.2B | Q4_K_M | Available |
| `qwen3:4b-instruct` | 4.0B | Q4_K_M | Available |
| `qwen3:4b` | 4.0B | Q4_K_M | Available |
| `qwen3:0.6b` | 751.63M | Q4_K_M | Available |

The shell environment did not define `INSIGHTOS_LLM_PROVIDER` or `OLLAMA_MODEL`; these values remain environment/configuration inputs rather than a running process setting observed by this audit.

The repository `.env.example` selects provider `none` by default and documents `OLLAMA_MODEL=qwen3:8b`. No secret or API-key value was inspected or reported.

### Structured-output inference

A minimal read-only `POST /api/generate` request used:

- Model: `qwen3:8b`
- Stream: false
- Thinking: false
- JSON format: requested
- Maximum output: 16 tokens

Ollama returned HTTP 200 and:

```json
{"ok": true}
```

`done_reason` was `stop`. Load duration was 21,758,019,600 ns and total duration was 23,891,725,600 ns.

This verifies local Ollama structured JSON generation for the 8B model. It does not validate tool-calling quality or the 4B/0.6B fine-tuned model roles.

One initial PowerShell `curl.exe` JSON submission returned HTTP 400 because of a malformed command-payload encoding. The corrected Python HTTP submission succeeded and is the authoritative inference result.

## 3. Provider-removal integrity

### Active implementation search

The active application search found no implementation of `OpenAICompatibleProvider`.

No active source/configuration match remains for:

- `openai_compatible`
- `OPENAI_COMPATIBLE`
- `OpenAICompatibleProvider`

outside two intentional rejection tests:

- `backend/tests/test_agent_runtime.py`
- `backend/tests/test_slim_orchestrator.py`

The remaining matches are test environment values used to verify explicit `provider_configuration_invalid` behavior.

### Historical references

Preservation snapshots and earlier audit reports still contain historical OpenAI-compatible provider code/configuration. These are preserved evidence and are outside active application source.

### Configuration behavior

Verified through implementation and the passing full suite:

- `INSIGHTOS_LLM_PROVIDER=none` is accepted and produces no provider.
- `INSIGHTOS_LLM_PROVIDER=ollama` is accepted.
- `INSIGHTOS_LLM_PROVIDER=openai_compatible` is rejected with `provider_configuration_invalid`.
- Unknown provider values are rejected.
- Ollama settings require no API key.
- `create_provider(...)` has no OpenAI-compatible factory branch.

No remote inference fallback is present in the active provider factory.

## 4. Training infrastructure integrity

The provider-removal implementation did not change training code or data. Git diff scope for this removal contains only application/provider/docs/tests and explicitly excludes `backend/training`.

Verified present:

| Area | Evidence |
|---|---|
| LoRA/QLoRA training | `backend/training/reference_eda/train_lora.py` |
| PEFT adapter evaluation | `backend/training/reference_eda/evaluate_adapter.py` |
| Training requirements | `backend/training/reference_eda/requirements-training.txt` |
| Qwen3 0.6B config | `backend/training/reference_eda/configs/qwen3-0.6b.json` |
| Qwen3 4B config | `backend/training/reference_eda/configs/qwen3-4b.json` |
| Qwen3 8B config | `backend/training/reference_eda/configs/qwen3-8b.json` |
| Dataset report | `backend/training/reference_eda/dataset_v1/dataset_report.json` |
| Review manifest | `backend/training/reference_eda/review_manifest.json` |
| Train split | `backend/training/reference_eda/dataset_v1/train.jsonl` |
| Validation split | `backend/training/reference_eda/dataset_v1/validation.jsonl` |
| Held-out split | `backend/training/reference_eda/dataset_v1/held_out.jsonl` |

Historical checkpoints/adapters remain in their existing locations and preservation snapshots. No model, cache, checkpoint or PEFT artifact was modified or deleted.

## 5. Failures and exact causes

The full backend suite had:

- 0 failed tests
- 0 errored tests
- 4 skipped tests
- 1,255 passed tests

The one live HTTP probe initially returned HTTP 400 due to malformed `curl.exe` command-payload encoding. A corrected Python HTTP request succeeded. This is not an application failure.

No provider-removal application failure was found.

## 6. Remaining technical risks

1. Live Ollama generation is verified for `qwen3:8b`, but 4B and 0.6B live quality and tool behavior remain unverified.
2. The custom `insightos-qwen3-8b:latest` tag exists, but it is not established as a fine-tuned PEFT checkpoint with a direct base/dataset/evaluation provenance chain.
3. `qwen3:8b` is validated only as base runtime behavior; fine-tuning has not run under this new three-model plan.
4. Draft training datasets have not established complete human approval.
5. The application does not currently load PEFT adapters directly; a PEFT-to-Ollama/export or separate Transformers runtime deployment path remains required before specialized 4B/0.6B adapters can be served.
6. Docker/live application startup was not exercised in this regression run.
7. The 3,166 warnings are mostly Pydantic/SQLAlchemy deprecation warnings and do not represent test failures.

## 7. Readiness decision

**Provider removal is complete and verified.**

The repository is ready to proceed to model-training preparation, with the following gates:

- Finalize approved, immutable datasets.
- Establish base-model revisions and tokenizer compatibility.
- Establish an approved PEFT-to-local-runtime deployment/export method.
- Define 8B/4B/0.6B specialized roles and evaluation suites.
- Preserve historical adapters/checkpoints as non-production evidence until direct provenance is established.

**Not ready for unbounded production training or model promotion.** Ready for bounded preparation and preflight work only.
