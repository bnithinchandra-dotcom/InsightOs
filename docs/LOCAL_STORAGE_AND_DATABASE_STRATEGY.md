# Local storage and database strategy

## Directory ownership

| Location | Proposed contents and policy |
|---|---|
| Installer-managed per-user binaries | Versioned Tauri, FastAPI and pinned managed-runtime binaries, UI assets and notices. Paths are immutable to migration logic. An updater switches versions after verified staging. |
| `%LOCALAPPDATA%\InsightOS` or selected private fixed local volume | Account/database state, application settings, object data, model manifests, logs and scratch trees. Create restrictive Windows ACLs. Keep the default under the OS account so roaming does not copy large files or credentials. |
| `%APPDATA%` | Consider only small non-sensitive roaming preferences if the product opts in. Credentials, models and analytics remain local. |
| `%PROGRAMDATA%` | Avoid shared writable storage for the first per-user release. A later managed enterprise install must separate service identities and per-user data roots. |
| User-selected backup and model locations | Backups belong outside live databases and ideally on separate storage. Allow model storage to use a separate fixed drive. Preserve external Ollama directories and never overwrite their data. |

Use a stable descriptor for the data root, not an installer path assumption. For custom drives, validate NTFS or another qualified filesystem, ACL behavior, capacity, path length, free space, reparse points, symlinks and case handling. Defer network/removable data roots until locking and disconnect recovery are qualified. A failed move preserves the original directory, validates manifest and counts at the destination, and changes the descriptor only after successful verification.

## PostgreSQL and object storage

**VERIFIED**. `database.py`, `main.py:_pinned_upload_session` and `_try_acquire_upload_lock`, `workflow_execution.py` and `agent/checkpointer.py` rely on PostgreSQL behavior. `e71b92af460c_add_authenticated_sessions.py` adds account sessions and explicit conversation ownership. Keep a private PostgreSQL cluster matching the qualified major release and honor the application and checkpoint schema lifecycles. Use a bounded connection pool and separate runtime vs migration credentials where feasible.

**PROPOSED**. Introduce a storage interface over the operations used by `main.py:get_storage_client`, upload, original and processed streaming downloads, normalization, quality, EDA, preprocessing and artifact verification. Preserve bucket namespace, keys, streamed read/write/stat, metadata, size and SHA-256, prefix enumeration, safe deletion, file handles and cleanup. Use server-controlled paths, opaque identifiers, canonical containment, reparse-point defenses and restrictive ACLs. Stage writes on the same volume, flush before atomic replacement and reconcile pending objects and DB records after crashes. Start with adapter contract tests against MinIO, then implement filesystem parity. Retain MinIO for hosted and a controlled engineering fallback. Never expose private objects as generic filesystem URLs.

## Backup, restore and migration

1. Enter exclusive maintenance mode. Let tasks drain or persist safe recovery states and stop new data writes. Capture a consistent PostgreSQL backup, including workflow/checkpoint and session schemas, and a matching versioned object manifest plus payload snapshot. Preserve verified ownership, referential links, object metadata and checksums.
2. Record database major version, Alembic revision, checkpoint schema compatibility, code version, object format and volume identity. Store credential material separately under encryption or document rotation. On restore, revoke imported sessions so restored backups do not reactivate old credentials.
3. Verify backup data against manifest and restore into scratch. Compare PK/FK ownership, session revocation, object digest, completed workflow status and checkpoint recovery. Only promote a complete verified restore. Define the recovery point as the completed coordinated snapshot.
4. To import from MinIO, preserve database IDs, object keys and metadata. Dry-run an inventory and detect orphan/corrupt objects. Copy state intact, compare counts and digests and authorize with two test accounts. Leave unowned legacy conversations private. Never transfer ownership based on device or a default profile.
5. Stop and diagnose immutable version mismatch, disk full or redirected/reparse paths. Do not try a downgrade on a migrated DB. Roll back binaries and data together from a compatible restore if migration is irreversible.

**PROPOSED**. Use OS full-volume encryption where supported and user-controlled encrypted backups. DPAPI can protect secrets and does not encrypt datasets. Do not claim protection from an unlocked session administrator. Use redacted logs and restrictive, isolated temp directories for parser spool and export files. Uninstall preserves all data by default. Version updates do not touch external Ollama models.
