# Four-model workflow evidence

Date: 2026-12-19

## Installed roles

| Role | Configured tag | Ollama evidence |
|---|---|---|
| Everyday Chat | `qwen3:1.7b` | Installed |
| Orchestrator | `qwen3:8b` | Installed |
| Analytics Specialist | `qwen3:4b-instruct` | Installed and live-tested |
| Presentation Specialist | `qwen3:0.6b` | Installed |

## Verified evidence

- A live Qwen3 4B Instruct probe accepted verified P90 evidence `4.6` for `amount` and returned P90 as the selected statistic.
- Disposable PostgreSQL runs verified persisted workflow and assistant IDs, review decisions, task identities, replay behavior and real deterministic EDA engine results.
- Focused regressions verified bounded review, duplicate rejection, earlier-result retrieval, presentation timeout preservation and wrong-scope protection.

## Remaining gate

The complete authenticated four-role Stage A through G workflow was not executed in a browser because no authorized existing browser session was available. No 1.7B, 8B or 0.6B live call is therefore claimed as part of a newly executed authenticated application workflow.


## 2026-12-19 authenticated workflow addendum

An authorized browser session was available for this pass; the earlier statement above records the preceding pass and is superseded for current browser availability.

- A live `qwen3:8b` orchestrator plan and two `qwen3:4b-instruct` specialist handoffs (Data Intelligence and Analytics Modelling) completed for Dataset 27/file 27.
- The deterministic engine completed and persisted EDA result 17 with dataset/file/table provenance.
- A subsequent Analytics Modelling call was blocked by the account's 24,000-token cooldown. The 8B review artifact has no decision due to the same cooldown, and the 0.6B Insights Visualization task failed with `account_model_cooldown`. These roles did not complete their workflow stages.
- The same-conversation earlier-result request completed by retrieving result 17 without model calls or an EDA rerun. This is not a substitute for the blocked model review or presentation stages.
- Everyday Chat's 1.7B role was not invoked as part of this analytics conversation. The four-model authenticated analytics workflow remains **PARTIALLY VERIFIED**, not complete. See [Authenticated dataset acceptance](AUTHENTICATED_DATASET_ACCEPTANCE.md).

## 2026-12-21 cooldown and session recheck

- The account cooldown deadline had elapsed, but the persisted user counter still read 24,000. The account-budget implementation resets that counter at the next admitted generation. No model call was sent to probe it; the local Ollama API exposed installed tags but no separate remaining-token capacity.
- The existing app page showed the sign-in form, and the protected workspace-profile request returned HTTP 401. No authenticated session was available for a browser-initiated continuation.
- Therefore, this recheck added no model invocations, role outputs, workflow/message IDs, engine executions, or analytical artifacts. Completion of the remaining 4B interpretation, 8B evidence review, 0.6B presentation, final assistant persistence, and agentic follow-ups remains **UNTESTED/BLOCKED ON AUTHENTICATED BROWSER ACCESS**. The earlier Dataset 27/result 17 evidence is unchanged and is not represented as a newly completed four-model workflow.

## 2026-12-21 authenticated continuation attempt

The authenticated browser opened existing conversation 75 and submitted one continuation request. Workflow `6cfc930c5d2c339ccf49581a5f6d6d18` persisted user message 224 and assistant message 225. Two `qwen3:8b` orchestrator/routing invocations were recorded: one completed (1,439 input, 66 output tokens); the next timed out with `provider_timeout` after 521,986 ms during the plan stage targeting the Data Intelligence route. The browser POST returned HTTP 200, but the persisted workflow ended `failed` and the assistant response was the timeout error.

The request retrieved persisted EDA result 17 using `get_eda_result`; it did not execute `run_eda_analysis` again. No Qwen3 4B specialist, 8B evidence review, or 0.6B presentation call completed. Because the workflow was terminal and had no resumable `waiting_for` state, no retry was attempted. This is **NOT** a completed four-model workflow; regional and changed-objective follow-ups remain untested. See [Integrated live application acceptance](INTEGRATED_LIVE_APPLICATION_ACCEPTANCE.md) for request, timing, and persistence evidence.

## 2026-12-21 Orchestrator timeout investigation

The first Qwen3 8B planning call deliberately selected retrieval of persisted EDA result 17. The subsequent graph transition replanned after verified evidence became available; it was not an accidental duplicate. That replan had 6,009 input tokens and was cancelled after 78 generated tokens. It did not reach a 4B interpretation, 8B evidence review, or 0.6B presentation call, and no new EDA execution or result was created.

The planner now receives a compact projection of successful EDA retrievals only when their provenance is verified and their dataset/file scope matches. The persisted result remains unchanged. Unit/regression coverage passed in the request-workflow and model-router suites (105 tests, 17 subtests), including objective/scope/findings preservation, omission of bulky histogram/frequency data, and non-compaction of unverified results. This controlled coverage is not a live Ollama performance test. The browser-initiated four-role success gate remains **FAILED/NOT MET**; see [Orchestrator reliability evidence](ORCHESTRATOR_RELIABILITY_EVIDENCE.md).

## 2026-12-21 Post-compaction Phase 1 verification

Read-only prompt reconstruction measured 19,738 characters before and 18,848 after compaction, a 4.5% reduction; no post-change token count or live 8B inference was collected. The timeout lifecycle is now explained by the distinction between per-phase HTTPX timeouts, the 390-second provider-attempt budget, failure-time model release, and router telemetry covering the full lifecycle. The precise historical cleanup duration remains unavailable.

Controlled tests passed for timeout propagation/no retry, preservation of verified EDA evidence, replay without duplicate model or engine work, and admission of a distinct Everyday Chat fixture request after the partial result. The disposable PostgreSQL suite passed 27 tests. The follow-up response used a fixture stub; this verification used no live inference or browser and did not complete any missing 4B/8B/0.6B role. The four-model workflow and Draft 1 acceptance remain **INCOMPLETE**.
