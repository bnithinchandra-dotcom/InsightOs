# Draft 1 completion roadmap — current milestone

## Durable orchestration milestone update

Central planning/tool progression, serializable validated reference state,
PostgreSQL request checkpoints, same-workflow clarification/approval/rejection,
execution reconciliation and completed response replay are implemented. Real
authenticated analytics/clarification/approval restart scenarios passed. Existing
automatic dashboard functionality also passed real persistence/quota/replay.
See `END_TO_END_RECOVERY_EVIDENCE.md` for actual identities, timings and failures.

Next gates are operational model latency/reliability (earlier timeouts remain a
release risk), broader real dataset coverage and an operation-specific manual
reconciliation path for uncertain mid-engine completion. Current recovery safely
blocks that uncertainty rather than retrying it.

Streaming, new cancellation UI, authenticated browser acceptance, complete Compose
deployment, Windows packaging, clean second-laptop installation and backup/restore
remain separate acceptance requirements. **Draft 1 is not complete.**

## Runtime reliability milestone update — 2026-12-17

The runtime-reliability implementation pass added request invocation timing metadata
and hardened uncertain non-idempotent engine reservations. A running deterministic
engine reservation is now marked `blocked/outcome_uncertain`; recovery cannot replay it.
A same-request retry with a missing assistant response re-enters the original workflow
instead of treating stale assistant identity as a replayable final response.

Status by workstream:

- Runtime performance: `IMPLEMENTED — NOT VERIFIED`
- Execution reconciliation: `IMPLEMENTED — NOT VERIFIED`
- Concurrency/recovery: `VERIFIED WITH LIMITATIONS`
- Resource lifecycle: `IMPLEMENTED — NOT VERIFIED`
- Realistic dataset E2E: `NOT VERIFIED`
- RAM optimization: `IMPLEMENTED — NOT VERIFIED`
- Windows installation/uninstallation: `BLOCKED`

## Eight-workstream final pass — 2026-12-17

- Runtime performance: `IMPLEMENTED — NOT VERIFIED`
- Execution reconciliation: `IMPLEMENTED — NOT VERIFIED`
- Concurrency/recovery: `VERIFIED WITH LIMITATIONS`
- Resource lifecycle: `IMPLEMENTED — NOT VERIFIED`
- Dataset E2E: `NOT VERIFIED`
- RAM optimization: `IMPLEMENTED — NOT VERIFIED`
- Windows installation: `IMPLEMENTED — NOT VERIFIED`
- UI/UX redesign: `IMPLEMENTED — NOT VERIFIED`

Final backend suite: 1388 passed, 12 skipped, 764 subtests.
Final frontend suite: 139 passed serially.
PostgreSQL request/recovery suite: 42 passed.
A real NSIS installer executable was generated and the frozen sidecar passed `/health`,
but clean-machine installation and uninstall acceptance remain untested.

Final classification: **INCOMPLETE**.

## Timeout and model correction — 2026-12-18

- Timeout values across application, proxy, browser, database, worker and deployment
  configuration were increased exactly by 300 seconds or 300,000 milliseconds.
- The before/after register is in `runtime_reliability/TIMEOUT_BEFORE_AFTER.csv`.
- 1.7B, 8B, 4B and 0.6B direct live checks passed their bounded role checks.
- P90-only live 4B output excluded mean.
- Authenticated ASGI chat/replay passed against PostgreSQL and Ollama.
- Browser login, navigation and completed chat passed in the integrated browser.
- Final backend: 1392 passed, 12 skipped, 764 subtests.
- Final frontend: 139 passed serially.
- Draft 1 remains INCOMPLETE because clean-machine, realistic dataset, complete
  browser E2E, P95 and full lifecycle acceptance remain unverified.

Seven-workstream continuation evidence includes native HTTP health/database/resource
checks, PostgreSQL recovery tests, live model role checks, 144 dataset engine tests,
real memory profile detection and a successful PyInstaller sidecar build. Clean Windows,
NSIS `.exe`, upgrade/uninstall and full model provisioning remain blocked or unverified.

See `runtime_reliability/` for the baseline, implementation evidence and limitations.
No live P95, realistic dataset or full Compose pass is inferred from unit tests.

## Previous milestone roadmap retained for history

Historical [phase 1 roadmap](phase_1_audit/DRAFT_1_COMPLETION_ROADMAP.md) is retained.

1. **Completed bounded work:** request final validation/terminal stages, admitted
   identifier propagation, client submission replay, scoped data routing, shared
   storage selection, Compose migration dependency and required checkpointing.
   Final focused/broader regression result: 298 passed, 1 skipped, 85 subtests.
2. **Runtime evidence obtained:** real authenticated 1.7B chat/context/timeout and
   duplicate replay; real ingestion/normalization/8B–4B–0.6B EDA workflow; real HTTP
   cleaning preview/approval/duplicate confirmation; PostgreSQL saver subprocess
   restart tests with fixture specialists.
3. **Next implementation gate:** make central planning, tool-action gating,
   evidence validation and specialist handoffs resumable stages; retain existing
   scheduler identities. Replace ephemeral callback outcome state with bounded
   persisted references before enabling request checkpointing.
4. **Clarification/approval gate:** resolve the observed 361.811-second ambiguity
   timeout; prove owned continuation, rejection, expired approval and same-workflow
   restart/resume without duplicate tools. Existing linked clarification turns and
   cleaning confirmation are partial coverage only.
5. **Durability gate:** supported PostgreSQL configuration for application and
   saver, backend restart during a real dataset workflow, completed-workflow
   non-reexecution and ownership/source checks. Explicitly resolve desktop SQLite
   product support rather than weakening required checkpointing.
6. **Frontend/stream gate:** add safe normal-chat public content events and budget
   settlement/finalization/cancellation; preserve buffered chat until then. Restore
   active workflow after refresh and persist retry identity across reloads. Run
   actual authenticated browser cases when a browser surface is available.
7. **Deployment gate:** install native requirements (Uvicorn missing here), complete
   frontend Compose provisioning, run complete isolated stack and real workflow,
   exercise storage/Redis/worker connectivity, persistent volumes and shutdown.
8. **Separate release gates:** Windows packaging, clean second-laptop installation,
   backup/restore and release acceptance. These remain outside this milestone's
   completed evidence and must never be inferred from local test results.

Current outcome: **milestone incomplete; Draft 1 not complete**. See
[defect register](DEFECT_REGISTER.md) and [runtime report](END_TO_END_VERIFICATION_REPORT.md).
