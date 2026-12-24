# Runtime verification — 2026-12-17

Historical milestone report. Current durable orchestration and recovery evidence
is in `END_TO_END_RECOVERY_EVIDENCE.md`. Its timestamped receipts supersede the
earlier dispatcher acceptance blockers. The old `http_approval.json` positive raw
receipt was overwritten by an early later-stage probe rerun; it is not current
positive evidence. The loss is documented in the new evidence report.

**Milestone not accepted.** Implementation status is separate in
[the implementation report](CENTRAL_LANGGRAPH_IMPLEMENTATION_REPORT.md).
Exact commands are in [VERIFICATION_COMMANDS.md](VERIFICATION_COMMANDS.md).

## Automated checks

| Check | Actual result |
|---|---|
| Fresh pre-edit graph/everyday baseline | 69 passed, 4 skipped, 26.61 s |
| Initial graph/API/everyday implementation check | 71 passed, 9 subtests passed, 35.74 s |
| New terminal validation tests, first run | 10 passed, 8.75 s |
| Live PostgreSQL saver/process restart suite | 3 passed, 19.48 s |
| Final relevant backend suites | **298 passed, 1 skipped, 85 subtests passed, 111.32 s** |
| Frontend conversation tests | **21 passed**, final run 6.36 s |
| Frontend production build | passed, 262 modules, Vite build 1.23 s |
| Frontend lint | exit 0, 4 warnings |
| Python compilation/scoped diff check | passed before final documentation; final check repeated |
| Compose syntax | `docker compose config --quiet`, exit 0 |
| Cached backend image migration command | exit 0, PostgreSQL Alembic head |

The remaining skip is the opt-in live Ollama probe in
`test_langgraph_orchestrator.py`; it is not integration success. The separate
live API run below establishes its own, narrower evidence.

Two sandboxed broader runs failed normalization/quality tests with
`PermissionError`: first **13 failed, 275 passed, 1 skipped, 85 subtests**;
after adding routing cases **13 failed, 283 passed, 1 skipped, 85 subtests**.
Moving temp inside the workspace did not fix this. Outside-sandbox reruns passed
without weakening assertions (first 296 passed, then final 298 passed).
Vite initially failed with spawn EPERM; unrestricted tests/build passed.
Two temporary test regressions (an incorrectly invoked auth test helper and an
outdated exact payload assertion) were corrected and are covered by the final run.

## Real authenticated API and installed models

[Raw evidence](runtime_verification/authenticated_api.json) uses real ASGI routes,
real account/session transport, fresh PostgreSQL migrations, filesystem object
storage and installed Ollama tags. It does not mock models or analytics engines.
It is not browser or complete Compose proof. Of 18 recorded steps, **17 passed,
1 failed**. A step-level PASS is scoped to its recorded assertion, not the entire
milestone.

| Case | Result / timing |
|---|---|
| General explanation | completed, 1.7B, no tasks, 6.308 s |
| Duplicate explanation | same persisted response, 0.045 s |
| Programming | completed, 1.7B, no tasks, 3.145 s |
| Follow-up context | completed, 1.7B, no tasks, 0.975 s |
| Everyday ambiguous follow-up | completed, 1.7B, no tasks, 2.428 s |
| Ingestion / normalization | real uploaded existing CSV fixture, 0.151 / 0.229 s |
| Dataset EDA workflow | completed, 189.021 s |
| Data ambiguity: “What is driving the change?” | **failed**, provider timeout, 361.811 s |
| Forced Everyday timeout | expected provider_timeout; persisted failed workflow, 0.415 s |

Successful dataset workflow: **`2ec095f5c4e806345f58a94d7fc009ff`**.
Telemetry records `orchestrator/qwen3:8b`, `data_intelligence/qwen3:4b-instruct`,
two `analytics_modelling/qwen3:4b-instruct` stages and
`insights_visualization/qwen3:0.6b`. Five persisted tasks are completed:

- `64643a62afcb4081bd35e8f7928dde44`
- `063036fce2ec431bba1811cc4f1fd9d0`
- `9c7908c889d749c0b7cea11c56d580f5`
- `e1bdaf5c5fa24637b1fbdfdb0d04f95f`
- `fdf964e00b1a4dba8231d9f076f4e608`

Structured evidence includes successful data intelligence, analytics decision,
`run_eda_analysis`, orchestration trace and presentation. Full result references,
provenance and validation payloads are retained in the JSON. This proves this
specific fixture workflow, not arbitrary dataset coverage or all chart types.
The persisted engine reference is result **1**, dataset/file **5/5**, source
fingerprint `2d4bd23b1fe78b20dfe7db98b5a270ca429b281a9402d8d909727df136e8712b`.
The trace's verification stage is completed. All five model telemetry records
have finish_reason `stop` and no failure_reason. The planning trace describes
dispatch of an explicitly requested registered operation; it does not establish
general autonomous planning acceptance.

Earlier overlapping diagnostic processes caused model-release conflicts; those
attempts are invalid positive evidence. The final sequential run above is the
one cited. The successful data run predates the last small greeting/approval
metadata edits; subsequent automated tests cover those edits, and real HTTP
approval below exercises the final backend. No second 189-second data run is
claimed on the exact final source.

## Real HTTP approval

[HTTP evidence](runtime_verification/http_approval.json): **7 recorded checks
passed** against the actual containerized backend. The supported explicit
duplicate-removal plan remained `Requested` with no cleaned file before approval;
metadata reported `waiting_for_approval`. Confirmation created cleaned file **8**
from source file **7**, execution **1**. Duplicate approval returned workflow
`cc4bbf7602cedb209505e577e4f98ed8` and the same assistant message **72**.
No provider/engine mocks were used. Rejection and restart during approval remain
unverified. An earlier generic cleaning request correctly required a named
transformation, rather than producing a plan.

## Recovery, browser and deployment limits

PostgreSQL saver tests demonstrate checkpoint persistence across child-process
restarts, including a fixture specialist recovery that rejects engine replay.
They do not prove backend restart during the real dataset operation.

An isolated backend from `insightos2-backend:latest` reached healthy startup;
its actual `/health` returned healthy and native Vite on port 5175 returned HTTP
200. Backend restart logs show orderly shutdown and fresh startup. These do not
establish active-workflow graceful shutdown. Browser automation returned
`No browser is available`; inventory was `{apps: [], browsers: []}`. No browser
workflow, upload, refresh or cancellation acceptance is claimed.

Current Compose had no running services. Syntax and migrations validate, but full
Compose startup/storage/Redis/worker/volume/restart integration is unverified.
Native Uvicorn is missing despite being declared in requirements. Cached-container
startup supplies a verification fallback, not a repaired native installation.

Normal-chat streaming/cancellation remains unimplemented. Central request
durability, real clarification completion, approval rejection, browser refresh
recovery and full Compose deployment remain blockers. Windows packaging,
second-laptop installation, backup/restore and release acceptance are separate.
