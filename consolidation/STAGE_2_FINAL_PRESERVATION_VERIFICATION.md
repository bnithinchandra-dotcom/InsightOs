# Stage 2 Final Preservation Verification

## Method and scope

A fresh SHA-256 inventory traversed these roots independently:

| Root | Inventory records |
|---|---:|
| Primary worktree | 149,617 |
| Acceptance worktree | 9,249 |
| Consolidated target, excluding separately inventoried preservation contents | 10,268 |
| Older primary snapshot `primary-20261208T173808Z` | 129,260 |
| Newer primary snapshot `primary-20261208T174303Z` | 149,195 |
| Acceptance snapshot `acceptance-20261208T174303Z` | 9,249 |
| **Total** | **456,838** |

All regular-file hashes were readable; the inventory recorded zero hash or
presence errors. The primary's nested acceptance checkout was marked and
excluded from primary traversal, then inventoried separately. `_preservation`
was likewise separated from the target inventory. Link/directory markers are
identified rather than presented as content-file hashes.

The per-file source/target dispositions and hashes are in
[STAGE_2_FINAL_FILE_RECONCILIATION.csv](./STAGE_2_FINAL_FILE_RECONCILIATION.csv).
All backup presence/hash exceptions (including Git metadata and older-snapshot
cache differences) are listed in
[STAGE_2_FINAL_BACKUP_HASH_EXCEPTIONS.csv](./STAGE_2_FINAL_BACKUP_HASH_EXCEPTIONS.csv)
(20,995 rows).

## Source-to-backup comparisons

| Comparison | Same-path records | Matching hashes | Hash mismatches | Source-only | Backup-only |
|---|---:|---:|---:|---:|---:|
| Current primary -> newer primary snapshot | 149,142 | 149,140 | 2 | 475 | 53 |
| Current primary -> older primary snapshot | 129,207 | 129,205 | 2 | 20,410 | 53 |
| Current acceptance -> acceptance snapshot | 9,249 | 9,249 | 0 | 0 | 0 |

The two primary hash mismatches in both snapshots are Git administrative files,
not application content:

| Path | Current primary SHA-256 | Snapshot SHA-256 |
|---|---|---|
| `.git/gk/config` | `7f98ad36ecbfddedc31dfb456e36b586464dd39d12b221e7a84b70a041398849` | `01230cbf1b4a7506093d34f71e0c65d07e4e5a454ab47ff28ef75810549b4cf0` |
| `.git/objects/info/commit-graphs/commit-graph-chain` | `8d284d3ad4cde0b9f4efcc501a6b4ef46f2a5a086090fbd243a740062666fe15` | `ae80f8572b66c831c1a4eafb679de1e4e9786ed4ec009c1de2ba47f60b86ebbc` |

For the newer primary snapshot, all non-Git current primary files have an
identical path and SHA-256 in the snapshot. Its 475 source-only records are 474
Git metadata records and the separately pruned nested-worktree marker; its 53
backup-only records are Git metadata. Thus its application-content coverage is
complete for the current primary inventory.

The older primary snapshot is not a complete copy of the current primary
inventory. Its 20,410 source-only records include 19,449 dependency/cache
records, 474 Git metadata records, 458 `other`, 14 documentation/report, 11
log/diagnostic, 2 archive, 1 source-code, and 1 nested-worktree record. The
newer primary snapshot covers the current non-Git project files missing from
the older snapshot. Acceptance has exact path and hash coverage in its
preservation snapshot.

## Git state and metadata

Fresh worktree classifications:

| Worktree | Modified | Staged | Untracked | Ignored | Tracked clean | Other/admin markers |
|---|---:|---:|---:|---:|---:|---:|
| Primary | 36 | 0 | 42 | 143,759 | 278 | 5,502 |
| Acceptance | 70 | 0 | 95 | 8,739 | 344 | 1 |
| Target | 78 | 0 | 178 | 9,674 | 336 | 2 |

The primary's 5,502 other/admin markers are 5,501 Git metadata records and the
nested acceptance checkout marker. The acceptance's marker is its Git
administrative file. The target's two markers are its `.git` file and the
separately inventoried `_preservation` directory marker.

Git reports:

- Primary: `feature/langgraph-orchestration`,
  `314640341e308bcaff6fefc415f0615d812fc695`,
  Git directory `C:/Users/NITHIN/Desktop/InsightOs/.git`.
- Acceptance and target: `integration/langgraph-acceptance`,
  `2007af24a80fde574c507de2b9946b490ee941c9`,
  Git directory `C:/Users/NITHIN/Desktop/InsightOs/.git/worktrees/InsightOs-acceptance`.

The target and acceptance therefore share the same Git administrative
directory, branch, and HEAD. This is a material audit risk; no Git history,
branch, index, or worktree mutation was performed.

The original worktree modified/staged/ignored/untracked status sets matched the
fresh inventory on recheck; the only representation difference was Git
reporting the separately inventoried nested acceptance directory with a
trailing separator. The target's 78 tracked modifications and zero staged
files were unchanged by the audit. New requested reports are target audit
outputs, not application-source edits.

## Consolidated-target reconciliation

The fresh source/target comparison found:

- Primary: 4,175 identical paths, 747 same-path hash differences, and 144,695
  absent target paths. The absent set is dominated by dependencies/caches
  (138,442) and Git metadata (5,501); the remaining authored, report, data,
  configuration, and model paths are individually dispositioned in the CSV.
- Acceptance: all 9,249 paths exist in the target; 9,210 hashes match and 39
  differ (19 dependency/cache, 18 source-code, 2 other).
- Target-only: 132 physical files without a source-worktree counterpart, plus
  the `_preservation` marker. Most are existing Stage 1/2 audit artifacts.

Final per-row dispositions are 430 retained, 382 merged by exact hash match
from both sources, 156 conflicts, 741 needs review, 8 archived with explicit
preservation disposition, and 157,281 excluded with a reason (primarily
dependency/cache and Git metadata). A preserved backup does not by itself
resolve an active-documentation or code-integration decision.

The 156 conflicts comprise 119 source-code, 21 other, 6 documentation/report,
5 configuration, 3 dataset/evaluation, and 2 media/evidence rows. The 741
needs-review rows comprise 689 prior manual-source-review rows, 45 selective
documentation-review rows, 5 sensitive-configuration rows, and 2 dependency
lock rows. The 8 archived rows are 6 data/evaluation artifacts and the 2 model
weight files; this status records preservation, not active model integration.

The target-only count and CSV are a snapshot taken before these final audit
outputs were created. The new Stage 2 final reports and backup-exception CSV
are intentionally not fed back into their own reconciliation.

The prior Stage 2 matrix contained 446,607 rows and counted 287,797 entries as
target-only. Of those, 287,704 were files under the three preservation
snapshots. The fresh comparison inventories backups as separate roots and does
not classify their files as target content.

## Model artifact preservation

Fresh metadata/hash inspection found two model-weight files in primary and
both primary snapshots; neither exists in the target:

| Primary path | Size | SHA-256 | Backup result | Target result |
|---|---:|---|---|---|
| `backend/artifacts/qwen3-0.6b-hf-c1899de/model.safetensors` | 1,503,300,328 bytes | `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` | Exact match in both primary snapshots | Absent |
| `temp-06b-audit/adapter/adapter_model.safetensors` | 20,236,472 bytes | `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab` | Exact match in both primary snapshots | Absent |

No model binary was opened or changed. The target model registry marks
`qwen3:8b` as the validated default and `qwen3:0.6b` as a candidate; these are
Ollama model IDs, not evidence that the preserved local weights are loaded.
The earlier WSL provenance report did not establish a final reproducible
trained checkpoint. Model preservation is verified; model integration is not.

## Limitations

The inventory verifies filesystem bytes and path coverage, not the semantic
correctness of every source/target difference. The full diff set remains
available in the per-file reconciliation and backup exception CSVs. No
populated production database, remote Git server state, or model inference was
tested.
