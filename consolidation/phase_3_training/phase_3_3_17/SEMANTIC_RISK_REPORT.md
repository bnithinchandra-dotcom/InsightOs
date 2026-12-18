# Semantic risk review

These are evidence-bound concerns for human adjudication, not automatic proof every flagged target is wrong. All textual preconditions passed; independent grounding remains unestablished.

| Concern | Records | Review issue |
|---|---:|---|
| INCOMPLETE_SCHEMA_ENUMERATION | 15 | Retention response enumerates three fields as the only fields, although supplied schema also includes entity_id. |
| MISSING_TRUSTED_RUNTIME_ENVELOPE | 15 | Profiling execution is cited without the matching trusted checkpoint required by the runtime guard. |
| ALTERNATIVE_FLAG_RELABELLED_AS_CONVERSION | 15 | Operational flag rates are called conversion rates without a supplied conversion definition. |
| UNVERIFIED_PRIOR_PERIOD_ACTUALS | 15 | Only empty Q4 is supplied; suggested verified Q1–Q3 actuals are not established. |
| CAUSAL_DESIGN_OVERSTATEMENT | 15 | Randomized experimentation is presented as necessary; appropriate causal-design limits need expert review. |
| UNVERIFIED_SCENARIO_CAPABILITY | 15 | Scenario construction is offered without established scenario capability or supplied assumptions. |

The first five issues cover 75 records; the runtime-envelope issue adds 15, for 90 distinct prioritized reviews. The remaining 240 have no extra concern found by these rules; that does not establish semantic completeness. All 330 require provenance review.

Corpus-wide risks include only clarify/abstain labels, no positive routing/answer examples, synthetic state expressed as user-message prose, target repetition, all 15 domains shared across splits, and only two intent families in each evaluation split. Full original targets/context and record-specific concerns are in RECORD_DISPOSITIONS.jsonl. No target or clarification question was repaired.
