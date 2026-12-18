# GPU preflight

No GPU is available locally (LOCAL_GPU.json). No base-model load, real inference, generation latency, NF4 kernel, VRAM peak, backward pass or optimizer feasibility was measured. Kaggle execution remains required for every model.

Runtime records GPU count, names, capability and independent per-device memory statistics. The existing reviewed 8B frozen inference device policy requires two CUDA devices with individual budgets; 4B/0.6B use CUDA:0. Training placement is unchanged. Two T4 memory pools are never summed as unified allocatable memory. Model weights are frozen before forward checks, pinned weight hashes and quantization are verified, load/forward/generation evidence is written, and model/GPU cleanup is performed even on failure. Generation needs the preserved approved register and is blocked when it is absent. Instrumented lifecycle tests validate ordering and failure cleanup only.
