# WSL Ubuntu Model-Development Environment Inventory

## Scope and safeguards

Read-only inspection was limited to the running Ubuntu WSL distribution, its
`/home/nithin` filesystem, the mounted Windows worktrees and preserved snapshots,
and relevant model/training files. The `docker-desktop` distribution appeared
in the WSL listing but was not entered or used. No packages were installed, no
notebook cells or project training/evaluation scripts were executed, no models
were loaded, no services were started, and no WSL settings or files were
changed.

## Distribution, OS, paths and storage

| Item | Observed value |
|---|---|
| WSL distributions | `Ubuntu` and `docker-desktop` were Running, WSL version 2; only Ubuntu was inspected. |
| Ubuntu | 24.04.2 LTS (Noble Numbat), `VERSION_ID=24.04`. |
| Kernel | `5.15.167.4-microsoft-standard-WSL2`. |
| WSL project checkout | `/home/nithin/workspace/InsightOs` on the Linux root filesystem. |
| User/cache paths | `HOME=/home/nithin`; relevant experiment and training bundles are under `/home/nithin/.cache/insightos`. |
| Filesystems | `/` is ext4; `/mnt/c` is a Windows `9p` mount. WSL experiment files listed below are under `/home` (WSL filesystem); Windows worktree copies are under `/mnt/c`/the Windows desktop path. |
| Relevant environment variables | In the inspected process, `HF_HOME`, `HF_HUB_CACHE`, `TRANSFORMERS_CACHE`, `TORCH_HOME`, `CUDA_HOME`, `CUDA_PATH`, `CUDA_VISIBLE_DEVICES` and `LD_LIBRARY_PATH` were not set. `PATH` includes `/usr/lib/wsl/lib` and Windows-mounted tool paths. This is a process snapshot, not a claim about every shell startup file. |
| GPU/CUDA probes | `/dev/dxg` exists. `nvidia-smi` and `nvcc` were not found. CUDA runtime version, usable GPU, driver compatibility and actual GPU availability were not established. |
| Hugging Face cache | `/home/nithin/.cache/huggingface` is absent. |

## Python and installed model packages

| Interpreter | Version | Checked packages |
|---|---:|---|
| `/usr/bin/python3` | 3.12.3 | `torch`, `transformers`, `peft`, `bitsandbytes`, `accelerate`, `trl`, `datasets`, and `pip` not installed. |
| `/home/nithin/workspace/InsightOs/.venv/bin/python` | 3.11.18 | Same checked packages not installed. |
| `/home/nithin/workspace/InsightOs/backend/.venv/bin/python` | 3.12.3 | Same checked packages not installed. |
| `/home/nithin/workspace/InsightOs/backend/training/finetuning/.venv/bin/python` | 3.11.18 | Same checked packages not installed. |

The smoke-archive manifest declares versions (including `torch 2.11.0+cu130`,
`transformers 5.17.0`, `peft 0.21.2`, `bitsandbytes 0.50.2`,
`accelerate 1.15.0`, `trl 1.15.0`, and `unsloth 2026.11.1`). These are
manifest claims for that smoke artifact; none was installed in the WSL
environments checked. The declared CUDA-tagged Torch version does not establish
an installed CUDA runtime in WSL.

## Training, evaluation and QLoRA source

These are source/configuration artifacts, not proof that a run was executed:

1. **Reference EDA Qwen3-0.6B LoRA**
   - Trainer: `/home/nithin/workspace/InsightOs/backend/training/reference_eda/train_lora.py`.
   - Evaluator: `/home/nithin/workspace/InsightOs/backend/training/reference_eda/evaluate_adapter.py`.
   - Config: `backend/training/reference_eda/configs/qwen3-0.6b.json`.
   - Config pins `Qwen/Qwen3-0.6B` revision
     `c1899de289a04d12100db370d81485cdf75e47ca`; Linux x86_64 CUDA, Python
     `>=3.10,<3.13`, minimum estimated VRAM 8 GiB; maximum sequence length
     2048; NF4 4-bit bitsandbytes with double quantization and automatic
     compute dtype; LoRA rank 8, alpha 16, dropout 0.05, target modules
     q/k/v/o/gate/up/down; batch 1, gradient accumulation 8, learning rate
     `2e-5`, one epoch, warmup 0.03, weight decay 0.01, gradient checkpointing,
     seed 20260616.
   - Dataset: `dataset_v3` has 250 draft examples (150 train, 50 validation,
     50 test), 40 evaluation cases, and zero approved examples. Its manifests
     say `training_ready=false` and `fine_tuning_run_authorized=false`.
   - Configured output: `backend/artifacts/reference-eda-qwen3-0.6b`; no
     checkpoint, adapter or run manifest was found there in the checked WSL
     project tree.

2. **Proposed Qwen3-8B QLoRA v1**
   - Config: `/home/nithin/workspace/InsightOs/backend/training/milestone5/qlora_v1/qlora_config.yaml`;
     dataset preparation source is in the same directory.
   - Status is `proposed_unverified`, `training_authorized: false`,
     `configuration_tested_on_gpu: false`, `qlora_run_performed: false`,
     `model_weights_downloaded: false`, and package compatibility is unverified.
   - Pins `Qwen/Qwen3-8B` and tokenizer to revision
     `b968826d9c46dd6066d109eabc6255188de91218`; NF4 4-bit, double
     quantization, FP16; LoRA rank 8/alpha 16/dropout 0.05; max sequence 2048;
     batch 1, gradient accumulation 8, gradient checkpointing, learning rate
     `2e-5`, cosine scheduler, warmup 0.05, weight decay 0.01, one epoch,
     `paged_adamw_8bit`, seed 20261108, epoch evaluation/save, early stopping.
     The config estimates 32 GiB minimum and 40 GiB recommended VRAM; this
     estimate was not validated on the inspected machine.

3. **Qwen3-0.6B final-training notebook and bundle pipeline**
   - Notebook:
     `/home/nithin/workspace/InsightOs/backend/training/finetuning/notebooks/qwen3_0_6b_final_training.ipynb`.
     It contains 12 cells, 10 code cells, zero populated execution counts and
     zero output cells. It contains a package-install cell, a bundle-approval
     gate, a QLoRA training cell, and evaluation code; none was executed.
   - Its training cell uses `unsloth/Qwen3-0.6B-unsloth-bnb-4bit`, 4-bit FP16,
     max sequence 2048, LoRA rank 16/alpha 32/dropout 0.05, batch 2,
     gradient accumulation 8, learning rate `2e-4`, warmup 0.03, three epochs,
     seed 3407, periodic evaluation/saves, and writes under `/kaggle/working`.
     The notebook's input path is a Kaggle mount, not the WSL filesystem.
   - The reference YAML at
     `backend/training/finetuning/configs/qwen3_0_6b_reference_training.yaml`
     sets `execution_status: blocked`, `execute_training: false`,
     `human_approval_required: true`, and leaves the base-model revision to be
     recorded before training. The model revision in the final-training
     manifests remains unresolved.
   - The corresponding `qwen3_0_6b_final/pipeline.py` generates the portable
     training package/notebook. It is not evidence that the embedded notebook
     was run.

4. **QLoRA v2 dataset workflow**
   - Sources and manifests are under
     `/home/nithin/workspace/InsightOs/backend/training/milestone5/qlora_v2`.
     The checked manifest records 150 candidates, zero approved training
     examples, zero training export rows, `NOT READY`, and
     `training_authorized: false`.

## WSL-resident artifacts and provenance

- The only model-weight file found in the WSL project/cache search was
  `/home/nithin/.cache/insightos/experiments/insightos_qwen3_0_6b_smoke/adapter/adapter_model.safetensors`
  (20,236,472 bytes; SHA-256
  `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab`).
  Its companion adapter config, tokenizer, tokenizer config, chat template
  and README are listed and hashed in
  `wsl_model_artifact_provenance.csv`.
- The incoming ZIP
  `/home/nithin/.cache/insightos/incoming/insightos_qwen3_0_6b_validated.zip`
  is byte-identical by SHA-256 to copies in the primary worktree and both
  primary preservation snapshots. Its manifest describes a **synthetic**
  QLoRA smoke test (4 examples, 3 steps, NF4 4-bit, FP16, reported Tesla T4),
  states no approved InsightOS data or production training, and marks the
  adapter not production-ready. These are archived manifest claims; no local
  WSL run log or independent model-quality evaluation was found.
- No complete base-model checkpoint was found in the WSL project or Hugging
  Face cache. A 1.5 GB `Qwen3-0.6B` base model and tokenizer/config files are
  present in the Windows primary worktree and preservation snapshots, but that
  local model is not established as the exact
  `unsloth/Qwen3-0.6B-unsloth-bnb-4bit` base named by the adapter.
- The final-training directory manifest says training has not started, approval
  is required, the base revision is unresolved, and train/evaluation splits
  contain no approved records. The separate WSL/Windows
  `training_ready_bundle.zip` variants have the same 43 member names but differ
  in four member contents and container SHA-256. Both variants still state
  `human_approved=false`, `training_executed=false`, and
  `BLOCKED_INSUFFICIENT_VALID_TARGETS`. The direct WSL final-training
  directory and the archived bundle also disagree on a complete-target count;
  treat these as distinct, unreconciled snapshots.
- Other WSL ZIPs (`training_bundle`, `storytelling_enriched_bundle`, and
  `final_training_data`) contain no model-weight members. Their Windows
  worktree/backup counterparts were not found by exact filename, except for
  the separate training-ready bundle noted above.

## Evidence unavailable

- Installed PyTorch/Transformers/PEFT/bitsandbytes/Accelerate/TRL/Datasets
  versions in WSL; pip is absent in all four checked environments.
- Verified NVIDIA driver, CUDA toolkit/runtime, GPU model, usable VRAM, or
  compatibility with bitsandbytes/Unsloth.
- The exact base-model snapshot/revision used for the synthetic adapter;
  the adapter config has a null revision and the manifest says it is unresolved.
- An approved training/evaluation dataset, a final-model training run log,
  evaluation metrics, or a full trained final checkpoint.
- A reproducible equivalence mapping between the different training-ready
  bundle snapshots.

No training, inference, installation, extraction, service start, or WSL
configuration change was performed.
