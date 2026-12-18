# Stage 2 Preservation Audit

## Executive summary

This was a read-only audit of the primary original, acceptance original, and
consolidation target. No application files were copied or changed, no Git
metadata was repaired, and no database, container, model, or service was
modified.

The current filesystem walk inventoried **441,204 regular files** across the
three workspaces. It did not follow the acceptance checkout nested under the
primary workspace, and it excluded `.git` internals from content rows.
Separately, repository metadata was inspected and **43 selected machine-level
model-cache files** were recorded as unverified. The generated CSV contains
427,034 workspace path rows and 43 machine-cache rows.

Important findings:

- The target and acceptance checkout still share Git administration under the
  primary repository. Their branch and HEAD match, and Git reports a stale
  worktree registration. No repair was attempted.
- Two primary-only Qwen3 model-weight files (approximately 1.52 GB combined)
  are absent from their active target paths. Both match the primary
  preservation snapshots; they were not copied.
- Twenty-two primary-only Markdown paths are absent from active target paths.
  The two end-to-end plan/acceptance documents are noteworthy; the primary
  preservation snapshot contains the primary-only files.
- The target contains extensive audit outputs and preservation snapshots. A
  matching copy in `_preservation` is recorded separately from an active
  same-path match.
- Hash coverage is comprehensive through existing inventories but is not a
  fresh SHA-256 of every byte in all three current workspaces. In particular,
  unchanged-size target files reuse prior hashes. This limits assurance for
  same-size changes made after those inventories.

**Overall result: COMPLETED WITH LIMITATIONS.** No integration, migration,
cleanup, repair, or deletion was performed.

## Scope and method

| Workspace | Physical regular files | Total bytes |
|---|---:|---:|
| Primary original | 144,115 | 7,791,853,261 |
| Acceptance original | 9,248 | 180,145,941 |
| Consolidation target | 287,841 | 16,517,738,301 |
| **Total** | **441,204** | **24,489,737,503** |

The traversal included hidden, ignored, untracked, generated, and preservation
files. It excluded Git internals and skipped the nested
`New folder\InsightOs-acceptance` checkout while walking the primary; the
acceptance checkout was inventoried independently. No unreadable paths,
symbolic links, or reparse points were reported by this traversal.

The matrix at [STAGE_2_ARTIFACT_INVENTORY.csv](./STAGE_2_ARTIFACT_INVENTORY.csv)
records each distinct workspace-relative path across the three roots, file
sizes, hash basis, status, risk, and a suggested next action. Sensitive
configuration hashes are withheld. It also lists 35 Ollama model-store files
and 8 Qwen3 Hugging Face cache files as machine-level items; their ownership
and relationship to this project are not established.

Existing SHA-256 inventories were reused when their recorded path and metadata
supported reuse. For primary and acceptance, 144,056 and 9,247 hashes,
respectively, matched current path, size, and modification time. One
acceptance and 59 primary sensitive-path hashes were withheld. For the target,
287,687 prior hashes were reused where paths and sizes matched; 73 files were
hashed during this audit (71 newly observed paths and 2 size-changed paths).
Hashes for 81 target sensitive paths were withheld. No hash-read or traversal
errors were reported. The target's reused hashes were not corroborated against
current modification times or by a full rehash; this is a material limitation,
not proof that every current byte still matches its prior hash.

The inventory is a point-in-time filesystem view taken before this audit's
three Markdown reports were created. The CSV itself was generated after its
workspace traversal and is therefore also not included in that traversal's
file totals.

## Git and source preservation

| Worktree | Branch | HEAD | Git directory | Git common directory |
|---|---|---|---|---|
| Primary original | `feature/langgraph-orchestration` | `314640341e308bcaff6fefc415f0615d812fc695` | `InsightOs\.git` | `InsightOs\.git` |
| Acceptance original | `integration/langgraph-acceptance` | `2007af24a80fde574c507de2b9946b490ee941c9` | `InsightOs\.git\worktrees\InsightOs-acceptance` | `InsightOs\.git` |
| Consolidation target | `integration/langgraph-acceptance` | `2007af24a80fde574c507de2b9946b490ee941c9` | `InsightOs\.git\worktrees\InsightOs-acceptance` | `InsightOs\.git` |

All three report the `origin` remote name and the same local branches:
`feature/langgraph-orchestration`, `integration/langgraph-acceptance`, and
`main`. The remote-tracking refs observed were
`origin/docs/agent-orchestration-model-architecture`,
`origin/feature/langgraph-orchestration`,
`origin/integration/langgraph-acceptance`, and `origin/main`. Remote URLs are
not reproduced.

The acceptance and target paths resolve to the same Git directory and common
directory. A stale/prunable worktree registration was previously reported and
remains an unresolved repository-administration risk. No Git repair, branch,
index, remote, history, or worktree mutation was attempted. No `.gitmodules`
file, submodule entry, or Git LFS pointer file was found in the prior
repository/content inspection.

Pre-deliverable status counts recorded for this audit were:

| Worktree | Modified | Staged | Untracked | Ignored |
|---|---:|---:|---:|---:|
| Primary original | 36 | 0 | 43 | 143,759 |
| Acceptance original | 84 | 0 | 95 | 8,739 |
| Consolidation target | 92 | 0 | 213 | 9,674 |

These are Git status counts, not counts of distinct content differences.
Fourteen training/evaluation files were reported modified in acceptance and
target although their hashes matched the prior inventory. The cause was not
established; the status is retained as a review item rather than treated as
clean.

The path-level matrix reports 9,368 `PRESENT_AND_MATCHED`, 765
`PRESENT_DIFFERENT`, 139,135 `MISSING_FROM_TARGET`, 241 `TARGET_ONLY`, 277,466
`DUPLICATE`, and 59 `INCOMPLETE_OR_UNVERIFIED` workspace rows. These statuses
are exact-relative-path dispositions across the three workspaces, not a
semantic merge decision. `MISSING_FROM_TARGET` means no file at that same
relative path in the active target; a separately listed preservation copy may
still exist. `DUPLICATE` records exact-hash copies at other paths, especially
under preservation snapshots.

Prior independent reconciliation found all 9,249 then-inventoried acceptance
paths in the target, with 9,210 matching and 39 differing. The current walk has
9,248 acceptance files; the difference in counts reflects that this is a
current inventory, and the affected path was not inferred from counts alone.
The prior primary reconciliation found 4,175 matching paths, 747 same-path
hash differences, and 144,695 paths absent at the target, dominated by
dependencies/caches and Git metadata. The current CSV excludes Git internals
and includes preservation contents as separate target paths, so its counts
have a different scope.

## AI model preservation

| Artifact | Primary path | Size | SHA-256 | Acceptance | Active target |
|---|---|---:|---|---|---|
| Qwen3 0.6B model weights | `backend/artifacts/qwen3-0.6b-hf-c1899de/model.safetensors` | 1,503,300,328 bytes | `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` | Not present | Absent |
| Qwen3 0.6B adapter weights | `temp-06b-audit/adapter/adapter_model.safetensors` | 20,236,472 bytes | `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab` | Not present | Absent |

Both files have exact-hash copies in the two primary preservation snapshots.
Their configurations, tokenizer/model metadata, reports, and archives are
individually listed in the CSV; presence does not establish a complete or
deployable model. No local Qwen3 4B or 8B Hugging Face weight file was found in
the inspected workspaces.

The machine-level Ollama store has manifest references for `qwen3:0.6b`,
`qwen3:4b`, `qwen3:4b-instruct`, and `qwen3:8b`. These tags do not establish
which Hugging Face checkpoint, if any, they represent. The user-level
Hugging Face cache includes a Qwen3 0.6B `.incomplete` blob of approximately
256 MB; it is not evidence of a complete checkpoint. Project ownership for
both caches remains unverified.

Previously inspected ZIP central directories were valid for the 1,085,163-byte
training-ready archive (43 entries), the 42,066-byte Qwen3 8B evaluation
archive (9 entries), and the 17,998,077-byte adapter archive (8 entries).
Archives were not extracted or modified. Model registry/runtime mapping and
the provenance of a final reproducible trained checkpoint remain unresolved.

## Dataset and generated-artifact preservation

The traversal and CSV include data, evaluation, notebook, tabular, geographic,
uploaded/generated, and ignored files where present. The matrix has 62
workspace rows classified as dataset/evaluation data; this includes
preservation copies and is not a count of unique logical datasets.

Notable observations:

- Same-path source/target hash differences include
  `backend/training/reference_eda/dataset_v1/train.jsonl`,
  `validation.jsonl`, and `held_out.jsonl`. Preserve both variants until an
  owner determines which dataset snapshot is authoritative.
- Primary-only paths include
  `data/data2/correction_history.jsonl` and QLoRA validation/readiness reports,
  plus dated Qwen3 evaluation outputs. The CSV has exact paths, sizes, and
  available hashes.
- Prior final reconciliation designated six data/evaluation items for
  preservation rather than active integration. No dataset was copied,
  rewritten, or opened for application-level processing during this audit.
- ZIP integrity checks above validated central directories only; they do not
  prove semantic completeness or training suitability.

## Local storage and databases

No SQLite database, `-wal`, or `-shm` companion file was found in the three
workspace traversals. The application path logic inspected previously uses
`INSIGHTOS_DATA_DIR` when configured; on Windows it otherwise resolves under
`%LOCALAPPDATA%\InsightOS`. The desktop SQLite filename is
`insightos.sqlite3`. Object storage uses `INSIGHTOS_STORAGE_PATH` or an
`objects` directory under the data directory. The candidate default
application-data directory and its SQLite files were absent at inspection;
relevant process environment-variable values were not reported.

No application-specific uploaded/runtime storage directory was confirmed
outside the traversed project roots. User-level model caches were found but
cannot be attributed to InsightOS. PostgreSQL dump/tar backups and their
validation evidence remain under `_preservation\Database`; this audit did not
connect to a database or inspect live database contents. Prior checksum and
backup-validation reports are preserved unchanged. Their pre- and
post-report-generation hashes matched:

| Protected evidence | Size | SHA-256 |
|---|---:|---|
| `ACCEPTANCE_BACKUP_VALIDATION_REPORT_2026-12-09.md` | 19,794 bytes | `ea1c8728da0640658a1c01db9c722231e8ff5c9d18a21f717888f7c11fd11122` |
| `ACCEPTANCE_TOC_DISCREPANCY_INVESTIGATION_2026-12-09.md` | 7,966 bytes | `09fbb01c3dec6cdc5548f78359e173398d7ac3c7adf3e5ad017852143fff2dc1` |
| `ACCEPTANCE_TOC_DISCREPANCY_RAW_2026-12-09.txt` | 11,670 bytes | `4046bd1f0c4c40c891e3596de274e9a675601fe5b99f2d1deea164de6d622d7f` |

## Documentation preservation

The existing documentation inventory counted 51 primary, 86 acceptance, and
122 target documentation entries (259 total entries, including distinct
worktree versions). Twenty-two primary-only Markdown paths are absent from
active target paths. Two high-value examples are:

- `docs/INSIGHTOS_END_TO_END_ROOT_CAUSE_AND_IMPLEMENTATION_PLAN.md`
- `docs/INSIGHTOS_END_TO_END_WORKFLOW_ACCEPTANCE_REPORT.md`

The acceptance worktree has 58 documentation paths unique relative to primary;
those acceptance paths were present in the target in the prior documentation
reconciliation. Documentation presence and path-reference checks do not prove
that instructions remain behaviorally current. No documentation was copied or
edited.

## Reports and limitations

The companion reports are:

- [STAGE_2_MISSING_AND_UNIQUE_ITEMS.md](./STAGE_2_MISSING_AND_UNIQUE_ITEMS.md)
- [STAGE_2_RISK_REGISTER.md](./STAGE_2_RISK_REGISTER.md)
- [STAGE_2_ARTIFACT_INVENTORY.csv](./STAGE_2_ARTIFACT_INVENTORY.csv)

The audit did not verify remote Git server state, application behavior,
database consistency, live services, Ollama model identity, or whether every
archived artifact is usable. Some target hashes rely on a prior inventory and
current path/size agreement rather than a fresh hash; all 73 new/size-changed
target paths were rehashed. Sensitive configuration hashes and values are
withheld. These limitations are explicit and no preservation status should be
interpreted as authorization to merge or copy.

No source, dataset, model, database, backup, Git worktree, Git history, or
service was modified. Only the four requested audit deliverables were created
in the target consolidation reports directory.
