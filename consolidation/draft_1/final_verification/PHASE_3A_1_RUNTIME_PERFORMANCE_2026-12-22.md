# Phase 3A.1 runtime performance and Intel UHD assessment

December 22, 2026. Branch insightos-2, HEAD b63b128. The initial worktree had 40 tracked changes and existing untracked work, including the Phase 3A TTFT probe and its tests. This assessment adds only this report.

## Decision

Retain CPU fallback. Windows Ollama 0.40.25 discovered the Intel UHD through Vulkan, then explicitly excluded the integrated device. Its startup log names OLLAMA_IGPU_ENABLE=1 as the opt-in. OLLAMA_VULKAN was already true. The selected inference device was CPU. Vulkan enumeration establishes driver discovery. Runner layer allocation and measured activity are required to establish acceleration.

The existing admission guard blocked inference before dispatch. It observed 2.44 GiB available against a 6.87 GiB minimum for the installed model, with no resident models. The minimum is a preflight threshold derived from the model file size and the existing 2 GiB reserve. Safe operation still depends on avoiding the existing abort thresholds during inference. Applying the same threshold to the shared-memory GPU experiment is necessary because it draws on system RAM. No services, drivers, firmware, application settings, model weights, or production data were changed.

## Hardware and runtime inventory

- Windows 26H2 build 26300, AMD64. Intel Core i7-13620H with 10 physical cores and 16 logical processors. Physical RAM was 15.70 GiB and free space on the workspace volume was 122.23 GiB.
- Intel UHD Graphics for 13th Gen Intel Processors, PCI 8086:A7A8, 64 execution units and driver 32.0.101.7076. Intel lists Vulkan 1.3, OpenCL 3.0, DirectX 12 and OpenGL 4.6. Only Vulkan discovery was verified in Ollama. [Intel processor specifications](https://www.intel.com/content/www/us/en/products/sku/232130/intel-core-i713620h-processor-24m-cache-up-to-4-90-ghz/specifications.html) [Intel graphics API support](https://www.intel.com/content/www/us/en/support/articles/000005524/graphics.html) [Ollama hardware support](https://docs.ollama.com/gpu)
- Windows samples showed 2,441–2,490 MB available, 29.38–29.41 GiB committed against a 48.95 GiB limit, 34.2–39.8% host CPU use, and 4,390–4,930 pages input per second. These are current host-wide samples without inference. Per-thread CPU during inference and historical paging attribution remain unknown.
- Two Windows GPU counter instances reported approximately 1.04 GiB and 8 KiB shared usage. The counter instances were not mapped to PCI devices. The Intel-specific shared-memory budget, free shared capacity, and utilization under inference remain unknown.
- Installed model qwen3:8b, Q4_K_M, 5,225,388,164 bytes, digest 500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41. Server startup reported default five-minute keep-alive, context and parallel overrides at zero, and KV cache type unset. Historical runner logs supply the effective values for the recorded request.

## Runtime audit and historical CPU baseline

The authenticated message endpoint in api.py enters request_admission.py, which restores or initializes the PostgreSQL-backed request and invokes the checkpointed LangGraph workflow. request_workflow.py and langgraph_orchestrator.py assemble and route the planner request. runtime.py and slim_orchestrator.py provide the workflow invocation and planner validation. Planner input compacts verified evidence and applies a context budget. The LangGraph path uses LangChain runnable configuration and routes completion through the custom model router and provider.

model_router.py uses a single generation semaphore, bounded retries and model leases. model_lifecycle.py coordinates active generations, probes residency, and unloads a previously tracked model when switching roles. A 300-second application keep-alive allows same-role reuse but cannot override a role-switch unload. The HTTP provider returns a complete buffered planner response. The frontend polls progress separately and publishes the assistant message after the POST resolves. The separate streaming provider is a possible measurement path if the complete JSON is validated before any tool invocation and private reasoning stays outside browser events.

The historical CPU runner used 8 compute threads, one slot, 8,192 context tokens, 1,152 MiB of FP16 KV cache and a 240 MiB compute buffer. Its 2,225-token prompt had zero cached prefix tokens. Prompt processing reached 1,024 tokens at 23.97 s and 2,048 at 61.45 s. Flash Attention was reported by that runner. Prompt caching was enabled but provided zero reuse for that first request. This shows where time was spent, while the effects of CPU scheduling, bandwidth and paging remain unisolated.

| Metric | Historical CPU cold, n=1 | CPU warm | Intel UHD Vulkan partial or other |
|---|---:|---|---|
| Load | 18.46 s | Unmeasured | Unmeasured |
| Prompt evaluation | 68.67 s | Unmeasured | Unmeasured |
| Generation | 65.47 s, 3.70 tokens/s | Unmeasured | Unmeasured |
| Tokens in/out | 2,225 / 242 | Unmeasured | Unmeasured |
| Provider wall time | 153.24 s | Unmeasured | Unmeasured |
| TTFT and full browser latency | Unmeasured | Unmeasured | Unmeasured |
| Host CPU and RAM | 43.2–98.7% CPU, 152 MB minimum available, runner peak working set 5.64 GB | Unmeasured | Unmeasured |
| GPU | CPU runner, zero reported VRAM | Unmeasured | Discovery only, no runner started |
| Planner decision | Schema validation failed | Unmeasured | Unmeasured |

The historical cold sample comes from the [December 21 verification](PHASE_2_ORCHESTRATOR_VERIFICATION_2026-12-21.md). No before/after change, median, or p95 can be calculated.

## Verification and acceptance

Read-only inventory and admission were verified. No matched CPU/GPU, cold/warm, context, residency transition, prefix-variation, or thread sweep was run. Production streaming and authenticated browser acceptance remain unverified. The existing benchmark files were retained. The TTFT probe records direct Ollama milestones and validates a synthetic JSON response. It does not yet parameterize a GPU comparison or capture per-run GPU engines and layer allocation.

From the workspace root, the following regression command passed 127 tests and 27 subtests with four warnings. This is offline fixture evidence.

    .venv/Scripts/python.exe -m pytest -q backend/tests/test_qwen3_ttft_benchmark.py backend/tests/test_agent_model_router.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_request_workflow.py -p no:cacheprovider

## Matched experiment when admission passes

1. Run the unchanged 8K CPU baseline using the installed digest, fixed prompts and output budget. Capture cold and same-prompt warm runs, then vary the prompt prefix to distinguish reuse from residency. Validate planner decisions separately from the synthetic timing probe.
2. Use the same Ollama version in an isolated test service with Vulkan and the integrated GPU opt-in. Check the original service has no active inference and avoid duplicate model residency. Capture the actual count of offloaded layers from runner logs and align Ollama residency with Windows GPU engine, shared memory, page input, and host RAM samples. Try partial offload only if the installed runner exposes a supported control.
3. Compare latency and CPU pressure alongside physical and shared memory headroom. If validation, headroom or performance fails acceptance, retain CPU. Compare context and thread limits separately after a stable baseline. Only evaluate a smaller context when the full evidence and output budget fit.
4. Measure role transitions and complete authenticated delivery in an isolated workflow fixture before changing residency or production streaming.

Rollback for this phase consists of removing this report. There are no runtime changes to revert.
