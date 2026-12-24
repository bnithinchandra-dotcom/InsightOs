# Orchestrator reliability evidence

Date: 2026-12-21

## Decision

The second Qwen3 8B invocation in workflow `6cfc930c5d2c339ccf49581a5f6d6d18` was an intentional evidence-driven replan, not an accidental duplicate, retry, or validation repair. The first planning decision selected `get_eda_result` for analysis 17. Once that operation succeeded and its verified evidence was available, the graph returned to `orchestrator_plan` so the Orchestrator could decide whether another distinct operation was necessary. The objective from user message 224 was unchanged; the state now included the completed retrieval and its evidence.

The observed direct blocker was slow CPU-only Qwen3 8B inference on the much larger replan prompt. Ollama logged 6,009 input tokens and processed through 5,120 tokens at 265 seconds, then the request was cancelled after 78 generated tokens. This supports prompt-driven inference delay; it does not isolate all time spent in the request lifecycle or prove a memory-pressure cause.

## Historical call evidence

| Item | First planning call | Replan |
|---|---:|---:|
| Model / role / category | `qwen3:8b` / orchestrator / routing | `qwen3:8b` / orchestrator / routing |
| Input tokens | 1,439 | 6,009 (Ollama log) |
| Output tokens | 66 | 78 generated before cancellation; no completed provider response |
| Application duration | 92,778 ms | 521,986 ms; `provider_timeout` |
| Provider retries | 0 | 0 |
| Result | Selected retrieval of result 17 | No plan returned; workflow failed during planning |

The first call included 14,752 ms model load, 57,887 ms prompt evaluation, and 17,933 ms generation. The model was loaded for that call and appeared resident for the second. Ollama used a CPU runner; the integrated GPU was dropped. Its log reported 15.7 GiB total memory, 1.5 GiB free, and 20.5 GiB free swap at load. These measurements establish constrained host resources, not that memory pressure caused the timeout. No overlapping inference was found in the relevant Ollama logs; unrecorded or external contention cannot be excluded.

The replan added newly retrieved EDA evidence to the same objective. The planner also assembles bounded recent conversation context (up to 20 messages, each clipped to 1,200 characters). Aggregate token telemetry does not provide a reliable split between repeated history, prompt instructions, and EDA evidence, so the exact contribution of each prompt component is unknown. The first call allowed 256 output tokens and the replan 512; both used an 8,192-token context limit and Qwen thinking disabled. The JSON path uses deterministic sampling options.

## Timeout alignment

| Layer | Configured/effective value | Purpose and evidence |
|---|---:|---|
| Shared workflow deadline / backend admission | 1,200 s (20 min) | Durable absolute deadline; failure occurred before it elapsed. |
| Orchestrator routing profile | 660 s | Role/task budget before the request-specific cap. |
| Request workflow planner cap | At most 390 s; one provider attempt; `num_ctx=8192` | Applied by `RequestWorkflowServices.router`. |
| Model router and Ollama HTTP stream | `min(settings, profile)`; at most 390 s | Router bounds the request by both configured settings and role profile; provider uses that bound for the stream and HTTP timeout. |
| LangGraph node execution | No separate node wall-clock cap identified | Planner/provider calls are bounded as above and the active shared workflow deadline is available to the graph. |
| Vite HTTP server request receipt | 1,200,000 ms (1,200 s) | `httpServer.requestTimeout`; applies to receiving the client request, not the backend response duration. |
| Vite API proxy | 1,260,000 ms (1,260 s) | Proxy timeout, longer than the shared workflow deadline. |
| Browser API client | No explicit timeout found in `api.js` | Uses `fetch` and the caller-provided abort signal; no local default timer was found. |

The application telemetry duration of 521,986 ms exceeds the nominal 390,000 ms planner/provider cap by 131,986 ms while remaining below the shared 1,200-second workflow deadline. Available stage-level measurements do not explain this difference. Lifecycle admission/cleanup, server-side cancellation, memory pressure, and unrecorded competing work were not independently measured. No additional timeout was applied; the earlier timeout increase was not repeated.

## Correction

`backend/app/agent/request_workflow.py` now applies `_compact_planning_evidence` before serialized backend evidence is added to the planner prompt. It changes only successful `get_eda_result` results whose provenance status is `verified`, checks that the result source dataset/file matches the returned result scope, and retains the source, result identity, verification data, rows/columns, compact statistical findings, pair summaries, and dataset overview. Large histograms and non-top category frequencies are omitted from this planner projection. Persisted results and other tool results are not changed. The graph still asks the Orchestrator to make the next planning decision; no fixed tool sequence or longer timeout was introduced.

A read-only projection of the existing result-17 tool payload measured 18,077 serialized characters before compaction and 11,108 after. It retained result ID 17, dataset/file 27/27, 1,000 analyzed rows, verified provenance, and 33 derived findings. This was an in-memory projection only; it did not update the database or invoke a model.

## Regression verification

- `test_replan_compacts_verified_eda_evidence_and_preserves_objective`: passed. Exercises the planner prompt path with a large synthetic verified result and checks objective, scope, verification, key statistics, and bulky-field omission.
- `test_unverified_eda_evidence_is_not_compacted`: passed.
- `python -m pytest -q backend/tests/test_request_workflow.py backend/tests/test_agent_model_router.py --tb=short`: **105 passed, 17 subtests passed**, with four deprecation warnings.
- Pylance diagnostics found no errors in the modified source or test file; the reported diagnostics were unused-variable warnings.

The tests use controlled and synthetic data. They do not prove live Ollama inference performance, provider timeout behavior under CPU load, or four-role workflow completion.

## Failure preservation and acceptance

- Persisted EDA result 17 remains `Completed`, provenance-verified, and scoped to dataset/file 27/27. The read-only lookup found no new `run_eda_analysis` execution.
- The failed continuation persisted one user message (224) and one assistant failure message (225); it did not persist a successful final analytical answer. No replay or retry was sent.
- The existing result-retrieval path remains available, and compaction does not mutate the persisted result. The failed workflow was not resumed or replayed.
- The live workflow still did not reach 4B interpretation, 8B evidence review, or 0.6B presentation. Regional and changed-objective follow-ups, replay/idempotency after the failure, dashboard work, and Dataset 31 diagnosis remain untested.
- No live model call, browser action, data-service restart, database write, model download, Git staging, commit, or push was performed during this investigation/correction.

The evidence supports an intentional replan with a costly larger prompt as the proximate failure path. The timeout overrun mechanism is explained by per-phase HTTP timeouts and failure-time lifecycle cleanup; the exact historical 131,986-ms allocation and any contribution from host memory/resource contention remain unverified. No post-correction live inference was attempted, so reliability improvement is **not live-verified**. The four-model acceptance gate remains **FAILED/NOT MET**, and Draft 1 remains **INCOMPLETE**.

## 2026-12-21 Post-compaction Phase 1 verification

### Planner-path and prompt measurements

The production planner calls `_compact_planning_evidence` immediately before serializing retrieved backend evidence. Only successful `get_eda_result` entries with verified provenance and matching dataset/file scope are compacted. A verified scope mismatch raises rather than silently projecting it; unverified and unrelated results are passed through unchanged. The projection preserves the result ID, source identity, verification, analyzed-row count, derived findings, selected column/pair statistics, and dataset overview. The source object and stored result are not mutated.

Read-only reconstruction of the existing result-17 replan measured:

| Measure | Before compaction | After compaction |
|---|---:|---:|
| Serialized result-17 tool evidence | 18,077 chars | 11,108 chars |
| Assembled planner prompt | 19,738 chars / UTF-8 bytes | 18,848 chars / UTF-8 bytes |
| Assembled-prompt reduction |  | 890 chars (about 4.5%) |

The planner already clipped serialized evidence to 12,000 characters, explaining why the 6,969-character raw payload reduction produced only an 890-character prompt reduction. The compact projection still contains 5,605 characters of column summaries, 1,935 of findings, and 1,768 of dataset overview. Historical telemetry remains 6,009 input tokens before compaction; no post-compaction token measurement exists. Character counts are not token counts, and no live inference was run to claim a performance improvement.

### Timeout lifecycle and historical limit

The 390-second setting is not a single wall-clock cap over the full router lifecycle:

| Layer | Configured | Effective | What it bounds |
|---|---:|---:|---|
| Durable workflow deadline | 1,200 s | 1,200 s | Shared absolute deadline across the workflow |
| Orchestrator routing profile | 660 s | 660 s before request-specific cap | Role/task budget |
| Planner request cap | 390 s; one attempt | At most 390 s | Router budget includes generation-lock wait; the remaining budget is passed to the attempt |
| Ollama chat HTTP client | Remaining attempt budget (at most 390 s) | Same scalar value for connect/read/write/pool | HTTPX 0.29.0 phase inactivity limits, not one end-to-end wall-clock timer |
| Failure-time model release | Provider settings after planner cap: 390 s | Separate timeout for each release HTTP call | Residency check, unload request, and post-unload residency check |
| Lifecycle transition timeout | 420 s | Up to 420 s | Waiting for active leases; it does not cap the release HTTP requests |

The Orchestrator uses synchronous `OllamaProvider.complete` with `stream: false`. On a provider exception, `ModelLifecycleManager.generation_lease` synchronously attempts acknowledged release before re-raising. Release can issue `GET /api/ps`, an unload `POST /api/generate`, and another `GET /api/ps`; each request receives its own provider timeout. `AgentModelRouter` measures failure `request_duration_ms` from before generation-lock acquisition until after this cleanup, then writes that total into telemetry. Therefore a roughly 390-second inference timeout followed by 131,986 ms of queue/cleanup lifecycle can be recorded as 521,986 ms without exceeding the 1,200-second workflow deadline.

The installed HTTPX was checked with a local loopback response: a scalar 0.1-second timeout set all four phase values to 0.1 seconds, yet a response taking 443.6 ms completed because each read made progress within its phase limit. This was a local library-semantics check, not an Ollama request. The source and a controlled regression establish the mechanism by which telemetry can exceed 390 seconds; historical telemetry did not record phase-level release timing, so the exact 131,986-ms historical allocation cannot be proven. The historical Ollama log still records 6,009 input tokens, processing through 5,120 tokens at 265 seconds, and cancellation after 78 generated tokens; it does not provide the missing release-duration breakdown.

### Failure, replay, and evidence-preservation verification

- Focused command: `python -m pytest -q tests/test_agent_model_lifecycle.py tests/test_agent_model_router.py tests/test_request_workflow.py` — **121 passed, 27 subtests passed**. The controlled timeout test confirms one provider attempt, forced lifecycle release, no resident model afterward, and router telemetry longer than the provider attempt.
- Provider/stream cancellation command: `python -m pytest -q backend/tests/test_agent_streaming_integration.py` — **56 passed, 45 subtests passed**. These are controlled tests, not a live inference.
- Disposable PostgreSQL runner: `python backend/scripts/run_disposable_postgres_tests.py` — **27 passed**. It used a fresh PostgreSQL 16 container with tmpfs storage and stopped that container in its `finally` block; it did not use the original database.
- A controlled evidence-review timeout after deterministic EDA persisted a truthful `partial` response containing the verified measurements and an unresolved-objective notice. The persisted review recorded `provider_timeout` and no selected follow-up action. Replaying the same request returned the same response without another model or engine call; the EDA row remained singular. A new Everyday Chat request in the same conversation was then admitted and completed by the fixture stub; it did not invoke live inference.
- A planner-timeout graph test retained verified result references, left the source tool result's canonical JSON serialization unchanged, and replayed the terminal graph without a second planner invocation. Wrong-scope verified evidence is rejected, and unrelated tool results remain untouched. After the controlled cleanup test, a subsequent controlled router request also succeeded.

No application timeout was increased and no production application code was changed in this verification pass. The tests prove controlled failure behavior and persistence, not live Ollama cancellation latency or post-compaction inference speed.

### Phase 1 decision

The planner compaction is active and correct for verified, source-matched result evidence, but the assembled prompt reduction is modest and has no post-change token or live-inference measurement. Timeout behavior is explained at the code-path level; the exact historic cleanup contribution remains unmeasured. Controlled failure preservation, replay/idempotency, and subsequent request admission passed. No live inference or browser workflow was attempted. The four-model acceptance gate remains **FAILED/NOT MET**, and Draft 1 remains **INCOMPLETE**.
