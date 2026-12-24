# Model and Training Artifact Preservation Report

Generated: 2026-12-08T20:00:27Z

## Verified weights

The primary source inventory identifies two model-artifact weight candidates:

- `backend/artifacts/qwen3-0.6b-hf-c1899de/model.safetensors`
  - Source SHA256: `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b`
  - Size: 1,503,300,328 bytes
  - Verified identically in both primary preservation snapshots.
- `temp-06b-audit/adapter/adapter_model.safetensors`
  - Source SHA256: `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab`
  - Size: 20,236,472 bytes
  - Verified identically in both primary preservation snapshots.

The exact runtime paths are absent from the consolidated target, but the source
weights are preserved in `_preservation` and were not modified or replaced.

## Training evidence

- 206 training/training-related files totaling 11.155 MB are present under the target.
- 208 model metadata, tokenizer, manifest, config, and weight candidates were found across target training, artifacts, and preservation areas.
- Training JSONL, benchmark bundles, evaluation reports, adapter metadata and release manifests remain preserved.
- No live training or live inference was executed.

## Disposition

- Preserve weights and adapters in `_preservation`; no runtime copy is proposed in this remediation phase.
- Preserve training/evaluation assets as archives unless a specific controlled batch requires source code or manifests.
- Do not mark model candidates as validated solely because files exist.
