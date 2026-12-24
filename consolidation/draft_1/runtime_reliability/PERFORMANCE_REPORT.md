# Performance Report

## Status

`IMPLEMENTED — NOT VERIFIED`

## Baseline

- Frontend 139 tests passed.
- Backend 1381 passed, 12 skipped, 4 failed.
- Ollama inventory confirmed all four fixed-role models.
- Historical evidence reports slow 8B and specialist workflows, but this milestone did not obtain a comparable live optimized result.

## Implemented measurement

Durable request responses now contain `request_orchestration.runtime_timing_ms.request_graph_invocation`.
This supports graph execution timing on subsequent runs without changing model roles or timeout budgets.

## Remaining verification

Cold/warm Everyday Chat, simple analytics, full analytics, clarification, approval, dashboard and replay P95 measurements require controlled live runs. No invented performance improvement is claimed.
