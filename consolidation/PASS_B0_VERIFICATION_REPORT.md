# Pass B0 Verification Report

## Outcome

**PARTIAL / BLOCKED — Pass B0 did not establish an isolated staging repository.**

The mandatory verification claims cannot be made because staging and copying
were intentionally not started. The user approved logical database backups,
but the stop conditions remain: Compose configuration identifies `postgres`
as the intended service, but the selected Docker Desktop engine API is
unavailable and the container/volume cannot be inspected. Target-configured
PostgreSQL authentication failed against Windows PostgreSQL 16, which is not
established as the Compose database. MySQL authentication and database
ownership remain unresolved. The current target has extensive working-tree
changes without a verified fresh whole-target preservation snapshot, and the
independent history strategy is unresolved.

## Verification matrix

| Requirement | Result | Evidence / limitation |
|---|---|---|
| New repository has its own `.git` and common directory | Not established | No new workspace or repository was created. |
| New Git administration is independent of both originals | Not established | Existing target and acceptance resolve to the same primary `.git/worktrees/InsightOs-acceptance` admin directory and primary common directory. |
| Original worktrees remain untouched by this pass | Verified to the extent inspected | Only read-only commands were used against originals; no Git mutation, repair, prune, or file-writing operation was performed there. |
| Existing target remains source-content unchanged by this pass | Verified to the extent inspected | No copy, checkout, cleanup, or source-file operation was performed in the target. Requested reports were written under `consolidation/`. |
| No source files lost during staging | Not applicable / unverified | No staging copy occurred. |
| Hidden, ignored, untracked files accounted for with fresh hashes | Not established | Status identified extensive untracked and ignored content; fresh inventories were not run. |
| Hashes match selected source snapshots | Not established | No source snapshot was selected and no fresh manifest was generated. The CSV manifest records this limitation. |
| Branch and status understood | Partially verified | Current branches, HEADs, remotes, and status were read. Both originals and the target have extensive modifications/untracked content. Target count: 92 modified/other, 93 untracked, 22 ignored. |
| Nested acceptance is not included as ordinary primary content | Not established for a staging copy | No staging copy occurred. The existing Stage 2 report says its earlier inventory treated the nested acceptance checkout separately; no new copy/inventory was made. |
| Active database files safely snapshotted | Not established | Compose declares service `postgres`, container `insightos-postgres`, image `postgres:16`, volume `postgres_data:/var/lib/postgresql/data`, and host mapping `127.0.0.1:55438:5432`. `docker context show` returns `desktop-linux`, but `docker ps -a` and `docker volume ls` cannot connect to its engine, so no container/volume state or ownership was verified. Target `.env` routes to `postgres:5432/insightos`; configured credentials failed against Windows PostgreSQL 16, which is not confirmed as the Compose database. No project database identity or dump was verified. |
| SQLite data location checked | Verified for current process default | `local_paths.py` selects expanded `INSIGHTOS_DATA_DIR` when set; otherwise Windows `%LOCALAPPDATA%\InsightOS`, falling back to `%USERPROFILE%\AppData\Local\InsightOS`. It resolves and creates the directory, so the function was not called. Current candidate `C:\Users\NITHIN\AppData\Local\InsightOS` and its `insightos.sqlite3`, `-wal`, and `-shm` files are absent. All three workspace `.env` files leave runtime/data-dir unset and configure `DATABASE_URL` to PostgreSQL. |

## Verified facts vs. unresolved issues

Verified: both originals and the target resolve to the stated Git roots, dirs,
branches, and HEADs in the audit; the target and acceptance share mutable Git
administration; the acceptance registration is marked prunable; the three
existing preservation directories are accessible; and database server
processes are running.

Unresolved: whether an existing Compose container/volume exists and contains
project data; Docker engine availability for read-only runtime inspection;
authorized access to the actual configured PostgreSQL service and to MySQL; a
verified, consistent database snapshot; a fresh, complete target preservation
baseline; the chosen history/base strategy; and fresh per-file/hash
equivalence across any future staging workspace.

## Actions and exclusions

No staging directory was created. No Git init/clone/worktree operation,
commit, remote configuration, push, database dump, source copy, application
change, Docker startup, or container/volume state change was performed.
`docker context show` and `docker context ls` succeeded; `docker info`,
`docker ps -a`, and `docker volume ls` failed because the selected engine pipe
was absent. These inventory commands were retried after Docker Desktop was
reported available and still failed. No container was determined to be
running or stopped. One read-only PostgreSQL 16 authentication/discovery
attempt using target `.env` credentials failed before returning database
metadata. SQLite path checks only tested filesystem existence; no SQLite file
was opened. No file was intentionally excluded from a copy; a copy was not
attempted. The file manifest is explicitly marked `NOT_GENERATED`, not
represented as a completed inventory.

## Pass decision

**Pass B0: PARTIAL (blocked; not safe to pass).**

**Pass B1: cannot safely begin.** Resume only after the selected Docker engine
API is reachable for read-only inspection (if the Compose database is
expected to exist), the actual project database destination is verified,
authorized local access is available, approved logical dumps are created and
verified, the preservation baseline for current target-only content is
confirmed, and the independent repository's history/base strategy is decided.
If inspection shows the container is stopped, obtain a user decision before
starting it. Do not transmit credentials in chat. After those conditions are
met, repeat read-only state checks and fresh inventories before staging.
