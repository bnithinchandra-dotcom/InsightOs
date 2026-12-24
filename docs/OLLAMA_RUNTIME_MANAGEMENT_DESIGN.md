# Ollama runtime management design

## Current implementation

**VERIFIED**. `backend/app/agent/providers.py:OllamaProvider` checks version and installed model tags, uses `/api/ps` for resident models, and submits buffered chat and unload requests with `keep_alive=0`. `agent/model_router.py` and `model_lifecycle.py` coordinate role eligibility, single active generation, deadlines, bounded retries and cleanup. `agent/model_registry.py` records validation status per model; a registry approval does not guarantee compatibility with a particular PC. `backend/scripts/benchmarks/qwen3_live_benchmark.py` has benchmark admission (4 GiB floor and model size plus a reserve). Those values are benchmark guardrails and are not an application-wide minimum or a guarantee that a 16 GB PC can run a specific model.

## Discovery and provisioning

| State | Proposed behavior |
|---|---|
| Compatible existing Ollama | Discover via known install locations and trusted executable metadata. Probe explicit loopback candidates with deadlines and check version and features. Path and API response alone do not establish publisher trust. Explicitly ask whether to reuse a verified installation. Treat it as user-owned and do not change its environment, port, model store, startup policy or residency outside InsightOS requests. |
| No verified runtime | Offer automated installation of a pinned official Windows package over HTTPS after validating publisher, signed metadata and SHA-256. Consider the documented standalone Windows archive for a private sidecar after release-specific license and signing review. Windows documentation identifies a per-user background application and the loopback endpoint, plus platform and driver requirements. Do not assume setup flags, silent behavior or archive distribution terms are identical across releases. [Ollama for Windows](https://docs.ollama.com/windows). |
| Unhealthy or unsupported runtime | Offer repair or an approved compatible private runtime in parallel. Surface version mismatch, service conflict, timeout, missing model and low disk as distinct states. Keep analytical features available. Never kill an existing external process to reclaim a port. |
| Managed runtime | Launch the verified binary with controlled child-only environment, private loopback address and custom model directory. Track its handle, health and runner descendants. Prefer a private managed instance where security and single-generation guarantees matter. If reused Ollama accepts other clients, InsightOS cannot guarantee endpoint-wide exclusivity. No restart of a user-managed installation from the app. |

## Model lifecycle and failures

- Present exact supported tag, compatibility/role status, release digest and license before download. Fetch model manifests and size estimates when available, check the selected volume plus scratch headroom, and reserve capacity for other jobs. Model weights are downloaded on demand.
- An approved runtime/model-management service owns pull requests. Use Ollama pull progress where the pinned release supplies completed bytes and status, distinguish download from verification, and show indeterminate progress when totals are missing. Serialize management and inference where they contend. On interruption, keep the last verified available model usable. Before retry, re-enumerate available tags and verify the approved digest. Resume only if the target runtime demonstrates correct partial reuse. [Ollama pull API](https://docs.ollama.com/api/pull).
- Keep a single active InsightOS generation with queue deadlines, bounded retry, immediate unload and no automatic preload. Keep role mappings and exact-tag checks. Show stages rather than simulated token streaming. Leave memory eviction to Ollama and measure actual residency after success, error and cancellation.
- For 16 GB shared-memory systems, plan CPU-first until validated driver/device behavior supports acceleration. Probe available physical RAM, commit headroom, scratch space, filesystem writability and sustained pressure before pulling or submitting new work. Measure particular tags under concurrent upload, analytics and WebView2 load. Reject unsafe work with a clear reason. Do not silently choose a smaller model. An installed verified model can work offline if the runtime works and the selected workload fits.
- Keep owned and external model stores distinct. Only delete a verified InsightOS-managed tag after explicit selection and confirmation, or redirect the user to manage an external install. Upgrades stage signed binaries and compatibility checks, preserve the model directory, and allow rollback. Quarantine corrupt/unverified manifests and use explicit repair. Telemetry must not disclose dataset content or model prompts.

## License and release gates

**PARTIALLY VERIFIED**. The upstream Ollama repository publishes an MIT source license. That does not clear the exact Windows executable, GPU/runtime libraries, dependencies, model artifacts, adapters, hosted service terms or vendor trademarks. Review each pinned release/architecture and its notices. Prefer fetching vendor-distributed signed binaries directly when allowed, with a versioned runtime manifest and pinned hashes. Evaluate each exact model tag and source license before offering it. Bundling the approved package in an offline edition requires separate approval. [Ollama upstream license](https://github.com/ollama/ollama/blob/main/LICENSE).

**NOT VERIFIED**. No installer, port, service, download progress, model digest behavior, inference, or Windows CPU/iGPU comparison was executed.
