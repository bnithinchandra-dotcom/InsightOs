# Application readiness report

InsightOS passes current offline regression and builds with the existing workspace asset. Shared or production deployment is blocked by identity and legacy authorization gaps, a clean-clone asset dependency, and pending live integration and recovery acceptance.

## Verification commands

Run from the acceptance checkout unless a frontend directory is specified. Backend commands used `../InsightOs-acceptance-env/Scripts/python.exe` for Python. Live database integration flags were cleared.

| Command | Result |
|---|---|
| `python -m pytest backend/tests/test_qwen3_live_benchmark.py backend/tests/test_agent_model_router.py backend/tests/test_agent_model_lifecycle.py -q -p no:cacheprovider` | 56 passed, 19 subtests passed, 17 warnings |
| `python -m pytest backend/tests -q -rs` | 1,116 passed, 4 skipped, 637 subtests passed, 2,284 warnings |
| `python -m pip check` | No broken requirements |
| `python -m compileall -q backend/app backend/tests` | Exit 0 |
| `python -m alembic heads` | One head, `d4b8e3f21a67` |
| `$env:PYTHONPATH = 'backend'; python -m alembic upgrade head --sql` | Generated offline SQL for all 13 revisions, exit 0. Root invocation without the import path initially failed. |
| `npm.cmd test -- --run` in frontend | 12 files, 84 tests passed |
| `npm.cmd run build` in frontend | Vite 8.3.4, 43 modules, exit 0, main JS 404.84 kB or 115.80 kB gzip |
| `npm.cmd run lint` in frontend | Exit 0, two warnings in ConversationComposer and ConversationWorkspace |
| `python backend/scripts/benchmarks/qwen3_live_benchmark.py --telemetry-check` | Three local Windows diagnostic snapshots, no inference |

The first frontend runs failed with Windows subprocess `EPERM` and passed with local subprocess access. Initial backend attempts used the root virtual environment, which lacked LangChain, and the system Python under restricted temp access. The successful runs used the existing acceptance environment with normal temp access. Deprecations came from LangSmith, Pydantic and SQLAlchemy paths. There is no configured TypeScript check in this JavaScript/JSX frontend. The production build used the existing untracked `frontend/src/sales-dashboard-data.json`. Review and track an authorized reproducible asset before release.

## Feature and milestone status

| Status | Scope |
|---|---|
| Completed and verified offline | M8 regression, frontend lint and production build, migration graph and SQL generation, and M3 metric validation, percentile policy and telemetry output. Backend tests exercise startup import, ingestion, persistence behavior with fixtures, EDA, analytics, execution history, error handling and workflow contracts. |
| Implemented, live verification pending | M1 immediate unload and lifecycle coordination, M2 bounded retry and failure classification, M6 serialized generation and wait deadlines, and application integration with PostgreSQL, MinIO, Redis and Ollama. |
| Partially completed | M4 prompt/routing audit and M5 streaming readiness design. M7 portable fixture parsing and local Windows diagnostic ran. Cross-device validation remains pending. Frontend workspace, upload, history, progress and errors have component coverage. Real desktop/mobile layout and integrated workflow acceptance remain pending. |
| Blocked | Live inference and performance are approval-gated. One PostgreSQL/MinIO test and three PostgreSQL checkpoint tests were skipped. Shared deployment requires authenticated request identity and uniform resource authorization. |
| Future implementation | Dataset-to-dashboard generation, genuine streaming and deployment-wide inference admission if multiple processes share Ollama. |

## Security and provenance

The owner checks in `backend/app/main.py` and `backend/app/agent/api.py` enforce project-derived ownership for many workspace resources and scope conversations and dashboard definitions. The selected identity comes from the database's sole local profile, and multiple profiles return a conflict. A profile is not an authenticated request principal. The legacy normalization, quality, EDA, preprocessing and dataset deletion paths include direct dataset lookups without consistent owner checks. Maintain deployment as a trusted local workspace until an identity boundary and common authorization guard cover every route. Validate workflow and artifact access as well as list and write operations before shared deployment. Upload checksums, derived artifact identities, and evidence-linked analyses provide provenance in the covered flows. Cross-service integrity and cross-user isolation still require staging acceptance.

## Manual acceptance checklist

All steps below are pending. Use a disposable environment, synthetic data and a dedicated scratch database. Capture case results, error codes, workflow IDs and checksums without recording credentials.

1. Start the isolated stack and Vite using the documented setup. Apply migrations only to the approved scratch database. Verify backend, DB, Redis and storage health.
2. Create a local workspace profile and project. Mark authenticated sign-in and two-principal testing blocked until request identity exists.
3. Upload a CSV with `region,revenue` rows `North,10`, `North,20` and `South,15`.
4. Reload My Data and verify that dataset and file remain visible, then verify checksum, size, row count, and that an identical retry reuses the record.
5. Inspect file format, schema and metadata.
6. Open the persisted upload profile and verify row and null counts. Normalize the file as required for downstream analysis.
7. Run EDA and verify an applicable persisted summary with lineage. Review quality, empty and error states.
8. With explicit inference approval, ask the assistant for total revenue for the selected dataset.
9. Verify the result equals the deterministic total of 45 and check that the displayed evidence points to the correct dataset.
10. Ask how much came from North in the same conversation.
11. Verify the result equals 30 and survives thread reload with the proper dataset context.
12. Ask for an unavailable measure, such as profit without expenses. Check that the interface explains the missing input.
13. Simulate provider unavailability in the isolated environment and verify truthful user-visible error and recorded workflow outcome.
14. After successful inference, capture `ollama ps` before and after and verify no model remains resident.
15. Open history and confirm completed and failed executions. Test interruption and recovery of an eligible workflow without duplicate deterministic tasks.
16. After identity is implemented, use two test users to confirm that the second cannot list, read, operate on, recover or delete the first user's resources. Test both UI and authenticated API behavior in staging.

Repeat the core frontend flow at desktop and narrow widths and record any layout issues. Approvals required are the screening command in the performance report, the full benchmark after screening, and a separate isolated service and database acceptance run if startup, temporary provider changes or migrations are needed.
