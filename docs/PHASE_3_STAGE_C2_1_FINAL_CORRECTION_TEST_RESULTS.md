# InsightOS C2.1 final correction test results

## Focused F1/F2/F3 suite

Command:

```powershell
python -m pytest backend/tests/test_agent_history_classification_migration.py backend/tests/test_agent_stream_test_migration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_runtime.py::AgentProviderTests::test_legacy_unverified_history_is_fail_closed_at_provider_boundary backend/tests/test_agent_runtime.py::AgentProviderTests::test_marked_legacy_stream_test_reply_and_prompt_are_excluded_from_history backend/tests/test_agent_streaming_integration.py -q
```

Result:

- **87 passed**
- **77 subtests passed**
- **0 failed**

## Full backend suite

Command:

```powershell
python -m pytest backend/tests -q
```

Result:

- **1202 passed**
- **4 skipped**
- **724 subtests passed**
- **0 failed**

## Verification evidence

- SQLite scratch migrations and model-history tests passed.
- Mocked provider/HTTP framing tests passed.
- Repeated-cancellation, lease-release and ASGI route tests passed.
- Scoped compileall passed.
- Scoped `git diff --check` passed.

No live PostgreSQL, live Ollama, live TTFT, live proxy or cross-process test was run.
