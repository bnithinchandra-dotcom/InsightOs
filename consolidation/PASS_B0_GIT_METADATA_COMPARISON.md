# Pass B0 Git Metadata Comparison

## Verified observations

| Workspace | `.git` object | Resolved Git dir | Resolved common dir | Branch | HEAD |
|---|---|---|---|---|---|
| Primary original (`C:\Users\NITHIN\Desktop\InsightOs`) | Directory | `.git` | `.git` | `feature/langgraph-orchestration` | `314640341e308bcaff6fefc415f0615d812fc695` |
| Acceptance original (`C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance`) | Pointer to `C:/Users/NITHIN/Desktop/InsightOs/.git/worktrees/InsightOs-acceptance` | `C:/Users/NITHIN/Desktop/InsightOs/.git/worktrees/InsightOs-acceptance` | `C:/Users/NITHIN/Desktop/InsightOs/.git` | `integration/langgraph-acceptance` | `2007af24a80fde574c507de2b9946b490ee941c9` |
| Existing target (`C:\Users\NITHIN\Desktop\InsightOs2`) | Same pointer as acceptance | `C:/Users/NITHIN/Desktop/InsightOs/.git/worktrees/InsightOs-acceptance` | `C:/Users/NITHIN/Desktop/InsightOs/.git` | `integration/langgraph-acceptance` | `2007af24a80fde574c507de2b9946b490ee941c9` |

The target is not an independent repository. Its `.git` is a pointer file, not
a `.git` directory, and resolves to the same worktree administration directory
as acceptance. Both resolve to the primary repository's common Git directory.
Consequently their mutable index/refs/HEAD/worktree administration are shared
or coupled; no isolation claim is possible.

`git worktree list --porcelain` marks the acceptance registration
`prunable: gitdir file points to non-existent location` and lists it at
`C:/Users/NITHIN/Desktop/InsightOs-acceptance`, while the actual checkout is
nested under `C:/Users/NITHIN/Desktop/InsightOs/New folder/`. The admin
directory's `gitdir` content is
`C:/Users/NITHIN/Desktop/InsightOs-acceptance/.git`; `commondir` is `../..`.
No repair/prune command was run.

The primary is at `314640341e308bcaff6fefc415f0615d812fc695`; acceptance and
target are at `2007af24a80fde574c507de2b9946b490ee941c9`. The primary reports
six commits behind its upstream; acceptance and target report even with theirs.
The relationship between history and the substantial working-tree changes
does not establish an approved base for an independent repository.

All observed remotes were `origin` at
`https://github.com/bnithinchandra-dotcom/InsightOs.git` for fetch and push.
No remote was changed.

## Comparison outcome

**Not isolated.** No new repository, alternate object database, copied Git
directory, or history-preserving clone was created. Git metadata in the
originals was inspected read-only and not changed. Selection of an independent
history strategy is blocked pending a safe target snapshot and an explicit
decision on the base/history strategy.

## Database-destination investigation (read-only)

The target and both original `docker-compose.yml` files declare the same
PostgreSQL Compose service: `postgres`, container name `insightos-postgres`,
image `postgres:16`, `postgres_data:/var/lib/postgresql/data`, and host mapping
`127.0.0.1:${POSTGRES_PORT}:5432`. The target `.env` sets the host port to
55438. The Compose volume has no explicit engine-level `name`, so its actual
volume name/instance cannot be established from YAML alone.

The target, primary, and acceptance `.env` files each configure
`postgresql+psycopg` at `postgres:5432/insightos`. Credentials are configured
but withheld from this report. This hostname identifies the Compose service on
the Compose network; it is not evidence that the Windows PostgreSQL 16 service
is the same database.

Docker CLI is installed; `docker context show` returns `desktop-linux`, and
`docker context ls` shows `default` and `desktop-linux` with the latter
selected. No Docker service or process was observed. `docker info`,
`docker ps -a`, and `docker volume ls` failed because the selected engine's
named pipe was unavailable. The inventory commands were repeated after the
user reported Docker Desktop available and still failed. Thus no container or
volume inspection was possible: container ID/status, labels, creation time,
actual mounts/port mappings, volume mountpoint/labels, and container references
are unknown. No ownership claim is made from the Compose name alone, and no
Docker state was changed. The intended service/volume configuration is
verified; runtime ownership and database contents are not.
