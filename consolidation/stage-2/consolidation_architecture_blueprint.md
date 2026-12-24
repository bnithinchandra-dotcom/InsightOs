# Consolidation Architecture Blueprint

## Confirmed existing capabilities

- Primary and acceptance use FastAPI, React/Vite, SQLAlchemy/Alembic, SQLite or
  PostgreSQL, filesystem or MinIO-compatible object storage, and Ollama.
- Both contain deterministic analytics/EDA foundations, PyArrow preprocessing,
  dashboards, conversations, durable workflow/task records and owner-scoped APIs.
- Primary has an explicit desktop local-data and filesystem implementation.
- Acceptance has a richer authenticated web identity/session path, LangGraph
  specialist workflow, reservation-based dashboard quota, stream-test isolation,
  and deterministic automatic dashboard construction.

## Proposed consolidated architecture

1. Keep FastAPI + React/Vite and make SQLite + local filesystem the default
   desktop runtime.
2. Keep PostgreSQL and MinIO/Redis as explicitly optional deployment integrations,
   not mandatory dependencies for local startup.
3. Preserve the existing trusted local-profile identity only until a local
   single-user versus authenticated multi-user decision is made.
4. Add or retain one owner-aware authorization service for projects, datasets,
   files, dashboards and conversations.
5. Consolidate existing durable workflow/task infrastructure first, then integrate
   LangGraph specialist nodes with a local recovery strategy.
6. Keep role routing for `qwen3:8b`, `qwen3:4b-instruct`, and
   `qwen3:0.6b`, but treat specialist entries as candidates until live validation.
7. Keep deterministic analytics and preprocessing ahead of model calls. Preserve
   source artifacts and expose preview/confirmation for destructive transformations.
8. Define dashboard quota separately from dashboard CRUD. Use successful
   reservation/settlement and a unified migration chain.
9. Implement Tauri 2 only after backend startup, migration and storage are stable.
10. Add backup/restore around copied database state and object storage, not by
    terminating or switching services.

## Proposed module order

- Identity/authorization
- Database/migration compatibility
- Storage abstraction
- Durable workflows
- LangGraph integration
- Model router/lifecycle/budgets
- Cleaning/preprocessing/provenance
- Dashboard quota and persistence
- Frontend API/workspace
- Desktop packaging
- Backup/restore

## Proposed decisions

The blueprint does not implement or assume a final choice for local single-user
identity, multi-user authentication, quota count/settlement, token budgets,
PostgreSQL checkpointing, or Tauri packaging scope.
