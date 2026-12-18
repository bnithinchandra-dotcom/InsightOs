# 8B Remediation Report

## Counts

- Original records: 1,800
- Corrected records: 375
- Successfully corrected records: 375
- Unresolved records: 1425
- Safe assistant turns: 375
- Unresolved assistant turns: 1800

## Method

Only no-handoff clarification/refusal turns were converted to `SlimOrchestratorTurn`.

Actual specialist routing was left unresolved because the original records lack exact registered tool names and schema-valid arguments. Queued work was left unresolved because backend execution evidence is absent.

## Output

- `corrected_train.jsonl`
- `corrected_validation.jsonl`
- `corrected_held_out.jsonl`
- `unresolved_record_register.csv`
- `before_after_examples.json`
- `8b_remediation_manifest.json`

No original dataset was overwritten.
