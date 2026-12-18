# Current milestone defect register — 2026-12-17

## Durable orchestration update

The table below supersedes the corresponding historical entries later in this file.

| ID | Current status | Evidence / remaining scope |
|---|---|---|
| CENTRAL-01 | Implemented, real recovery verified | Central planning/validation/action/result/interpretation/presentation transitions; no monolithic runtime callback in supported PostgreSQL HTTP path. |
| CENTRAL-03 | Implemented, database/HTTP verified | Persistent submission ledger, same-workflow continuation, advisory lock, replay and remount retry identity. |
| CENTRAL-06 | Clarification recovery verified; performance open | Real 8B question, backend restart, answer on same workflow and real EDA completion; earlier provider timeouts retained as failures. |
| CENTRAL-07 | Implemented, HTTP verified | Approval/rejection on original thread, invalid fingerprint and foreign owner rejection; restart while waiting and after approved execution. Expiry verified by fixtures/existing backend tests. |
| CENTRAL-08 | Real application recovery verified | Real engine task ID reused after backend restart, official PostgreSQL checkpoints restored, same assistant finalized. Arbitrary mid-engine uncertainty remains blocked for reconciliation. |
| CENTRAL-09 | Database decision retained | PostgreSQL required. SQLite remains non-durable development compatibility and rejects durable continuation fields. |
| CENTRAL-15 | Open performance risk | Positive real groups took 259.453 s (direct analytics) and 349.692 s (clarification plus analytics); intermittent provider timeouts occurred in earlier runs. No timeout increase/model reassignment used. |
| CENTRAL-16 | Fixed preservation regression | Automatic dashboard retained as quota/compute/presentation/save graph stages; actual dashboard save/quota/replay passed. |
| CENTRAL-17 | Verification integrity note | Early legacy probe rerun overwrote its prior raw HTTP approval JSON. Historical positive receipt not reconstructed; current evidence is timestamped separately. |

## Runtime reliability update — 2026-12-17

| ID | Status | Evidence / remaining scope |
|---|---|---|
| RUNTIME-01 | Implemented, not live verified | Request graph invocation timing is persisted and emitted in response metadata. Live P95 work remains. |
| RUNTIME-02 | Implemented, PostgreSQL verified | Uncertain non-idempotent engine reservations are marked blocked and cannot be replayed. One isolated real PostgreSQL test passed. |
| RUNTIME-03 | Verified with limitations | Missing-assistant retry was root-caused and fixed. The PostgreSQL regression passed and removed the nested row-lock deadlock. Multi-worker restart remains open. |
| RUNTIME-04 | Implemented, not live verified | Existing lifecycle protections remain; unsafe unload and active-generation switching rely on unit/integration evidence. |
| RUNTIME-05 | Not verified | No realistic medium/large dataset live E2E matrix was run. |
| RUNTIME-06 | Implemented, not fully verified | Hardware capability policy and resource endpoint exist. Live 15 GB/3 GB available profile and 289.8 MB backend RSS were measured. |
| RUNTIME-07 | Implemented, clean target blocked | PyInstaller sidecar and NSIS executable exist. Frozen `/health` passed. Signing, clean VM, upgrade and uninstall remain blocked. |
| RUNTIME-08 | Implemented, clean target not verified | Real NSIS executable and PyInstaller frozen sidecar were generated; frozen `/health` passed. Clean VM, upgrade, uninstall and model provisioning remain blocked. |
| RUNTIME-09 | Implemented, partially live verified | Production and proxy timeouts were increased by exactly 300 seconds/300,000 ms. Focused timeout/P90 tests and live model matrix pass; live over-original/deadline boundary tests remain. |
| RUNTIME-10 | Fixed, browser partially verified | Provider status now recognizes isolated Everyday Ollama configuration. Browser login, navigation and completed chat response passed; provider-status contradiction is covered by unit code. |
| RUNTIME-11 | Live P90 passed | 8B selected P90, 4B returned P90=4.6 without mean, 0.6B presented P90 only. Correlation, anomaly, missing-value and full dashboard live chains remain unverified. |
| UIUX-01 | Implemented, browser acceptance pending | Shared design system and major page redesign exist. Full frontend suite and build pass; browser screenshot, visual journey and automated accessibility checks are pending. |
| EDA-01 | Fixed | Published EDA release schema compatibility was implemented in the validator; no training data or manifest was changed. Two related tests now pass. |

Regression evidence: broader 407 passed, 1 skipped, 90 subtests; final changed
controller/compatibility checks 39 passed; frontend 22 passed. One transient
diagnostic cancellation failure passed unchanged assertions in isolated and idle
full reruns. Streaming, new cancellation UI, browser/full Compose and release
packaging remain separate work, not hidden acceptance claims.

## Previous milestone entries retained for history

This supplements the preserved historical
[phase 1 register](phase_1_audit/DEFECT_REGISTER.md). It does not close historical
defects merely because focused suites pass.

| ID | Status | Evidence / next requirement |
|---|---|---|
| CENTRAL-01 | Partially implemented | Final validation and terminal stages added; central graph still delegates planning/tool loop to opaque runtime callback. Extract resumable planning/actions without duplicating scheduler or provenance contracts. |
| CENTRAL-02 | Fixed, tested | Missing callback status no longer defaults to completed; final API outcome contract prevents Everyday tools/results. |
| CENTRAL-03 | Fixed within stated scope | Client request IDs, ownership/fingerprint binding, persisted replay and UI retry identity; real duplicate replay 0.045 s. Browser-refresh and incomplete-admission recovery remain open. |
| CENTRAL-04 | Fixed, runtime verified | HTTP storage used MinIO despite desktop initialization selecting filesystem. Shared selector now supports real ingestion/normalization on PostgreSQL plus filesystem storage. |
| CENTRAL-05 | Improved, tested | Scoped dataset questions and cleaning confirmations route away from 1.7B. Real data ambiguity now reaches data path but timed out. Natural-language routing coverage remains finite. |
| CENTRAL-06 | Open, live failure | Data ambiguity timed out after 361.811 s with 8B path; no successful real clarification continuation. Preserve failure status; investigate provider latency/timeout and bounded clarification planning. |
| CENTRAL-07 | Partial, runtime verified | Existing cleaning plan protection and duplicate confirmation work; request graph records approval wait. General 8B approval interrupts, rejection and same-workflow resume remain open. |
| CENTRAL-08 | Partial, real saver verified | Three PostgreSQL checkpoint subprocess tests pass; specialist/engine callbacks are fixtures. No actual application restart during real dataset workflow yet. |
| CENTRAL-09 | Open | Desktop SQLite cannot provide current PostgreSQL saver; durable acceptance explicitly requires PostgreSQL. No custom saver or disabled-checkpoint workaround added. |
| CENTRAL-10 | Open | Authenticated normal chat streaming/cancellation absent. Diagnostic event contract forbids text; implement constrained public content events and full admission/budget/finalization/disconnect lifecycle first. |
| CENTRAL-11 | External verification blocker | Browser tooling inventory has no apps/browsers. Authenticated browser acceptance, refresh, approval and cancellation cannot be verified here. |
| CENTRAL-12 | Deployment incomplete | Compose schema, migration init and required checkpoints added; full Compose stack/frontend service/volumes/restart workflow not verified. |
| CENTRAL-13 | Native environment blocker | Uvicorn unavailable in native venv despite requirements entry. Cached container worked. Install from pinned application requirements in a supported environment and rerun native startup. |
| CENTRAL-14 | Environment limitation resolved for tests | Sandboxed temp writes caused 13 normalization/quality failures; outside-sandbox final suite passed unchanged assertions. |
| CENTRAL-15 | Performance concern | Small real dataset specialist workflow took 189.021 s; no throughput/concurrency acceptance. Model semaphore is process-local; overlapping live probes are invalid positive evidence. |

The final automated result is 298 passed, 1 skipped, 85 subtests. None of the open
entries is waived by that result. Training datasets, model files/tags and prior
acceptance registers were not modified by this work.
