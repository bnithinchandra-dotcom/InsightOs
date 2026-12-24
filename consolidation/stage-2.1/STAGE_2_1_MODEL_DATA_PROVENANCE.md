# Stage 2.1 Model and Dataset Provenance

## Provenance summary

No complete end-to-end provenance chain is established. Relationships found in existing manifests are listed below; missing relationships are marked UNKNOWN rather than inferred.

| Artifact/run | Existing evidence | Relationship | Status |
|---|---|---|---|
| Hugging Face base checkpoint | `backend/artifacts/qwen3-0.6b-hf-c1899de/model.safetensors`; config/README | README identifies upstream `Qwen/Qwen3-0.6B-Base`; config pins architecture revision context separately | Weight bytes verified; exact upstream revision of the local weight not independently established |
| Training configuration | `backend/training/reference_eda/configs/qwen3-0.6b.json` | Model `Qwen/Qwen3-0.6B`, revision `c1899de289a04d12100db370d81485cdf75e47ca`, dataset `dataset_v1` | Configuration link established |
| Training dataset | `dataset_v1/train.jsonl` | 200 records; v1 config and dataset report reference it | Dataset verified; record-level approval UNKNOWN and fine-tuning not authorized |
| Validation dataset | `dataset_v1/validation.jsonl` | 25 records; named in dataset report/review manifest split | Verified; approval UNKNOWN |
| Held-out dataset | `dataset_v1/held_out.jsonl` | 25 records; held-out/human-review suite references | Verified; approval UNKNOWN; held-out tool run coverage incomplete |
| Human review | `review_manifest.json`, `dataset_report.json`, `review_history.jsonl` | Zero approved training records; fine-tuning explicitly unauthorized | Authoritative review state established as not approved |
| Synthetic adapter | `temp-06b-audit/adapter/adapter_model.safetensors`; `experiment_manifest.json` | Base name `unsloth/Qwen3-0.6B-unsloth-bnb-4bit`; synthetic 3-step, 4-example smoke run | Adapter verified; not linked to an approved training dataset or a final training run |
| Adapter base relationship | Adapter config and base model README | Names differ between full HF base and Unsloth 4-bit base | Exact base compatibility/provenance UNKNOWN |
| Final 0.6B training run | Existing README/config and preservation evidence | No final checkpoint or run manifest linking a dataset hash to resulting weights | UNKNOWN |
| Evaluation run | Dated live-benchmark Markdown and data2 reports | Historical evaluation evidence exists for separate Qwen3 runs; exact model/dataset link is not complete | Partially documented; run-specific provenance may be established separately, not assumed |
| Correction history | `data/data2/correction_history.jsonl`; QLoRA v2 reports | 30 correction records, 150-candidate audit context | Dataset correction provenance present; no link to final adapter/training run |
| 4B/8B checkpoints | Ollama tags and 8B evaluation documentation | Ollama tags do not identify a Hugging Face checkpoint | UNKNOWN; no identity inference permitted |

## Explicit unknown relationships

- Whether the synthetic adapter was derived from the preserved full-precision 0.6B base weight.
- The exact base-model revision used for the synthetic adapter.
- Any final production 0.6B checkpoint produced from the `dataset_v1` corpus.
- Any training run that consumed or approved the primary/acceptance `dataset_v1` variant.
- The authority decision for the primary versus acceptance/target dataset serialization.
- A complete evaluation run linking model checkpoint, adapter, split hashes, metrics, hardware and code revision.
- Whether Qwen3 4B/8B Ollama tags correspond to any local Hugging Face weight.

**Provenance status: VERIFIED WITH LIMITATIONS**
