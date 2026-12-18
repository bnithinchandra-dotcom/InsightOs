# Unique Feature Inventory

Generated: 2026-12-08T20:00:27Z

## Preserved and verified

- Authentication/registration/session implementation exists in the target.
- LangGraph central orchestration and specialist handoff implementation exists in the target.
- 24,000-token account quota and 5-hour cooldown implementation exists.
- Five-dashboard quota and 3-hour cooldown implementation exists.
- Deterministic analytics, parsing, profiling, normalization, preprocessing, EDA and dashboard persistence are present.
- SQLite/filesystem local-first storage is supported; PostgreSQL/Redis/MinIO remain optional infrastructure.

## Acceptance-only candidates to verify

- `backend/app/__pycache__/authorization.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/agent/__pycache__/account_budget.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/agent/__pycache__/automatic_dashboard.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/agent/__pycache__/dashboard_quota.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/agent/__pycache__/data_cleaning.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/af134abe7230_add_account_model_cooldown.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/b42f20ce18a7_isolate_stream_test_conversations.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/c21c0f1e2a73_add_conversation_history_classification.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/d6f458ac12e1_add_dashboard_generation_quota.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/e71b92af460c_add_authenticated_sessions.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/agent/account_budget.py` — Hash differs across source and target; implementation comparison required
- `backend/app/agent/dashboard_quota.py` — Hash differs across source and target; implementation comparison required
- `backend/app/migrations/versions/d6f458ac12e1_add_dashboard_generation_quota.py` — Hash differs across source and target; implementation comparison required
- `backend/app/migrations/versions/e71b92af460c_add_authenticated_sessions.py` — Hash differs across source and target; implementation comparison required

## Primary-only candidates to verify

- `backend/app/__pycache__/__init__.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/database.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/eda.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/execution.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/local_paths.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/local_runner.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/main.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/normalization.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/parsing.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/preprocessing.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/profiling.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/quality_analysis.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/quality_catalog.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/quality_planning.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/quality_rules.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/service_health.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/__pycache__/storage.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/__pycache__/env.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/8eb5df4b59e5_create_foundation_tables.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/a18c37e9b4d2_add_dataset_file_quality_analysis.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/a80be3369903_create_foundation_tables.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/ac7f4206a1d3_add_ingestion_state_and_idempotency.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/c48f2a10b79d_add_dataset_file_parsing_results.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/d31f82a4be21_add_dataset_file_profile.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/e8f4a91c6b20_add_dashboard_generation_quota.cpython-314.pyc` — No target implementation or equivalent basename found
- `backend/app/migrations/versions/__pycache__/f27ab95d8c31_add_dataset_file_normalization.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/models/__pycache__/__init__.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/models/__pycache__/dataset.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/models/__pycache__/dataset_file.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/models/__pycache__/project.cpython-312.pyc` — No target implementation or equivalent basename found
- `backend/app/models/__pycache__/user.cpython-312.pyc` — No target implementation or equivalent basename found
