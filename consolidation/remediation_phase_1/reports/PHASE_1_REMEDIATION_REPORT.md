# InsightOS 2 Remediation Phase 1

**Date:** 2026-12-11

**Scope:** read-only source inspection plus generated remediation artifacts under `consolidation/remediation_phase_1/`. No original dataset, application code, training configuration, model weight, Git metadata, or prior audit evidence was modified.

## Phase A — Validator repairs

The repaired validator is under `validator_repairs/validator.py`.

It now distinguishes:

- Missing tool name.
- Missing tool arguments.
- Unknown registered tool.
- Invalid tool arguments.
- Valid tool proposal.

It validates tool arguments against registered Pydantic argument models. It detects multi-step dependency cycles. It validates routing, clarification, execution state, handoff consistency, and execution evidence independently. It uses mutually exclusive workflow-state classification plus separate overlapping indicators.

Acceptance tests:

- `acceptance_tests/test_validator_repairs.py`
- `acceptance_tests/test_remediation_outputs.py`
- **15 tests passed**

## Phase B — 8B remediation

### Counts

| Metric | Count |
|---|---:|
| Original records | 1,800 |
| Corrected records | 375 |
| Successfully corrected records | 375 |
| Unresolved records | 1,425 |
| Corrected assistant turns | 375 |
| Unresolved assistant turns | 1,800 |

The 375 corrected records are safe no-handoff clarification/refusal examples. They were converted to `SlimOrchestratorTurn` with:

- `decision=clarify` or `decision=abstain`
- `plan` strings where the original proposed plan exists
- `tool_calls=[]`
- `handoff_request=null`
- `clarification_questions` where required
- `response=user_response`

No exact tool name or argument was invented.

### Unresolved records

- 1,425 records require actual specialist routing but the original examples lack exact registered tool names and schema-valid arguments.
- 15 of those records are queued work without backend execution evidence.
- The unresolved register lists every unresolved record and reason.

The 375 corrected records are runtime-valid under `SlimOrchestratorTurn`.

### 8B output files

- `8b_remediation/corrected_train.jsonl`
- `8b_remediation/corrected_validation.jsonl`
- `8b_remediation/corrected_held_out.jsonl`
- `8b_remediation/unresolved_record_register.csv`
- `8b_remediation/before_after_examples.json`
- `8b_remediation/8b_remediation_manifest.json`
- `8b_remediation/8b_remediation_report.md`

## Phase C — 4B remediation

### Counts

| Metric | Count |
|---|---:|
| Original records | 900 |
| Corrected records | 900 |
| Successfully corrected records | 450 |
| Unresolved records | 0 |
| Treatment/segment lift corrections | 300 |
| Pearson skewness corrections | 150 |
| Source fixtures missing | 45 |

### Lift corrections

Treatment lift:

`(treatment_mean - control_mean) / control_mean * 100`

Segment lift:

`(Segment A median - Segment B median) / Segment B median * 100`

Decimal arithmetic and `ROUND_HALF_UP` were applied to the original displayed precision. Original prompts and source values were preserved; only assistant answers were corrected.

### Pearson skewness corrections

The 150 answers now explicitly identify:

`Pearson's second coefficient of skewness = 3 * (mean - median) / standard deviation`

The explanation distinguishes it from third-moment skewness.

### Source fixtures

The 45 source fixture IDs remain missing. No synthetic reconstruction was created. `fixture_provenance.csv` records every table ID as missing and forbids synthetic reconstruction for source-provenance claims.

### 4B output files

- `4b_remediation/corrected_train.jsonl`
- `4b_remediation/corrected_validation.jsonl`
- `4b_remediation/corrected_held_out.jsonl`
- `4b_remediation/correction_register.csv`
- `4b_remediation/fixture_provenance.csv`
- `4b_remediation/before_after_examples.json`
- `4b_remediation/4b_remediation_manifest.json`
- `4b_remediation/4b_remediation_report.md`

## Source and output hashes

The exact hashes are recorded in:

- `8b_remediation/8b_remediation_manifest.json`
- `4b_remediation/4b_remediation_manifest.json`

## Remaining blockers

- 8B actual-routing records remain unresolved because exact tool names and arguments are unavailable.
- 15 queued 8B records remain unresolved because backend execution evidence is absent.
- 4B source provenance remains blocked by 45 missing original CSV fixtures.
- Neither model is training-ready.
- No model training or deployment was performed.
