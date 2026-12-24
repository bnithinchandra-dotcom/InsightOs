# Database and Runtime Data Inventory

No active or static SQLite file was found inside either source checkout during
the refreshed inventory/search. No PostgreSQL data directory or MinIO data
directory was copied or accessed. PostgreSQL process PIDs were observed running,
but no database connection was made and no database contents were queried.
Ollama was observed running; no model inference or benchmark was performed.

| Store | Location/type | Observed status | Safe handling |
|---|---|---|---|
| Primary desktop SQLite | Configured through `INSIGHTOS_DATA_DIR` or `%LOCALAPPDATA%\InsightOS\insightos.sqlite3` | No file found at `%LOCALAPPDATA%\InsightOS` | UNVERIFIED; do not snapshot live DB or connect |
| Acceptance PostgreSQL | Environment/configuration in source; live process observed | Active process; external DB not queried | UNVERIFIED; no migration or snapshot |
| Acceptance MinIO | Environment/configuration in source | No MinIO process observed | UNVERIFIED; no bucket access |
| Redis | Environment/configuration/health code | No Redis process observed | UNVERIFIED; no connection |
| Local Ollama | Ollama process observed | Active | No live inference or model unload |
| Source `.venv` | Primary and acceptance `.venv` paths | Primary exists; acceptance absent | Generated dependency cache; archived by backup |

Any SQLite database outside the checkout remains application/runtime state and
was not copied. A live SQLite/WAL backup would require a safer application-level
or SQLite backup API and explicit approval.
