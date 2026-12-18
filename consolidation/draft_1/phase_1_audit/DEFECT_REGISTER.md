# Prioritized defect register

Audit date: 2026-12-16. Current checkout; audit only.

## D1-001 — P0 — Bootstrap

Fresh desktop SQLite migrations fail.

- Root Cause: {"certainty": "CONFIRMED", "detail": "e83c9a7f42d1 unconditionally emits ALTER COLUMN TYPE, unsupported by SQLite."}
- Reproduction Evidence: ISOLATED_JOURNEYS.json; logs/isolated_asgi_journeys.stderr.txt; backend/app/migrations/versions/e83c9a7f42d1_expand_stream_finalization_error_code.py
- Impact: Fresh local database cannot reach migration head.
- Dependencies: Supported runtime decision
- Recommended Correction: Choose supported DB and make complete migration chain compatible, or provision PostgreSQL.
- Verification Required: Empty DB through head, restart twice, upgrade an existing installation.

## D1-002 — P0 — Dataset workflow

Real desktop upload returns HTTP503.

- Root Cause: {"certainty": "CONFIRMED", "detail": "main._try_acquire_upload_lock explicitly rejects non-PostgreSQL databases."}
- Reproduction Evidence: ISOLATED_METADATA_JOURNEYS.json: upload_parse_profile; backend/app/main.py:_try_acquire_upload_lock
- Impact: Core upload and dependent analysis unusable in SQLite mode.
- Dependencies: D1-001
- Recommended Correction: Provision PostgreSQL or implement equivalent verified concurrency control for chosen DB.
- Verification Required: Concurrent real uploads, idempotent retry, normalize, quality and EDA without lock mocks.

## D1-003 — P1 — Graph persistence

Desktop SQLite cannot supply existing durable graph saver.

- Root Cause: {"certainty": "CONFIRMED", "detail": "checkpointer.initialize_postgres_checkpoint_saver supports PostgreSQL only; optional mode disables saver and required mode rejects SQLite."}
- Reproduction Evidence: backend/app/agent/checkpointer.py; configured checkpoint-required=true
- Impact: No accepted desktop graph restart recovery.
- Dependencies: Supported runtime decision
- Recommended Correction: Align DB and durable saver; verify lifecycle.
- Verification Required: Interrupt real graph, restart and resume exactly once.

## D1-004 — P1 — LangGraph integration

Request-level graph is not integrated.

- Root Cause: {"certainty": "CONFIRMED", "detail": "build_request_orchestration_graph is a scaffold; runtime uses specialist graph inside a Python outer turn loop."}
- Reproduction Evidence: backend/app/agent/langgraph_orchestrator.py:build_request_orchestration_graph; runtime.py:_execute_agent_request_impl
- Impact: Required graph ownership of whole request lifecycle is incomplete.
- Dependencies: D1-003
- Recommended Correction: Integrate request graph with persisted state, retaining model roles and validators.
- Verification Required: Trace general chat, clarification, cleaning approval, failure and resumed handoff through graph.

## D1-005 — P1 — Native configuration

Native launcher configuration differs from Compose.

- Root Cause: {"certainty": "CONFIRMED", "detail": "local_runner does not load .env; configured host.docker.internal Ollama URL was unreachable natively."}
- Reproduction Evidence: ENVIRONMENT_PROBE.json; DEPENDENCY_AND_MODEL_CONFIG_AUDIT.json; backend/app/local_runner.py
- Impact: Clean native process lacks validated provider/session configuration.
- Dependencies: Supported runtime decision
- Recommended Correction: Provide explicit native configuration, secret provisioning and endpoint diagnostics.
- Verification Required: Start from clean account without inherited environment and verify model/session restart. No model tag changes.

## D1-006 — P1 — Dependencies

Current environment cannot import local launcher.

- Root Cause: {"certainty": "CONFIRMED", "detail": "Declared uvicorn is absent from current .venv."}
- Reproduction Evidence: logs/isolated_journeys.stderr.txt; DEPENDENCY_AND_MODEL_CONFIG_AUDIT.json
- Impact: Actual HTTP startup BLOCKED independently of migration failure.
- Dependencies: Supported runtime decision
- Recommended Correction: Provision reproducible dependencies and preflight checks.
- Verification Required: Fresh installation, launcher import, loopback health and clean shutdown.

## D1-007 — P1 — AI operation

Complete three-model application workflow has no passing evidence.

- Root Cause: {"certainty": "CONFIRMED blocker; memory/contention contribution SUSPECTED", "detail": "Tags exist, but configured native endpoint fails; bounded 8B runtime and 4B router diagnostics timed out. 0.6B READY response alone is insufficient."}
- Reproduction Evidence: MODEL_DIAGNOSTIC.json; ENVIRONMENT_PROBE.json
- Impact: General answer quality, evidence interpretation and live handoff latency not accepted.
- Dependencies: D1-002 through D1-005
- Recommended Correction: Resolve supported configuration/resource operation; run complete existing-model scenarios.
- Verification Required: 8B decision, deterministic execution, 4B evidence interpretation and 0.6B validated rendered plan with latency.

## D1-008 — P1 — Release verification

No passing browser-to-storage-to-model journey.

- Root Cause: {"certainty": "CONFIRMED", "detail": "Fresh bootstrap and upload fail; dedicated stack/browser E2E not run."}
- Reproduction Evidence: ISOLATED_JOURNEYS.json; ISOLATED_METADATA_JOURNEYS.json
- Impact: Unit/component passes cannot establish Draft 1 acceptance.
- Dependencies: D1-001 through D1-007
- Recommended Correction: Establish isolated supported-stack browser release gate.
- Verification Required: Journeys A-G including auth, upload, EDA, analytics, dashboard, reload and recovery.

## D1-009 — P2 — Distribution

Windows installer/automatic bootstrap missing.

- Root Cause: {"certainty": "CONFIRMED", "detail": "No implemented installer/Tauri/Electron shell in active inventory; local_runner is a developer entry point."}
- Reproduction Evidence: SOURCE_INVENTORY.json; frontend/package.json; backend/app/local_runner.py
- Impact: Second-laptop installation cannot be claimed.
- Dependencies: Supported runtime decision
- Recommended Correction: Package supported services, launcher, per-user data/secrets, health checks, update/rollback and backup.
- Verification Required: Install, run, update and uninstall on clean second Windows laptop.

## D1-010 — P2 — Background execution

Worker is not a durable job consumer.

- Root Cause: {"certainty": "CONFIRMED", "detail": "worker/app/main.py is a Redis connectivity/lifecycle loop."}
- Reproduction Evidence: worker/app/main.py
- Impact: No independent background completion guarantee.
- Dependencies: Workflow lifecycle contract
- Recommended Correction: Define durable execution ownership and implement worker if required.
- Verification Required: Stop API during accepted job and verify documented resume/cancel exactly once.

## D1-011 — P2 — Reliability

Crash/storage reconciliation remains unverified.

- Root Cause: {"certainty": "SUSPECTED risk; no reproduced loss", "detail": "DB and object writes are separate boundaries; atomic individual file replacement does not establish whole-operation atomicity."}
- Reproduction Evidence: backend/app/storage.py; main.py upload cleanup; workflow_execution.py
- Impact: Possible orphan/partial work; no data-loss incident demonstrated.
- Dependencies: Persistence architecture
- Recommended Correction: Define reconciliation/backup boundaries and isolated fault injection.
- Verification Required: Fail each write boundary; restart, reconcile and restore backup.

## D1-012 — P2 — Documentation

README contains stale architecture/security limitations.

- Root Cause: {"certainty": "CONFIRMED", "detail": "Persisted auth/ownership and cleaning APIs exist despite older README statements."}
- Reproduction Evidence: README.md versus auth.py, authorization.py and main.py cleaning routes
- Impact: Setup and security assumptions unreliable.
- Dependencies: Accepted runtime
- Recommended Correction: Rewrite supported current behavior and distinguish proposals/history.
- Verification Required: Follow setup on clean machine and cross-check feature matrix.

## D1-013 — P3 — Frontend lint

Four lint warnings remain.

- Root Cause: {"certainty": "CONFIRMED", "detail": "Regex control characters, unnecessary escape, memoization dependency mismatch, synchronous effect setState."}
- Reproduction Evidence: logs/frontend_lint.stdout.txt
- Impact: Maintainability/render efficiency concern; no reproduced functional failure.
- Dependencies: None
- Recommended Correction: Review warnings in implementation phase.
- Verification Required: Lint plus affected component/navigation tests.

## D1-014 — P1 — Streaming regression evidence

Native suite has repeated stream-test lifecycle/accounting assertions failing.

- Root Cause: {"certainty": "SUSPECTED underlying cause; assertion failures CONFIRMED", "detail": "Observed terminal error/stream_test_failed rather than expected completion/cancellation/provider codes; root exception not established."}
- Reproduction Evidence: logs/backend_native.stdout.txt; logs/backend_native.xml: StreamTestRouteTests (24 failing testcase entries, with additional subfailures)
- Impact: Cannot accept stream cancellation, settlement, lease cleanup or durable terminal behavior.
- Dependencies: D1-005/006
- Recommended Correction: Investigate a minimal isolated failing stream test; identify app defect versus outdated test fixtures; do not weaken assertions.
- Verification Required: Pass full streaming integration tests and actual supported-stack disconnect/restart/account-budget scenarios.

## D1-015 — P2 — Model residency contract

Native lifecycle tests disagree with observed unload behavior.

- Root Cause: {"certainty": "CONFIRMED policy/assertion mismatch; intended correction UNRESOLVED", "detail": "Current lifecycle retains final active model while tests expect all models immediately unloaded; benchmark test also expects keep_alive 300 but receives 0."}
- Reproduction Evidence: logs/backend_native.stdout.txt: test_agent_engine_tools, test_agent_model_lifecycle, test_qwen3_live_benchmark
- Impact: Model residency/resource and benchmark policy inconsistent; not grounds to change assigned tags.
- Dependencies: Resource policy
- Recommended Correction: Determine intended residency policy, then align implementation and tests with measured resource behavior.
- Verification Required: Lifecycle switching/unload/acknowledgement tests and existing-model peak memory/latency benchmark.

## D1-016 — P2 — Historical training test compatibility

Four training-readiness tests fail against current registry.

- Root Cause: {"certainty": "CONFIRMED", "detail": "Recorded EDA/tool schemas do not match registry; other historical readiness assertions also fail."}
- Reproduction Evidence: logs/backend_native.stdout.txt: Milestone4TrainingReadinessTests
- Impact: Repository regression baseline is not green; this does not authorize dataset or approval changes.
- Dependencies: Versioned schema review
- Recommended Correction: Classify historical fixture compatibility separately from current runtime; resolve only in authorized follow-up.
- Verification Required: Historical validation suite against explicitly versioned registry; preserve quarantine and approval rules.

Environment blockers and suspected risks are distinguished from reproduced application defects. Test assertion failures and harness limitations are additionally recorded in TEST_BASELINE.md. No corrections applied.
