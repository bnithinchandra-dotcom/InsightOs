# Final Draft 1 Acceptance Matrix

| Area | Status | Evidence |
|---|---|---|
| Central LangGraph | PARTIALLY VERIFIED | Live PostgreSQL checkpoints, 8B clarification, cleaning approval, P90 specialist/engine stages, restart and recovery observed; the original expired failure is retained. |
| Four-model cooperation | VERIFIED FOR P90 | Authenticated dataset 5/file 4 and browser dataset 6/file 5 completed real 8B planning, deterministic engine, 4B interpretation, 0.6B presentation, persistence and replay. Other workflows remain unverified. |
| Everyday Chat | PARTIALLY VERIFIED | Real authenticated 1.7B Ollama request completed and replayed after backend restart; broader live behavior remains unverified. |
| ETL | PARTIALLY VERIFIED | Real authenticated upload and normalization produced Ready JSON files and matching MinIO objects; broad format coverage remains open. |
| EDA | VERIFIED (unit/integration) | EDA API and P90-related tests pass |
| Data quality | NOT VERIFIED | No live actual validation evidence |
| Analytics accuracy | VERIFIED FOR P90 | Persisted deterministic P90 138978 matches independent NumPy linear percentile; browser sample P90 37 also persisted. Other operations remain open. |
| Presentation | VERIFIED FOR P90 | Live 0.6B telemetry and browser P90 result observed; wider presentation acceptance remains open. |
| Persistence | PARTIALLY VERIFIED | Live isolated PostgreSQL workflows, tasks, assistant, deadline, approval, P90 and LangGraph checkpoints observed; MinIO objects match Ready metadata. |
| Recovery | PARTIALLY VERIFIED | Restart preserved completed and cancelled workflow IDs/deadlines; P90 replay kept one engine task. Uncertain in-flight engine reconciliation remains unverified live. |
| Timeouts and cancellation | PARTIALLY VERIFIED | Six-second 8B budget, controlled expired browser workflow, and ASGI disconnect reconciliation observed. Running engine and final-persistence disconnect races remain unverified. |
| Concurrency | PARTIALLY VERIFIED | Admission/workflow tests pass; no live resource concurrency proof |
| RAM optimization | NOT VERIFIED | No current full-application resource measurement |
| UI/UX | PARTIALLY VERIFIED | Real Chrome session covered auth, data upload, chat, statuses, P90 Canvas, clarification, approval, deadline message and history refresh with screenshots. Broader viewport/accessibility audit remains open. |
| Windows installer | FAILED | No final NSIS installer; frozen payload stale |
| Installation | NOT VERIFIED | No clean-machine install |
| Uninstallation | NOT VERIFIED | Script/design only; no safe live uninstall |
| Documentation | PARTIALLY VERIFIED | Historical six reports preserved and five blocker-resolution reports added. Engine-boundary cancellation and whole-product release gates remain open. |

Final regression after corrections: `.venv\Scripts\python.exe -m pytest -q --tb=short backend/tests` — exit 0, 1407 passed, 12 skipped; real PostgreSQL admission tests — exit 0, 7 passed; `npm test -- --run` — exit 0, 141 passed; `npm run build`, `npm run lint`, Python `compileall`, and `docker compose config --quiet` — exit 0. Lint reports warnings. Initial restricted-sandbox test attempts failed on Windows temp/process permissions; approved-process reruns passed. Draft 1 remains **INCOMPLETE** because full safe engine-boundary disconnect/reconciliation, final-persistence race, wider analytics/UI coverage, installer, clean installation and uninstallation do not have acceptance evidence.
