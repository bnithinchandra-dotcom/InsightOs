# End-to-end recovery evidence — 2026-12-17

## Result

The central orchestration/recovery milestone has positive real application
evidence for analytics recovery, same-workflow clarification, approval/rejection,
post-approval execution recovery, completed response replay and Everyday isolation.
This is **not** all-Draft-1, browser, full Compose or packaging acceptance.
Local model latency remains a material operational limitation.

## Immutable real-run receipts

| Receipt | Verified checks | Timing |
|---|---|---|
| [Clarification recovery](durable_recovery_evidence/20261217T144232Z.json) | 11 passed, 0 failed: real clarification question; restart; answer on same workflow; actual EDA; execution-boundary restart; completion; 1.7B chat; approval/rejection/replay | Clarification scenario 349.692 s, including two restarts and the full specialist workflow |
| [Direct analytics recovery](durable_recovery_evidence/20261217T145012Z.json) | 10 passed, 0 failed: actual engine persistence; restart; final response; completed replay; isolated Everyday Chat; approval/rejection/replay | Analytics scenario 259.453 s including restart; Everyday group 15.567 s |
| [Dashboard preservation](durable_recovery_evidence/20261217T145803Z.json) | 3 passed, 0 failed: health, real normalization, actual saved dashboard/quota/replay | Dashboard check 1.666 s |
| [Read-only database summary](durable_recovery_evidence/20261217T145903Z_summary.json) | Authoritative execution/result/checkpoint identities and all earlier failed/successful receipts | No inference or database mutation |

Group timings include their nested restart steps; do not add nested durations
again. The probe uses actual HTTP authentication, fresh disposable accounts,
PostgreSQL, genuine upload/normalization of the existing integration CSV fixture,
installed Ollama tags and real deterministic engines. No model/engine callback
is mocked in these receipts. The fixture source has three rows and two columns;
this is a small real ingestion case, not broad dataset/performance acceptance.

### Scenario A / D: persisted execution, restart, same result

- Workflow: `d4c4100bac3486970136569b33e95c25`.
- Dataset/file: **20 / 28**.
- Engine task before **and** after restart:
  `f807c643abd245b2a1ec96bca71364a0`.
- Stable task key:
  `engine:c03ddc451a678afe464ef1d81471313e6c7acd81d8e183c9`.
- Authoritative persisted EDA analysis: **4**, status `Completed`.
- Final assistant message: **182**, the same message identity as the paused
  request's progress record; recovery updated it rather than appending a second
  final answer.

The initial request stopped at a verification-only static graph boundary after
the real engine task committed, before evidence/interpretation/presentation and
final response persistence. The backend container was restarted, reached healthy
startup, and the original workflow recovered through the actual recovery API.
The remaining specialist stages completed. Replaying both the request and the
completed recovery returned the same assistant ID. The receipt compares engine
IDs before/after, not merely response text.

Persisted plan telemetry records **qwen3:8b** (`stop`, approximately 87.141 s for
that planning invocation). Specialist execution artifacts record
**qwen3:4b-instruct** for source/analytics/interpretation and **qwen3:0.6b** for
presentation. The validated-plan artifact retains the original plan telemetry;
that duplicate provenance is not a second model invocation.

### Scenario B: clarification retained across restart

- Workflow before question, after answer and after completion:
  `d03e7af55b827732cd25085673ebdd60`.
- The initial ambiguous question was “What is driving the change?”. 8B returned
  a real clarification question; the API returned waiting-for-clarification.
- After backend restart, the user supplied an explicit univariate EDA request.
  The same central graph thread resumed; no linked replacement workflow was used.
- Dataset/file: **18 / 25**. Engine task:
  `52d2990e60064f16b5ab19906cccf8b7`. Authoritative EDA analysis: **3**.
- A second restart at the engine-result boundary completed the remaining stages.
  Final assistant message: **160**.
- Receipt records **15 central checkpoints** and **10 specialist checkpoints**
  for this workflow's two stable thread identities.

The original objective, admitted message reference, clarification message IDs and
submission ledger are retained. This is real application recovery, unlike the
separate fixture tests that only exercise saver serialization.

### Scenario C: approval, execution recovery and rejection

The direct-run receipt includes:

- Approved workflow `68f4a781f55c3a03ed76289e07a57f40`.
- Before approval: backend plan `Requested`, no cleaned file.
- Backend restarted while waiting. Approval resumed the same workflow with the
  exact plan fingerprint. The actual duplicate-removal operation completed.
- Backend restarted again at the approved-execution boundary before graph final
  validation/response finalization. Recovery reused the result.
- Preprocessing execution **14**; cleaned file **29**, from source **28**.
  Duplicate approval returned the same workflow and assistant message; no second
  cleaned file was registered.
- Rejected workflow `3cd697e70d810f7633511950ed371bf0`, preprocessing plan **15**:
  status `Failed`, `approval_rejected`, no result summary/cleaned file. Workflow
  status is `cancelled`. No protected execution ran.
- Invalid fingerprint was rejected with 409 before continuation admission.
  Anonymous recovery was 401; a different authenticated account's recovery and
  approval attempts were 404.

Expiry and changed-source rejection are verified by the existing backend
preprocessing tests and new interrupt fixtures, **not** a new real 30-minute
expiry experiment. No runtime fixture edits checkpoint or database state to
manufacture expiry/recovery.

### Everyday Chat and dashboard preservation

The positive runs submit general explanations, programming, contextual follow-up
and an ambiguous ordinary follow-up. Telemetry is **qwen3:1.7b / everyday_chat**,
and there are no engine or specialist tasks. Replay reuses the assistant ID.
Existing provider failure/lifecycle tests remain enabled; no model fallback was
introduced.

Saved dashboard `6b21fbb6f26f2c888fe9efb8398a7d05` was produced from the actual
normalized fixture and saved with a succeeded quota reservation. Duplicate
submission and completed recovery reused it. This proves the existing dashboard
feature was preserved through the new controller. Optional dashboard presentation
configuration is recorded in the result; it is not additional proof that 0.6B ran
when that planner is disabled.

## Automated verification

| Run | Actual result |
|---|---|
| Earlier compatibility/API/everyday suites | 93 passed, 9 subtests, 10.57 s |
| Initial durable state + PostgreSQL tests | 17 passed, 3.68 s |
| Expanded controller/PostgreSQL/scheduler tests | 44 passed, 11.01 s |
| Cleaning/expiry/preprocessing plus controller tests | 73 passed, 5 subtests, 13.80 s |
| Intermediate broad run | 315 passed, 1 skipped, 85 subtests, 67.98 s |
| Broad run during concurrent inference | 401 passed, **1 failed**, 1 skipped, 90 subtests, 140.65 s |
| Isolated cancellation failure rerun plus dashboard/controller checks | 27 passed, 5.84 s |
| Final full relevant matrix, inference idle | **407 passed, 1 skipped, 90 subtests, 47.88 s** |
| Final focused checkpoint identity hardening | **25 passed**, 4.72 s |
| Last controller/legacy checkpoint-refusal checks | **39 passed**, 4.71 s |
| Frontend conversation tests | **22 passed**, 15.17 s; includes transport failure/remount retry identity |
| Frontend production build / lint | passed; Vite 262 modules, 747 ms; lint exit 0, four existing warnings |

The skipped test is the existing opt-in live Ollama probe, not a passing
integration test. The separate HTTP receipts above provide their own evidence.
The transient stream failure found no persisted workflow during repeated direct
cancellation. It passed unchanged assertions in isolation and in the final full
matrix with inference idle; no streaming code/test assertions were weakened.
Final compilation and scoped whitespace checks are in the command reference.

Fixture tests explicitly cover unknown/non-JSON restored state, cross-thread
identity, unregistered actions, backend clarification into approval, expiry,
fingerprint mismatch, rejection, concurrent advisory-lock exclusion, foreign
ownership, terminal replay, uncertain engine reservations, and a fault after
continuation admission but before `Command` consumption. Those fixture results
must not be substituted for the real HTTP restart scenarios above.

## Failures, provenance and limits

Earlier timestamped receipts remain intact. They include the initial admission
token-length/JSON persistence defects (fixed), contradictory model plans
(rejected before execution), provider timeouts, and the expected rejection of an
identical cleaning plan from a different conversation. Later cases use distinct
sources/conversations according to the unchanged approval contract.

The compact planning envelopes and one bounded graph repair helped obtain the
successful runs; they do **not** establish reliable low latency. Earlier provider
timeouts remain real failed attempts. Model assignments and candidate labels were
not changed. Investigate hardware/runtime performance before release.

The test boundary proves post-execution/pre-final-response recovery. Arbitrary
mid-engine hard termination is not claimed safe to rerun: a still-running
non-idempotent reservation is blocked for reconciliation, verified with PostgreSQL
fixtures. There is no automatic retry of uncertain protected work.

An early rerun of the older `verify_http_approval.py` unintentionally overwrote
`runtime_verification/http_approval.json`; its historical positive raw receipt
was not recovered or reconstructed. The older report's IDs remain historical
statements. All positive current acceptance evidence is in the separate immutable
timestamped files linked above; the overwritten file is not used as proof.

No browser, full Compose, streaming, new cancellation UI, Windows packaging,
clean-machine installation, backup/restore or complete Draft 1 acceptance is
claimed. Existing user/training source changes were retained; no training,
download, model replacement or model deletion operation was performed.
