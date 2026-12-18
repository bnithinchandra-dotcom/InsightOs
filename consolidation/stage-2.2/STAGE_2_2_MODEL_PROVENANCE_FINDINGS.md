# Stage 2.2 Model Provenance Findings

## Base and adapter relationship

The preserved full Hugging Face base weight is `C:\Users\NITHIN\Desktop\InsightOs\backend\artifacts\qwen3-0.6b-hf-c1899de\model.safetensors`. It is 1,503,300,328 bytes and SHA-256 `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b`.

The adapter is `C:\Users\NITHIN\Desktop\InsightOs\temp-06b-audit\adapter\adapter_model.safetensors`. It is 20,236,472 bytes and SHA-256 `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab`.

## Exact adapter base revision

The adapter configuration records:

- `base_model_name_or_path`: `unsloth/Qwen3-0.6B-unsloth-bnb-4bit`
- `revision`: null

`temp-06b-audit/experiment_manifest.json` also records `base_model_revision: null` and must not be interpreted as an immutable resolved revision. No direct record proves the adapter used the preserved full Hugging Face base checkpoint. It may have been derived from an equivalent or separate Unsloth 4-bit base, but that relationship is **UNKNOWN**.

## Adapter classification

The existing manifest explicitly identifies:

- Experiment: `synthetic_qlora_smoke_test`
- Training examples: 4 synthetic
- Training steps: 3
- Approved InsightOS data: false
- Production training: false
- Production ready: false
- Quality evaluation: not performed
- Adapter reload/inference: passed

Therefore the adapter remains **NON-PRODUCTION**. Integrity and successful reload do not establish training suitability or product provenance.

## Separate production training

No direct evidence establishes a separate production Qwen3 0.6B training run.

Evidence against a production claim:

- `backend/training/finetuning/docs/qwen3_0_6b_final/README.md` declares training status `TRAINING_NOT_STARTED_APPROVAL_REQUIRED`.
- The 0.6B reference-EDA config is a preparation/training configuration, not a completed-run manifest.
- `dataset_report.json` reports 250 draft examples, zero approved examples, and fine-tuning unauthorized.
- `review_manifest.json` reports changes-required/not approved for fine-tuning.
- `validation_report.json` reports synthetic-only data, passed adapter reload/inference, no quality evaluation, and no production approval.

## Dataset/checkpoint link findings

The 0.6B training config links model `Qwen/Qwen3-0.6B`, revision `c1899de289a04d12100db370d81485cdf75e47ca`, and `dataset_v1`. It does not link to a resulting adapter or checkpoint hash.

No existing manifest connects:

- A completed checkpoint hash.
- Adapter hash.
- Train/validation/held-out file hashes.
- A human-approved training decision.
- Hardware, code revision and evaluation metrics.
- A final training run to the synthetic smoke adapter.

## Recovery implication

Do not recover or advertise the adapter as an InsightOS production model or as derived from the verified Hugging Face weight. Any future model recovery or provenance update requires direct evidence from a completed run manifest and immutable base/dataset/checkpoint hashes.
