# Architecture Decisions

1. **Local-first remains authoritative.** SQLite and filesystem storage remain supported without Docker. PostgreSQL and MinIO remain optional infrastructure.
2. **Authentication remains private and minimal.** Registration stores only display name, email, password hash, account state, and required authorization references.
3. **LangGraph remains the central orchestrator.** Specialist agents are nodes/stages coordinated by shared graph state, handoffs, and durable workflow references.
4. **Token limit:** 24,000 tokens per user with a 5-hour cooldown. Measured input/output usage is preferred; missing measurements are conservatively reconciled.
5. **Dashboard limit:** five successful persisted dashboards per user with a 3-hour cooldown. Reservations are separate from successful generations.
6. **Dashboard migration:** retain the acceptance `d6f458ac12e1` string-ID reservation ledger as the forward head. Do not blindly copy the primary `e8f4a91c6b20` migration beside it.
7. **SQLite migrations:** use batch operations where Alembic cannot issue native `ALTER COLUMN` or `CREATE FOREIGN KEY` statements.
8. **No live model replacement or training was authorized or performed.**
