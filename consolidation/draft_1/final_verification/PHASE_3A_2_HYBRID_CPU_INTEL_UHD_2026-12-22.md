# Phase 3A.2 hybrid CPU and Intel UHD inference

**December 22, 2026 · BLOCKED.** The existing guard measured 2.47 GiB available against the 6.87 GiB cold admission threshold. No inference was dispatched. CPU remains the configured fallback. No runtime code, settings, model artifacts, or production data were changed.

## Safety and architecture

Repository <local home>/Desktop/InsightOs2, branch insightos-2, HEAD b63b128c49f38668323c37b3d5ee44f00cae6df9. The initial Git inventory returned 32,983 visible untracked entries and emitted permission warnings for some directories. A PowerShell filter used for the tracked status did not provide a reliable tracked-change count. Existing work, including the Phase 3A benchmark and tests, was left in place.

Authenticated admission invokes the durable LangGraph workflow. The planner builds and budgets evidence before dispatch through the model router. The router uses a process-local generation semaphore and lifecycle leases. When a different tracked model is selected, the lifecycle can unload the previous model. Consecutive same-model calls can reuse its five-minute default residency. The buffered provider returns the complete planner response for schema and runtime validation before a tool can execute. The separate streaming provider and direct Ollama TTFT probe already exist. The probe rejects truncated streams and measures generated and content arrival separately, without exporting reasoning text. This phase added no production streaming path or hardware-selection policy.

## Hardware, runtime and compatibility

- Intel Core i7-13620H, 10 physical cores, 16 logical processors and 15.70 GiB physical RAM. Intel UHD Graphics for 13th Gen Intel Processors, PCI 8086:A7A8, driver 32.0.101.7076. Hardware identifiers come from the [Phase 3A.1 inventory](PHASE_3A_1_RUNTIME_PERFORMANCE_2026-12-22.md).
- Running Ollama PID 29684 used <local home>/AppData/Local/Programs/Ollama/ollama.exe, the same executable resolved by PowerShell. The loopback API returned version 0.40.25 and an empty resident-model list. No separate llama-server process was observed. This snapshot cannot exclude future requests to the service.
- The startup log recorded OLLAMA_VULKAN=true, OLLAMA_IGPU_ENABLE unset, and selected CPU inference after discovering Intel UHD as Vulkan0. The installed binary's log explicitly names OLLAMA_IGPU_ENABLE=1 as the opt-in. No additional flags were proven necessary. [Ollama hardware support](https://docs.ollama.com/gpu)
- Upstream Ollama has a NumGPU request control, including a CPU-only zero value. Exact installed-runner behavior for a positive partial layer limit remains unverified. The existing application and TTFT probe do not expose that experiment. Verify a future split from the runner's GPU layer allocation, Ollama residency fields, and active Windows GPU counters mapped to the Intel PCI adapter. [Upstream scheduling implementation](https://github.com/ollama/ollama/blob/main/server/sched.go)

## Memory admission and resource sample

The read-only probe verified qwen3:8b, Q4_K_M, digest 500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41. The separate Windows counter sample measured 2,670 MB available, 29.28 GiB committed against 48.95 GiB, 32.0% host CPU, 21.7 pages input/s and 0 pages output/s. Large working sets included Memory Compression at 1.35 GiB and vmmemWSL at 721 MiB. Two GPU adapter counter instances reported 970 MiB and 8 KiB shared use, with zero dedicated use for both. The instances were not mapped to PCI devices. Intel-specific usage, budget and activity cannot be concluded from those readings.

The existing weight-size-plus-reserve check remains a minimum preflight for either backend. It does not model measured KV, CPU scratch, Vulkan staging or duplicate allocations. Integrated GPU bytes come from host memory. A future hybrid admission model should preserve this floor until profile-specific measurements establish safe overhead, include other residency and commit headroom, and avoid counting shared allocations twice. No guard changes were justified.

## Performance and planner quality

| Measurement | Historical CPU cold, n=1 | New CPU cold/warm | Intel UHD automatic or bounded split |
|---|---:|---|---|
| Model loading | 18.46 s | Skipped | Skipped |
| Prompt evaluation | 68.67 s, 2,225 tokens | Skipped | Skipped |
| Generation | 65.47 s, 242 tokens, 3.70 tokens/s | Skipped | Skipped |
| Provider duration | 153.24 s | Skipped | Skipped |
| Generated/content TTFT | Unmeasured | Skipped | Skipped |
| Minimum available RAM and VRAM | 152 MB, zero VRAM | Skipped | Skipped |
| Planner validation | Rejected | Unmeasured | Unmeasured |

The historical 8K CPU run used one slot, eight compute threads, 1,152 MiB FP16 KV and a 240 MiB CPU compute buffer. It found no cached prefix. The captured validation evidence does not identify the invalid field. Offline planner fixtures cover required fields, invalid types, runtime-owned fields, evidence validation and tool decisions. Live planner validity, role-switch GPU release, warm and prefix reuse, actual layer split, and frontend delivery remain open. [Historical verification](PHASE_2_ORCHESTRATOR_VERIFICATION_2026-12-21.md)

## Regressions

From the repository root:

    .venv/Scripts/python.exe backend/scripts/benchmarks/qwen3_ttft_benchmark.py
    .venv/Scripts/python.exe -m pytest -q backend/tests/test_agent_model_router.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_runtime.py backend/tests/test_slim_orchestrator.py backend/tests/test_request_workflow.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_qwen3_ttft_benchmark.py backend/tests/test_qwen3_live_benchmark.py -p no:cacheprovider --tb=line
    .venv/Scripts/python.exe -m pytest -q backend/tests/test_agent_model_lifecycle.py::test_ollama_attempt_cancels_socket_and_bounds_failure_cleanup -p no:cacheprovider --tb=line

The combined suite returned 326 passed, 62 subtests passed, one skipped and three failed. The existing immediate-unload and telemetry snapshot benchmark tests encountered Windows temporary directory permissions. The socket cancellation fixture expected EOF, while Windows raised connection reset in the combined suite and connection aborted on the isolated rerun. That assertion reproducibly failed. No changes were made to the fixture. No new GPU failure mocks were added because a hybrid execution path was not introduced. Existing tests cover admission, lifecycle, planner validation and stream truncation.

## Decision and continuation criteria

BLOCKED by memory. Keep the original service untouched. When the same guard passes and the runtime is idle, use one isolated loopback runtime at a time and verify the digest before each matched comparison. Compare CPU-only against automatic Vulkan placement first, with identical prompts, context, sampling and output budgets. Proceed to bounded partial placement only after confirming the installed backend honors that control. Require actual Intel layer allocation, process-attributed GPU activity, sufficient physical and commit headroom, a valid production planner decision, a safe return to CPU, and a measured performance benefit before proposing an opt-in. No speedup, memory saving or hybrid acceptance is claimed.
