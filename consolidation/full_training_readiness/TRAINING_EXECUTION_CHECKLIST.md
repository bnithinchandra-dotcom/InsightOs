# Controlled training checklist

1. Resolve every issue in `REMAINING_BLOCKERS.md`; obtain separate explicit training authorization.
2. Verify source and candidate hashes in `FILE_HASH_MANIFEST.json`.
3. On intended Kaggle CUDA image, install the pinned dependencies and capture package, CUDA, GPU, and VRAM versions.
4. Run `TRAINING_PIPELINE/run.py MODEL --mode dry-run` for each model; require a passing gate and token lengths below each configured maximum.
5. Review separate 8B, 4B, and 0.6B configurations and exact model revisions.
6. Run training only after authorization and passing gates; monitor loss, validation metrics, and checkpoints.
7. Evaluate held-out data once after model selection using a separate checkpoint and record real predictions and metrics.
