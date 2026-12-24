# Pass B0 Git Isolation Audit

## Result

**BLOCKED — no isolated repository was created and no workspace files were copied.**

Read-only inspection found shared Git administration between the target and
acceptance worktree, extensive working-tree changes, and active PostgreSQL and
MySQL server processes. The target Compose file identifies `postgres` as its
PostgreSQL service and `postgres:5432` as the service-network endpoint; it
declares the `postgres_data` volume mounted at `/var/lib/postgresql/data` and
maps host `127.0.0.1:55438` to container port 5432. Docker CLI currently
selects `desktop-linux`, but its engine API is unavailable even after the user
reported making Docker Desktop available. `docker ps -a` and `docker volume
ls` could not connect, so the `insightos-postgres` container and candidate
volume could not be inspected; their runtime state and ownership remain
unknown. PostgreSQL authentication using the target's configured credentials
previously failed against Windows PostgreSQL 16, which is not established as
the Compose service. A fresh, safe database snapshot and a complete, current
target preservation baseline have not been established. Pass B0 must not
proceed to staging until those blockers are resolved.

## Verified facts

Inspection was performed on 2026-12-09. Git queries used `git -C` and
read-only commands. No Git repair, worktree pruning, checkout, or source edits
were performed in either original worktree.

| Workspace | Physical path | `.git` form | Git top-level | Git dir | Git common dir | Branch | HEAD |
|---|---|---|---|---|---|---|---|
| Primary original | `C:\Users\NITHIN\Desktop\InsightOs` | Directory | `C:/Users/NITHIN/Desktop/InsightOs` | `.git` | `.git` | `feature/langgraph-orchestration` | `314640341e308bcaff6fefc415f0615d812fc695` |
| Acceptance original | `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance` | Pointer file | `C:/Users/NITHIN/Desktop/InsightOs/New folder/InsightOs-acceptance` | `C:/Users/NITHIN/Desktop/InsightOs/.git/worktrees/InsightOs-acceptance` | `C:/Users/NITHIN/Desktop/InsightOs/.git` | `integration/langgraph-acceptance` | `2007af24a80fde574c507de2b9946b490ee941c9` |
| Existing target | `C:\Users\NITHIN\Desktop\InsightOs2` | Pointer file | `C:/Users/NITHIN/Desktop/InsightOs2` | `C:/Users/NITHIN/Desktop/InsightOs/.git/worktrees/InsightOs-acceptance` | `C:/Users/NITHIN/Desktop/InsightOs/.git` | `integration/langgraph-acceptance` | `2007af24a80fde574c507de2b9946b490ee941c9` |

All three workspaces report the same configured `origin` URL:
`https://github.com/bnithinchandra-dotcom/InsightOs.git` for fetch and push.
No remote was changed.

`git worktree list --porcelain` reports a primary worktree at
`C:/Users/NITHIN/Desktop/InsightOs` and an acceptance registration at
`C:/Users/NITHIN/Desktop/InsightOs-acceptance`. That acceptance entry is marked
`prunable: gitdir file points to non-existent location`. The actual acceptance
worktree is nested at `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance`.
The shared admin entry's `gitdir` file contains
`C:/Users/NITHIN/Desktop/InsightOs-acceptance/.git`; its `commondir` is
`../..`. This registration was inspected but not repaired or pruned.

The primary HEAD is six commits behind its configured upstream according to
the read-only `rev-list --left-right --count HEAD...origin/feature/langgraph-orchestration`
result `0 6`. Acceptance and target each report `0 0` against
`origin/integration/langgraph-acceptance`. The primary and acceptance HEADs
differ. No base commit or history strategy was selected.

`git status --short --branch` shows numerous modified and untracked paths in
both originals and in the target. For the target, a separate porcelain count
observed 92 modified/other entries, 93 untracked entries, and 22 ignored
entries. No staged diff was reported by `git diff --cached --stat`. The target
also has ignored content including `.env`, virtual environments, caches,
`data/`, `frontend/node_modules/`, `frontend/dist/`, and `backend/artifacts/`.
These are not safe to silently omit from a future staging copy.

The existing `_preservation` directory is accessible and contains three
snapshots: `primary-20261208T173808Z`, `primary-20261208T174303Z`, and
`acceptance-20261208T174303Z`. The existing Stage 2 report describes a prior
fresh SHA-256 inventory over six roots (456,838 records) with zero read/hash
errors and reports full content coverage for the current primary and
acceptance snapshots. That is historical evidence; a fresh Pass B0 inventory
and snapshot verification have not been run.

The user identified these running Windows services and data directories:

| Service | Port | Data directory | Project relation |
|---|---:|---|---|
| PostgreSQL 16 (`postgresql-x64-16`) | 5432 | `C:\Program Files\PostgreSQL\16\data` | Not verified |
| PostgreSQL 18 (`postgresql-x64-18`) | 5433 | `C:\Program Files\PostgreSQL\18\data` | Not verified |
| MySQL 8.0 (`MySQL80`) | 3306 | `C:\ProgramData\MySQL\MySQL Server 8.0\Data` | Not verified |

Process inspection observed 18 `postgres.exe` processes and two `mysqld.exe`
processes. The queried WMI records did not expose executable paths or command
lines. Read-only listener inspection confirmed ports 5432, 5433, and 3306, and
no listener on port 55438. The target `.env` sets `DATABASE_URL` to a
PostgreSQL endpoint whose parsed host is `postgres`, port is 5432, and database
is `insightos`; URL userinfo is present, but credential values were withheld.
The separate `POSTGRES_USER` and `POSTGRES_PASSWORD` settings are also present
but were not disclosed. The target's backend Compose service loads `.env`. The same
file sets `POSTGRES_HOST=postgres`, `POSTGRES_PORT=55438`, and
`POSTGRES_DB=insightos`. Because `DATABASE_URL` overrides the code's fallback,
the exact in-use endpoint/credentials for a local Windows process remain
unresolved; LangGraph checkpointing uses that configured URL as well.

The target `.env` has no `INSIGHTOS_RUNTIME` or `INSIGHTOS_DATA_DIR` setting.
The conventional `%LOCALAPPDATA%\InsightOS\insightos.sqlite3` path and two
common target-root SQLite paths checked were absent. This does not establish
that no other SQLite database exists.

The target and both original `docker-compose.yml` files declare the same
PostgreSQL service configuration: service `postgres`, container name
`insightos-postgres`, image `postgres:16`, restart policy `unless-stopped`,
environment values interpolated from `POSTGRES_DB`, `POSTGRES_USER`, and
`POSTGRES_PASSWORD`, port mapping `127.0.0.1:${POSTGRES_PORT}:5432`, and
volume `postgres_data:/var/lib/postgresql/data`. The top-level `postgres_data`
volume has no explicit Docker volume `name`; its actual engine name cannot be
confirmed without querying the unavailable engine. The target `.env` sets
`POSTGRES_PORT=55438`. The Compose `backend` service loads `.env` using
`env_file`; the PostgreSQL service's `environment` values are Compose
interpolations from the Compose environment (normally the project `.env`, with
shell/environment overrides possible). Credential values were not recorded.

Docker CLI is installed. `docker context show` returned `desktop-linux`;
`docker context ls` listed `default` and `desktop-linux`, with the latter
selected. No Docker-related Windows service or process was observed.
`docker info`, `docker ps -a`, and `docker volume ls` failed to connect because
the `dockerDesktopLinuxEngine` named pipe was absent. The prescribed
`docker ps -a` and `docker volume ls` commands were run again after the user
said Docker Desktop was available and failed with the same error. No container
or volume inventory was available, so neither the presence nor running/stopped
state of `insightos-postgres` can be established. Container ID, Compose
labels, creation time, actual mounts, port mappings, volume mountpoint/labels,
and container references remain unavailable. Ownership cannot be inferred
from the Compose-declared or prospective volume name alone.

The target, primary, and acceptance `.env` files all set
`DATABASE_URL` to scheme `postgresql+psycopg`, host `postgres`, port `5432`,
database `insightos`; URL credentials/query values are withheld. All three
also set `POSTGRES_HOST=postgres`, `POSTGRES_PORT=55438`, and
`POSTGRES_DB=insightos`; database user/password values are set but withheld.
None sets `INSIGHTOS_RUNTIME` or `INSIGHTOS_DATA_DIR`. The original primary
and target `backend/app/database.py` use `DATABASE_URL` as an override of the
default URL, and use the desktop SQLite default only when
`INSIGHTOS_RUNTIME=desktop`.

The exact SQLite path logic in `backend/app/local_paths.py` is: if
`INSIGHTOS_DATA_DIR` is nonempty, expand `~` and resolve that configured path;
otherwise on Windows use `%LOCALAPPDATA%\InsightOS`, falling back to
`%USERPROFILE%\AppData\Local\InsightOS` if `LOCALAPPDATA` is unset. The module
also defines macOS and other-platform defaults. The function then resolves the
path and creates the directory, so it was not invoked during this read-only
inspection. With the current process environment (`LOCALAPPDATA` set and
`INSIGHTOS_DATA_DIR` unset), the Windows default candidate is
`C:\Users\NITHIN\AppData\Local\InsightOS`. The directory, `insightos.sqlite3`,
and its `-wal` and `-shm` companions were all absent. This is a path check
only; no SQLite file was opened.

The PostgreSQL 16 `psql` client was invoked read-only against `127.0.0.1:5432`
using the configured `POSTGRES_USER` and `POSTGRES_PASSWORD` without printing
either credential. Authentication failed for user `insightos`; no database
names or records were read. The user reports PostgreSQL 18 authentication
with `postgres` failed and MySQL authentication with `root` failed. No MySQL
query was attempted by this pass. No database or database file was copied.

## Observed differences and unresolved questions

- `InsightOs2` and the actual acceptance worktree resolve to the same mutable
  Git admin directory, index, refs, and worktree metadata; independent
  administration is not established.
- The worktree registration path does not match the actual nested acceptance
  path and is marked prunable. It remains unchanged.
- The primary and acceptance branches have different HEADs and large divergent
  uncommitted working-tree content. The correct history/base strategy is
  unresolved.
- The target has a large uncommitted state, ignored content, and consolidation
  outputs. Existing source snapshots do not prove that the *current target as a
  whole* has a complete recoverable snapshot.
- The user provided the running database service/data-directory mapping and
  approved consistent logical backups. Database ownership and authenticated
  access remain unresolved, so no Windows database can yet be safely
  classified or snapshotted.
- Compose files identify the intended PostgreSQL service and persistent volume
  configuration, but the selected Docker engine API is unavailable. The actual
  container and volume state and ownership cannot be confirmed.

## Actions performed

- Read-only path, `.git` type/pointer, Git resolution, branch, HEAD, remotes,
  status, diff-stat, worktree registration, branch/upstream, process, and
  preservation-directory inspections.
- Read-only `docker context show`, `docker context ls`, `docker info`,
  `docker ps -a`, and `docker volume ls` attempts. The inventory commands
  could not connect to the selected engine; no inspect request or state change
  was made.
- Recorded this audit and the companion blocked-state reports requested for
  Pass B0.

## Actions not performed

- No file inventories or fresh SHA-256 manifests were generated.
- No preservation backup was created, overwritten, or modified.
- No isolated workspace or Git repository was created.
- No repository history was cloned, copied, rewritten, or committed.
- No Git mutation or file-write commands were run against either original.
  Final read-only `rev-parse` results show the same original HEADs and common
  directory as the initial inspection. The shared acceptance index's
  last-write time still matches the initial listing. No before/after content
  hashes were captured, so byte-for-byte invariance of all original Git
  metadata is not independently proven.
- One read-only PostgreSQL 16 authentication/discovery attempt was made; it
  failed before returning database metadata. No database contents were read.
- No database service or container was started or stopped.

## Stop condition and required input

The user approved logical PostgreSQL dumps, MySQL dumps using an appropriate
transaction-consistent method, and SQLite's backup API/WAL-aware method. The
Compose configuration now confirms that `postgres:5432` means the Compose
service named `postgres` on the Compose network, not by itself the Windows
PostgreSQL 16 service. Docker Desktop's selected context is correct, but the
engine API remains unreachable; the requested container/volume inventories
therefore yielded no evidence about an `insightos-postgres` instance. No
container was identified as running or stopped, and no ownership claim is
made. Configured credentials have not authenticated to a confirmed project
database, and MySQL ownership/access remain unresolved. Do not use the Windows
service as a substitute for the Compose endpoint. The user must make the
Docker engine API available for read-only inspection; if the container is
then found stopped, obtain a user decision before any startup. Also establish
authorized local database access and confirm a preservation baseline for
current target-only content. Until those checks and approved backups are
complete, no source files should be copied and no repository should be
initialized.
