# Record acceptance

Each model has a machine-readable `packages/<model>/dispositions.jsonl`. Historical entries identify the original split and one-based ordinal, group, source and candidate SHA-256, plus the outcome for each assistant message index. Separate accepted JSONL preserves the exact training payload. New fixtures carry their inputs in a metadata field excluded by the trainer.

| Model | Decision on historical records | Evidence |
|---|---|---|
| 8B | 1 corrected and accepted, 1,799 quarantined | All 2,175 candidate turns were checked against SlimOrchestratorTurn and the tool argument registry. 1,590 continuation turns have neither a tool nor a handoff. The other 585 require objective and execution-state review, including the one manually reviewed correction. |
| 4B | 900 awaiting source recovery | All 900 assistant targets failed JSON decoding. They contain analytical prose. Original source recovery would still require rebuilding the target from evidence for the current specialist contract. |
| 0.6B | 1,800 quarantined | Every historical generation plan failed the production validator with provenance_invalid. Recover the underlying chart, verified source and field types, or generate fresh fixtures. |

The 8B correction is `orch_execut_f00_b2b_procurement`. Its synthetic prompt explicitly says profiling completed and the retention calculation never ran. The target asks about timestamp coverage and the observation cutoff and supplies no retention rate. The successor system message names the current turn contract. The output was revalidated and linked to the original content. A separate synthetic example tests a registered list_datasets proposal with project_id 37 and no execution result.

The 4B release manifest declares 45 disjoint synthetic tables. The recovered archive uses a 15/15/15 split and different identities, while this release declares 36/5/4. Those CSVs cannot establish current-package statistics. The new fixture stores four duration values, derives median 3.5 and calls the production finding selector. The accepted target selects the one supplied median finding. This is a new source group.

The presentation fixture stores chart data and deterministic source identity. The backend generates the ranked-bar candidate and recomputes its result reference during full plan validation. The accepted target preserves its field encodings and places it in one non-overlapping grid cell. This demonstrates one renderer. No-data, blocked workflows, unsupported requests and actual browser rendering require additional coverage.
