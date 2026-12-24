# Provenance classification

| Evidence dimension | Records |
|---|---:|
| Declared synthetic origin | 330 |
| Exact retained historical parent/target verified | 330 |
| Unknown declared origin / invalid lineage | 0 / 0 |
| Established production API/output grounding | 0 |
| Established persisted execution grounding | 0 |
| Independently replayable synthetic fixture | 0 available |
| Unknown/incomplete independent grounding | 330 |
| Human provenance review required | 330 |

Dimensions overlap. Historical ancestry is not production grounding. Every record explicitly has source_type=synthetic and approval_status=pending. fixtures.jsonl is empty. Prose saying a dataset was profiled or has a row/null count is not accompanied by raw fixture/replay inputs, actual result IDs or persisted operations establishing those claims independently.

For every record, lineage.jsonl selects an exact hash/line in phase_3_3_10_review_fixes/kaggle_inputs/8b. All 330 selected parent records and target strings equal the current retained records. The Phase 3.3.11 repair source confirms schema-compatible 8B retention, not new synthesis in that repair. Historical parent files were read solely to trace these selected lines; rejected historical records were not introduced as candidates or training data.

synthetic_replacement=false means the existing 8B subset was retained during repair. It does NOT mean its original examples were production data. Parent hashes and old automated validation do not grant current human approval; source_review_manifest.json says human_reviewed=false.

No missing author, generator run, timestamp, source-rights evidence, fixture or production event was invented. Reviewers must establish the original synthetic construction/rights and whether assumptions are adequate for a bounded auxiliary purpose. Exact ancestry alone is insufficient to accept the corpus for full production Orchestrator training; all 330 remain audit quarantines.
