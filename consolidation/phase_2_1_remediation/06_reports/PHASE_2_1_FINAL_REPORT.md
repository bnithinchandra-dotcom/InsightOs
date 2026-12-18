# Phase 2.1 remediation report

**Status: partial remediation; no model is training-ready.** The full datasets remain accounted for, with record-level unresolved statuses rather than false acceptance. The authoritative 8B target is the production `SlimOrchestratorTurn`; no new adapter or runtime behavior was introduced.

## Implemented

- Audited 2,175 8B targets against the production Pydantic schema. All parse, but 1,590 `continue` turns have no tool call or handoff. A turn-level register preserves their identities and unresolved semantic status.
- Recalculated all 300 lift and 150 Pearson corrections with Decimal. Removed unsupported IQR values and qualified P90 recommendations in 150 4B records; every change has source and candidate hashes and a reason.
- Checked all 1,800 presentation targets against their prompt-supplied candidate IDs, result references and specifications. All match the prompt, while trusted backend provenance remains unverified for all 1,800.
- Fixed the missing native-ID notebook preflight using split, ordinal and canonical content hashes; added duplicate and mutation checks. The three notebooks remain training-disabled. Their read-only identity cells were executed locally against actual packaged candidates.
- Applied TRL's Qwen3 training chat-template patch in the notebook tokenizer path before assistant-mask inspection. Tokenizer behavior, package compatibility and GPU fit have not been executed locally or in Kaggle.
- Replaced the permanent training placeholder with separately guarded smoke/full branches, checkpoint resume, and adapter/metadata export. Both authorization switches and all packaged `training_authorized` values remain false.

## Verification and limits

`verify_4b_arithmetic.py`, `verify_presentation_grounding.py`, and `validate_runtime.py` ran on the full candidate datasets. `test_notebook_preflight.py` and `test_contracts.py` passed 15 tests. The original source/historical hashes and Phase 2 candidate hashes were unchanged. The notebook preflight tests execute the identity cells; they do not run dependency installation, tokenizer download, model loading, or training.

The selected solutions and alternatives are compared in `01_investigation/INDEPENDENT_SOLUTION_COMPARISON.md`. The outstanding decisions are in `UNRESOLVED_DECISIONS.md`. No forward pass, backward pass, optimizer step, Kaggle execution, or full training occurred.
