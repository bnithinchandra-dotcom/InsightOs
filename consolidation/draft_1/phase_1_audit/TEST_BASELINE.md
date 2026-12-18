# Test baseline and limitations

Audit date: 2026-12-16. Current checkout; audit only.

Frontend: 138 tests in 19 files passed; production build passed; lint exit 0 with four warnings. Original configs were imported with audit-only cache/output overrides. No source assertion was weakened. Experimental runner-loader and restricted worker failures remain preserved.

Backend: see execution table below. Restricted runs encountered Windows temporary-directory ACL failures and a bounded rerun excluded only test_experiment_tracking.py to diagnose the stall; that subset is explicitly not the full suite. The native rerun restores the full suite, retains source write guards and uses an empty audit bytecode prefix so copied cache code filenames cannot confuse provenance. No product assertion is removed in the native run. Full-suite timeouts cannot be reported as passes.

Integration test guards require dedicated PostgreSQL/MinIO and LangGraph DSNs. Those environments were not provided; runner clears external integration DSNs and disables real-service integration rather than touching existing user data. Skips are reported, not treated as successes. Existing tests may generate disposable unit fixtures; no training datasets were generated.

Native full suite completed: **47 failed, 1285 passed, 5 skipped, 739 subtests passed**, with 3122 warnings. This is a failed baseline, not a green backend. The stdout summary includes subfailure accounting; the JUnit entries provide individual case details. Major failing groups: stream-test terminal/cancellation/accounting behavior; final-model residency/unload policy; benchmark keep-alive mismatch; historical training tool-schema readiness; and two storage tests selected under the audit desktop environment. D1-014/015/016 record these separately. Storage-neutral confirmation is an additional receipt and does not erase the original run.

| Execution | Exit/status | Duration seconds | Evidence |
|---|---|---|---|
| asgi_component_fixture | 0 / FINISHED | 6.66 | logs/asgi_component_fixture.stdout.txt |
| backend_bounded | 1 / FINISHED | 167.803 | logs/backend_bounded.stdout.txt |
| backend_native | 1 / FINISHED | 214.117 | logs/backend_native.stdout.txt |
| backend_trace | None / TIMEOUT | 180.034 | logs/backend_trace.stdout.txt |
| backend_unit | None / TIMEOUT | 1200.228 | logs/backend_unit.stdout.txt |
| frontend_build | 1 / FINISHED | 1.082 | logs/frontend_build.stdout.txt |
| frontend_build_native | 1 / FINISHED | 1.762 | logs/frontend_build_native.stdout.txt |
| frontend_build_unrestricted | 0 / FINISHED | 1.127 | logs/frontend_build_unrestricted.stdout.txt |
| frontend_lint | 0 / FINISHED | 0.263 | logs/frontend_lint.stdout.txt |
| frontend_unit | 1 / FINISHED | 1.35 | logs/frontend_unit.stdout.txt |
| frontend_unit_native | 1 / FINISHED | 11.21 | logs/frontend_unit_native.stdout.txt |
| frontend_unit_unrestricted | 0 / FINISHED | 27.211 | logs/frontend_unit_unrestricted.stdout.txt |
| isolated_asgi_journeys | 0 / FINISHED | 1.893 | logs/isolated_asgi_journeys.stdout.txt |
| isolated_journeys | 1 / FINISHED | 0.125 | logs/isolated_journeys.stdout.txt |
| model_diagnostic | 0 / FINISHED | 103.242 | logs/model_diagnostic.stdout.txt |
| storage_neutral | 0 / FINISHED | 25.789 | logs/storage_neutral.stdout.txt |

JUnit summaries (counts may include subtests; raw pytest summary is authoritative for its displayed test/subtest breakdown):

- logs\backend_bounded.xml: [{"name": "pytest", "errors": "52", "failures": "239", "skipped": "5", "tests": "2120", "time": "152.351", "timestamp": "2026-12-16T23:22:34.184135+05:30", "hostname": "NITHIN"}]
- logs\backend_native.xml: [{"name": "pytest", "errors": "0", "failures": "47", "skipped": "5", "tests": "2076", "time": "183.938", "timestamp": "2026-12-16T23:28:41.161445+05:30", "hostname": "NITHIN"}]
- logs\storage_neutral.xml: [{"name": "pytest", "errors": "0", "failures": "0", "skipped": "0", "tests": "2", "time": "8.475", "timestamp": "2026-12-16T23:34:24.197949+05:30", "hostname": "NITHIN"}]

All failed/error/skipped testcase names and failure details are in TEST_EXECUTION_RESULTS.json and raw logs. Restricted-run failure volume is not a defensible product defect count. Native assertion failures, if present, are unresolved until individually triaged; do not discard them as sandbox artifacts. No complete A-G browser E2E or clean second-Windows-laptop test was performed.

Source preservation: 352 baseline files checked; 0 changed/unreadable. See SOURCE_PRESERVATION_CHECK.json. Baseline hashes were not resealed.


Storage environment confirmation: both service-health/storage-initialization tests passed (2 passed in 8.47 s) when INSIGHTOS_RUNTIME was removed for the isolated mocked tests. The earlier two failures reflect the audit desktop-mode selection versus MinIO-mock assumptions; they are not confirmed MinIO defects. See storage_neutral.receipt.json. This does not negate the remaining native suite failures.
