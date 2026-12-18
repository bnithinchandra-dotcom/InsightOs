# Authoritative model and evidence contracts

## 8B

The model target is the existing `SlimOrchestratorTurn` in `backend/app/agent/slim_orchestrator.py`. Its required fields are `decision` (`answer`, `continue`, `clarify`, `abstain`), nonempty `intent`, `plan` (at most 8 strings), `tool_calls` (at most 4 `SlimToolProposal` objects), optional `handoff_request`, `response`, and `clarification_questions`. A handoff agent can only be `data_intelligence`. A turn cannot contain both tool calls and handoff; completed or clarification turns cannot contain either. Clarification requires a question. Runtime validation also depends on trusted scope, registered tools, argument models, retries, prior results, and evidence. The model does not own execution state.

## 4B

Prompt-embedded values may support arithmetic but do not establish original CSV provenance. Lift and Pearson calculations use Decimal and explicit denominator checks. Unsupported metric claims remain unresolved until the required source values or rows are available. Semantic acceptance is separate from arithmetic correctness.

## 0.6B

The JSON plan schema in `backend/training/finetuning/visualization/output_schema.json` is the structural contract. `validate_generation_plan` in `backend/app/agent/visualization_contract.py` additionally requires candidates bound to verified source results, field mappings, renderer support, and valid layout. Candidate references in a training prompt are not trusted provenance.

## Cross-model boundary

The orchestrator proposes or hands off; the backend validates and executes; analytics interprets verified results; presentation selects from verified candidates; the backend validates and renders. Each hop must retain source identity, result identity, and failure state. The held-out split is excluded from fitting and model selection.
