# Split integrity and leakage

Counts and audit quarantine counts both remain 270/30/30. Every row/split hash matches the frozen manifest, and each exact parent file/line selector matches. All 330 record IDs and scenario groups are unique. No repeated full record, conversation or complete user prompt was found. No identical target crosses splits, and no conflicting identical prompt has different targets.

One identical-target group contains 15 training records (refuse_fabricating_synthetic_report_records). This is within-train repetition, not cross-split leakage. No independent human justification for this weighting was found; it remains unchanged for reviewer assessment.

Cross-split near-duplicate search excludes repeated system/schema text, uses complete user+target lexical token-set Jaccard, and separately masks quoted identifiers, schemas and numbers. Threshold >=0.85 yields zero candidates. The highest masked cross-split score is about 0.564516. Top 30 pairs/method are recorded in SPLIT_INTEGRITY.json. This finite lexical method does not rule out every semantic/template overlap.

All 15 named domain filenames appear in all splits. Intent families are split-disjoint 18 train / 2 validation / 2 held-out. This supports an intent-family holdout interpretation, not domain-disjoint evaluation. The old quality.json wording about domain/fixture isolation is not repeated as an established finding. Scenario-group separation alone does not prove independence.

Held-out records were inspected for this authorized acceptance/tokenizer audit only; no generation, training or prompt tuning occurred. They are visible to reviewers, so this review itself is not blind model evaluation. Inspected repository flags cannot prove that no external historical tuning ever happened. No validation/held-out target was modified.
