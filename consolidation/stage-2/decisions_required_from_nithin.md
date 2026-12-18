# Decisions Required from Nithin

1. **Identity model:** trusted single local profile or optional authenticated
   multi-user identity. This determines session, ownership and migration behavior.
2. **Dashboard quota:** success-at-save versus reservation/settlement; whether
   manual creation and saved report conversion count as generation.
3. **Dashboard quota limits:** confirm 5 per rolling 7-day period as a hard
   product limit and whether environment overrides remain permitted.
4. **Token budgets:** weekly dashboard generation budget and per-dashboard
   token ceiling. Provide hardware/model constraints before setting defaults.
5. **Account cooldown:** whether acceptance's 25,000/3-hour model budget should
   remain, be changed, or be removed.
6. **LangGraph responsibilities:** graph as primary orchestrator, or overlay for
   specialist recovery while retaining the existing orchestrator.
7. **Checkpoint persistence:** PostgreSQL-only, SQLite-compatible, or optional
   local fallback.
8. **Storage architecture:** SQLite/filesystem mandatory locally; PostgreSQL,
   MinIO and Redis optional for deployment.
9. **Model validation:** approve live candidate validation for the 4B and 0.6B
   specialist roles.
10. **Streaming scope:** isolate stream-test implementation or integrate normal
    chat after cancellation/accounting behavior is verified.
11. **Backup and restore:** scope and backup format, including SQLite WAL and
    object-store consistency.
12. **Desktop packaging:** Tauri shell scope, installer, signing, Ollama/sidecar
    lifecycle and supported Windows versions.
