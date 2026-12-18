# Runtime Reliability Baseline — 2026-12-17

## Repository state

- Branch: `integration/langgraph-acceptance`
- HEAD: `2086f33 Make mocked stream cleanup idempotent`
- The worktree contains extensive pre-existing modified and untracked files.
- Existing dirty changes were preserved; this milestone does not reset or relocate them.

## Backend baseline

Full backend suite:

- 1381 passed
- 12 skipped
- 4 failed
- 764 subtests passed
- 3231 warnings
- Duration: 58.67 s

Baseline failures:

1. `DatasetEngineToolTests.test_end_to_end_lifecycle_preparation_and_persisted_handoffs`
   - A test provider still reports `qwen3:0.6b` resident after the lifecycle case.
2. `Milestone4TrainingReadinessTests.test_corrected_eda_release_has_domain_holdout_and_no_cross_split_duplicates`
   - Existing EDA release tool schema does not match the current registry.
3. `Milestone4TrainingReadinessTests.test_reference_eda_configs_resolve_to_matching_versioned_release`
   - Existing EDA release tool schema does not match the current registry.
4. `Qwen3LiveBenchmarkTests.test_benchmark_uses_on_demand_immediate_unload_policy`
   - Benchmark code supplies keep-alive `0`, while the test expects `300`.

The two milestone training failures are outside runtime implementation scope and training remains unchanged.

## Frontend baseline

- 19 test files passed.
- 139 tests passed.
- Production build passed.
- Lint exited successfully with four existing warnings.

## Compilation and runtime availability

- Python compilation passed before this milestone.
- Ollama API responded and exposed all fixed role models:
  - `qwen3:1.7b`
  - `qwen3:8b`
  - `qwen3:4b-instruct`
  - `qwen3:0.6b`
- `INSIGHTOS_TEST_POSTGRES_DSN` is unset.
- PostgreSQL-backed pytest cases are skipped until a disposable DSN is supplied.
- Docker Compose reports no running services.

## Evidence classification

- Backend/frontend results: unit and integration test evidence.
- Ollama model inventory: live provider health evidence, not live invocation evidence.
- PostgreSQL: unavailable in this baseline; no PostgreSQL pass is claimed.
- Existing historical recovery receipts remain in `consolidation/draft_1/`.
