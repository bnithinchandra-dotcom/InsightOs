# Full 8B remediation

Original and candidate records: 1800 / 1800; assistant turns: 2175. Splits: {'train': 1440, 'validation': 180, 'held_out': 180}. All candidates pass the runtime Pydantic model, while 1800 turn-level semantic issues remain in `DATASET_VALIDATION_REPORTS/8b_unresolved_issue_register.csv`. No tool call or handoff was invented. The full dataset is preserved with source-to-candidate hashes and turn dispositions. **Training blocked.**
