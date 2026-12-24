# Final regression reconciliation

## Collection scopes

`pytest.ini` limits the default `python -m pytest -q` collection to `backend/tests`. Explicitly adding `backend/training/finetuning/tests` and `backend/training/reference_eda/tests` expands the collection. The finetuning source package must be on `PYTHONPATH` for those imports. The earlier 19-failure audit did not preserve a full list of node IDs or tracebacks; the historical nineteenth node remains unidentified. The prior correction run independently recorded 13 failures after Windows hardware and symlink corrections: twelve absent local archive/extraction fixtures and one reference EDA generated-source mismatch.

## Commands and outcomes

| Command | Scope | Outcome |
|---|---|---|
| `.\\.venv\\Scripts\\python.exe -m pytest -q --tb=short backend/tests backend/training/finetuning/tests backend/training/reference_eda/tests` with `PYTHONPATH=backend;backend/training/finetuning/src` | Backend plus training | 1524 passed, 16 skipped, 13 failed; exit 1 |
| `.\\.venv\\Scripts\\python.exe -m pytest -q --tb=short` with `PYTHONPATH=backend` | Default backend (`pytest.ini` testpaths) | 1403 passed, 12 skipped; exit 0 |
| `.\\.venv\\Scripts\\python.exe -m pytest -q --tb=short backend/training/reference_eda/tests` with `PYTHONPATH=backend` | Reference EDA | 31 passed, 1 failed; exit 1 |
| `.\\.venv\\Scripts\\python.exe -m pytest -q --tb=short backend/tests/test_shared_workflow_deadline.py backend/tests/test_request_workflow.py backend/tests/test_agent_model_router.py backend/tests/test_agent_streaming_integration.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_workflow_execution.py backend/tests/test_timeout_hardening.py` with `PYTHONPATH=backend` | Focused deadline/provider/LangGraph/workflow | 172 passed, 1 skipped; exit 0 |
| `npm test -- --run` in `frontend` | Frontend | 139 passed in 19 files; exit 0 |
| `npm run build` in `frontend` | Frontend build | exit 0 |
| `npm run lint` in `frontend` | Frontend lint | exit 0, four warnings |
| `.\\.venv\\Scripts\\python.exe -m compileall -q backend/app backend/tests backend/training/reference_eda backend/training/finetuning/src` | Python compilation | exit 0 |
| `docker compose config --quiet` | Compose config | exit 0 |

The combined failure node IDs and tracebacks are in `shared_deadline_full_regression.log`; the separate reference EDA traceback is in `shared_deadline_reference_eda.log`. The twelve cache-dependent tests cannot reach their assertions without the verified local training bundle and Power BI extraction; they are environment prerequisites, not passes. The reference EDA failure is a stale generated artifact under a dataset edit prohibition. The default backend increase from 1393 to 1403 passes reflects ten added deterministic deadline tests; the same twelve default skips remain.

## Remaining failure node IDs

- `backend/training/finetuning/tests/test_qwen3_0_6b_final.py::test_source_inventory_uses_latest_manifest`
- `backend/training/finetuning/tests/test_qwen3_0_6b_final.py::test_final_pipeline_is_fail_closed`
- `backend/training/finetuning/tests/test_qwen3_0_6b_final.py::test_empty_splits_have_no_leakage`
- `backend/training/finetuning/tests/test_qwen3_0_6b_final.py::test_notebook_is_static_json`
- `backend/training/finetuning/tests/test_qwen3_0_6b_final.py::test_source_archive_hashes_and_lineage`
- `backend/training/finetuning/tests/test_qwen3_0_6b_final.py::test_storytelling_prompts_preserved_and_not_auto_approved`
- `backend/training/finetuning/tests/test_qwen3_0_6b_final.py::test_d27_task_specific_compilers_create_complete_pending_targets`
- `backend/training/finetuning/tests/test_qwen3_0_6b_final.py::test_d27_packet_contains_real_pairs_without_auto_approval`
- `backend/training/finetuning/tests/test_storytelling_enrichment.py::test_enriched_bundle_is_additive_and_keep_splits_empty`
- `backend/training/finetuning/tests/test_storytelling_enrichment.py::test_enrichment_preserves_owner_attribution_and_does_not_approve`
- `backend/training/finetuning/tests/test_storytelling_enrichment.py::test_configuration_recoverability_is_complete_without_fabricated_targets`
- `backend/training/finetuning/tests/test_storytelling_enrichment.py::test_enriched_archive_checksum_matches_sidecar`
- `backend/training/reference_eda/tests/test_pipeline.py::test_checked_in_splits_validate_against_tool_registry_and_source`
