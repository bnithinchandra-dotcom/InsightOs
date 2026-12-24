# Feature Parity Report

Read `feature_reconciliation_matrix.csv` together with the per-source
`final_file_comparison.csv` and the separate primary/acceptance disposition
files. The matrix contains 32 feature areas and distinguishes implementation
presence from runtime validation.

## Measured file reconciliation

- Primary inventory: 149,561 entries.
- Acceptance inventory: 9,249 entries.
- Target inventory including preserved backup entries: 297,932.
- Per-source comparison rows: 158,810.
- Primary: 4,175 identical, 747 different hashes, 144,639 missing from target.
- Acceptance: 9,210 identical, 39 different hashes, none missing from target.
- Target-only rows: 287,797, including 287,704 preservation entries.
- Same-size/different-hash source comparisons: 12.
- Hash-unverified comparisons: 0.

The primary/acceptance rows are independent; a target hash matching one source
does not make it identical to the other. The large missing/target-only totals
include dependency/cache, Git, model, data, and preservation categories and are
not counts of lost application features. The manifests give each source file a
specific disposition.

## Preservation and Git metadata

Independent backup hashing found zero missing, extra, mismatched, or
unverifiable manifest entries. The latest primary snapshot differs from the
current primary inventory by 344 current-only paths, 53 backup-only paths, and
two changed paths. Acceptance matches its latest snapshot. All Git metadata is
archive-only and excluded from application copy dispositions.

No whole-tree copy or Stage 3 implementation is authorized by this report.
