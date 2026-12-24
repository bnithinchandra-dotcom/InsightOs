# Desktop readiness summary

**PROPOSED architecture.** Use a Tauri 2 x64 shell with the existing React UI, a private packaged FastAPI sidecar, a managed PostgreSQL cluster, a contract-tested filesystem object adapter, and an approved managed Ollama runtime with on-demand models. Redis server and Docker can be omitted from a deliberate desktop profile after its health/worker split. Browser, hosted PostgreSQL and hosted MinIO remain supported. Use signed NSIS and separately distribute through GitHub Releases and a static product site.

| Readiness | Evidence and recommendation |
|---|---|
| VERIFIED | Vite emits a static React build; assistant, ownership, analytics, uploads, storage access and workflow ledger exist in the checkout. Existing reports document prior regression and isolated two-user verification. Preserve these contracts and tests. |
| PARTIALLY VERIFIED | PostgreSQL and MinIO are supported in the existing stack. Their native supervision or filesystem parity, browser worker behavior under WebView2, and CPU-first Ollama performance are unverified. Redis appears limited to health and a worker that does not consume jobs. |
| VERIFIED incompatibility | The backend requirement at line 17 is malformed, the development frontend relies on Vite proxy behavior, ingestion requires PostgreSQL locks, and LangGraph restart recovery uses the PostgreSQL saver. A cookie-preserving desktop transport, reproducible fresh environment and native process bootstrap are required. |
| BLOCKED | Release requires signed runtime and installer artifacts, exact licenses and model distribution terms, validated browser/native auth, data migration and storage parity, Windows support qualification and real acceptance. |
| NOT VERIFIED | Clean Windows installs, SmartScreen behavior, packaged app browser behavior, low-memory model runs, installer size/timing and live inference. |

Estimated engineering complexity is high across native lifecycle, security and release engineering. Frontend reuse and keeping PostgreSQL constrain application migration risk. The first production release does not require a database rewrite. Approval is requested only for **D1 compatibility foundation**, after reviewing the plan. See the [roadmap](DESKTOP_MIGRATION_ROADMAP.md).

## Checkout and validation

Audited the acceptance checkout on `integration/langgraph-acceptance` at `2007af2`, with 50 modified tracked paths and 17 untracked paths before this audit. Root Git also lists a distinct former sibling prunable worktree. Existing security and performance edits, reports, training assets, configuration and the untracked workbook-derived JSON were treated as input. Existing `docs/architecture/overview.md` still describes the earlier unauthenticated stack; the current code and later security reports control this audit.

Executed read-only Git and tree inspection, code and configuration tracing, static Python requirement parsing, static parsing of the 14 Alembic revisions (single head `e71b92af460c`), frontend manifest JSON parsing and review of vendor documents. Dependency parsing failed on the joined line. No installer, regression rerun, migration, model, service or live benchmark was executed here. The prior acceptance reports remain historical evidence.
