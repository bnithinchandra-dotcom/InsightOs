# Preservation and Backup Report

## Backups created

Three timestamped directories were created under
`C:\Users\NITHIN\Desktop\InsightOs2\_preservation`.

| Directory | Content | Result |
|---|---|---|
| `primary-20261208T173808Z` | Partial primary backup | 129,260 files / 6.810 GB; excluded both nested acceptance and sibling `New folder` content due an initially overly broad exclude |
| `primary-20261208T174303Z` | Complete primary preservation pass for consolidation, excluding only the nested acceptance checkout | 149,195 files / 7.323 GB |
| `acceptance-20261208T174303Z` | Independent acceptance checkout backup | 9,249 files / 171.80 MB |

The first primary directory is retained as a reportable intermediate artifact,
but the second primary backup is the complete primary recovery source for this
stage. The second primary pass excluded symlinks/junctions rather than following
them. It excluded only the nested acceptance directory itself.

The acceptance pass copied all accessible regular files and metadata, and did not
follow symlinks or junctions. Database connections and model calls were not made.

## Verification

The backup SHA-256 manifest contains 287,704 file/link rows across the three
timestamped preservation directories.

The complete primary backup `primary-20261208T174303Z` and acceptance backup
`acceptance-20261208T174303Z` were compared against their source inventory SHA-256
values. The comparison produced zero missing files, zero extra files, and zero
SHA-256 mismatches for the complete primary and acceptance source inventories.
Results are recorded in `preservation_backup_comparison.md` and
`backup_comparison_mismatches.csv`.

SHA-256 manifests were also generated for the Stage 1 machine-readable CSV
inventories in `original_inventory_sha256.txt`.
