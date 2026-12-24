# 4B source provenance decision

The original 4B JSONL rows contain `messages` but no embedded record ID. The review manifest assigns IDs by split and source order. `audit.py` verifies the manifest's exact ID sequence, creates an ID-to-content-hash binding, rejects duplicate IDs, then joins source and corrected records by those assigned IDs. The binding is reproducible but cannot independently prove that an ID belonged to a source row before the review manifest was made. A native source ID would be needed for stronger identity provenance.

The 900 source rows, 900 Phase 1 output rows, 450 corrections, 450 unchanged answers, and all split assignments reconcile. The 300 lifts and 150 Pearson corrections are recalculated from prompt values with `Decimal` and `ROUND_HALF_UP`. These checks establish arithmetic and row preservation, not original table provenance.

The Phase 1 fixture register lists 45 source tables as missing. Searches of the supplied 4B directory, the supplied dataset directory's filenames, repository files, preservation directories, and the 91-entry `consolidation.zip` found references to table IDs and unrelated synthetic fixtures, but no independently identified original tables for these 45 IDs. The supplied archive verification report verifies the archived JSONL and manifests; it does not provide the original source tables. No table was reconstructed or accepted on a matching name alone.

**Decision:** keep 4B training blocked. Obtain the original 45 fixtures with their source hashes and archive chain, or obtain an explicit governance decision accepting embedded prompt values without source-table provenance. The review manifest also says governance is pending human review. No approval is inferred from arithmetic passing.
