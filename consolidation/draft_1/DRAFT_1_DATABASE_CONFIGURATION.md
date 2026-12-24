# Supported durable workflow configuration

Current milestone update: the supported PostgreSQL HTTP request graph now uses
this saver directly, with workflow ID as request thread ID and a referenced
specialist thread in the same store. Same-workflow clarification/approval and real
engine-result restart recovery are demonstrated in `END_TO_END_RECOVERY_EVIDENCE.md`.
Legacy callback adapters refuse checkpointing; SQLite cannot silently claim this
durability. The historical open-recovery paragraph below describes the prior
milestone and is superseded by the current evidence.

The supported configuration for durable Draft 1 workflow acceptance is
PostgreSQL for both application records and LangGraph checkpoints. Set
`DATABASE_URL` to the same PostgreSQL database and
`INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED=true`. The pooled saver performs its
own setup during FastAPI lifespan; Alembic handles application tables.

Compose now runs `database-init` after PostgreSQL is healthy, gates backend
startup on successful migrations, requires checkpoint initialization, and probes
backend HTTP health. The existing MinIO initializer remains separate. Compose
still has no frontend service and has not passed full-stack deployment acceptance.

For native development use a loopback PostgreSQL host/port and loopback Ollama
endpoint. For containers use the Compose `postgres` hostname and an Ollama
endpoint reachable from inside the container (Docker Desktop host inference can
use `http://host.docker.internal:11434`). Do not copy container hostnames into
native settings. Use the existing four configured model role tags.

Desktop filesystem object storage can coexist with PostgreSQL using
`INSIGHTOS_RUNTIME=desktop`, explicit `DATABASE_URL`, `INSIGHTOS_DATA_DIR` and
`INSIGHTOS_STORAGE_PATH`. HTTP storage now uses the same existing selector as
initialization. A desktop SQLite default is **not** durable LangGraph acceptance;
requiring checkpoints with SQLite must fail rather than silently disable them.
SQLite support remains unresolved; no custom saver was added.

The disposable test database was provisioned from cached `postgres:16` at
127.0.0.1:55432. It is not the user's configured database. Test credentials in
verification scripts are disposable fixture credentials and must not be used
for a deployed application. The current configured database did not authenticate
in this run; its contents were not modified.

Application-server restart recovery with a real dataset, approval continuation,
and central request graph durability remain unverified. Passing subprocess saver
tests establishes a narrower checkpoint serialization/restart property only.
