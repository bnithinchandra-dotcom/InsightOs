# InsightOS 2 — Phase 2/3 Visualization Planning Implementation

**Repository:** `C:\Users\NITHIN\Desktop\InsightOs2`  
**Status:** Implemented; focused regression checks pass.  
**Runtime default:** Model-based dashboard planning is disabled.

## Executive summary

This implementation establishes one versioned dashboard-visualization plan contract and a shared planner for the two existing dashboard-producing paths:

1. Chat requests handled by `backend/app/agent/automatic_dashboard.py`.
2. The LangGraph Presentation specialist handled by `backend/app/agent/specialist_agents.py` and applied by `backend/app/agent/runtime.py`.

The planner is constrained to existing deterministic chart results. It cannot calculate or replace chart values, invent fields, or select a renderer outside the allowlist. Plans are checked against the shared visualization registry/schema and deterministic field metadata. Invalid plans leave deterministic charts intact and produce a warning/fallback status.

The feature flag `INSIGHTOS_DASHBOARD_VISUALIZATION_PLANNER_ENABLED` defaults to `false` in both the runtime and `.env.example`. The 0.6B model remains a candidate; this work does not establish model quality, training approval, or production readiness.

## What changed

### Shared dashboard contract

`backend/training/finetuning/visualization/output_schema.json` now defines a dashboard-plan envelope with:

- Contract name/version, `generate` or `edit` mode, and a revision field.
- Up to eight components, each referencing a deterministic result and containing a nested visualization specification.
- A bounded, non-overlapping 12-column dashboard layout.
- Explicit unsupported-request reasons.
- A bounded set of typed edit operations.

The per-chart visualization contract remains in `$defs.visualization_spec`. The training validator extracts and validates this nested definition so existing training examples continue to be checked as individual visual specifications. `backend/training/finetuning/src/insightos_training/visualization.py` and `.../qwen3_0_6b_final/pipeline.py` were updated to use the nested schema and registry-aware checks.

### Runtime validation and deterministic adaptation

`backend/app/agent/visualization_contract.py` loads the same registry/schema used by training, builds candidates from deterministic chart payloads, and validates generated plans. Candidate validation covers:

- Supported chart-to-renderer mapping.
- Required field mappings, field types, and registry cardinality.
- Registry/schema constraints and chart-specific data shape requirements.
- Component/result identity, bounded layout, duplicate positions, and overlap.

The runtime renderer allowlist is:

| Registry visualization ID | Existing frontend chart payload |
|---|---|
| `ranked_bar` | `horizontal_bar` |
| `grouped_bar` | `bar` |
| `line_chart` | `line` |
| `donut_chart` | `donut` |
| `stacked_bar` | `stacked_bar` |
| `histogram` | `histogram` |
| `scatter_plot` | `scatter` |
| `heatmap` | `heatmap` |

Other registry IDs are not enabled for model planning because this path has no compatible renderer mapping. Existing deterministic charts that cannot be represented as candidates are retained; they are not discarded because the planner omitted them. Adaptation permits a validated title/layout choice while preserving chart values and field mappings.

The plan validator rejects malformed, stale, overlapping, unsupported, or inconsistent output. Fallback paths log a reason code and return the deterministic charts. The runtime does not silently substitute model-generated values.

### Planner integration

`backend/app/agent/visualization_planner.py` provides:

- `plan_dashboard_visualizations()` for generation.
- `propose_dashboard_edits()` for revision-bound edit proposals.
- The default-off environment feature gate.

Both generation paths invoke the planner only when enabled. The automatic dashboard path provides dataset/file identity and source fingerprint metadata, not source rows. Agent 3 passes safe engine identity metadata and chart candidates; the model prompt receives candidate specifications rather than chart-value arrays.

Agent 3 carries the validated plan/status/layout in its typed Presentation result. `backend/app/agent/runtime.py` applies it to the chart result and records planning status. If the result no longer matches the plan, the deterministic chart result remains and the runtime reports a fallback warning.

### Edit proposals

Edit operations are validated against a canonical revision of the current dashboard. The validator rejects snapshots containing fields outside the visualization contract, validates current components against verified candidates, and requires edits to remain within known result references. Validated proposals are marked `requires_user_approval`; they are not automatically applied or persisted.

The proposal helper is not connected to a user-facing edit endpoint or UI. Field remapping requires deterministic analytics recalculation, custom axis-label overrides are rejected for the active renderer, and a requested chart type must match the verified candidate's existing type; switching renderers is not currently supported. These limitations are intentional and should not be represented as a completed dashboard-editing feature.

### Frontend and packaging

`frontend/src/ConversationWorkspace.jsx` carries the optional dashboard layout into artifact state. `frontend/src/VisualizationCanvas.jsx` renders validated positions using the existing chart renderer and falls back to the existing chart list when there is no layout.

`backend/Dockerfile` packages the canonical registry and schema assets with the backend image. `backend/requirements.txt` declares `jsonschema`, which the runtime contract uses.

## Data, training, and provider implications

- No dataset, review manifest, training configuration, model weight, adapter, or evaluation result was edited as part of this implementation.
- The worktree already contained modifications to dataset/report artifacts and other unrelated files; those changes were preserved and not audited or attributed to this implementation.
- No training, model evaluation, conversion, or deployment was run.
- Updating the training-side validator/schema integration only aligns validation with the new nested per-visual schema. It does not approve any example or corpus for training.
- No Gemini-specific provider, dataset, credential, or integration was added or changed. Planner calls use the existing `insights_visualization` role through `AgentModelRouter`; provider/model behavior was not evaluated as part of this implementation.
- No model tag is treated as checkpoint provenance, and no claim is made that Qwen3 0.6B is ready for production.

## Verification

Commands were run from the `InsightOs2` repository unless otherwise noted.

| Check | Result |
|---|---|
| Backend visualization contract, planner, automatic dashboard, agent API/runtime, and LangGraph orchestrator tests | **120 passed**, 313 existing deprecation warnings |
| Finetuning visualization tests plus the focused final-pipeline output-contract test | **19 passed** |
| Frontend `VisualizationCanvas` and `ConversationWorkspace` tests | **22 passed** |
| Frontend lint | Passed in the preceding implementation validation; one existing `react(set-state-in-effect)` warning at `ConversationWorkspace.jsx:766` |
| Frontend production build | Passed in the preceding implementation validation |
| `git diff --check` | Passed; Git emitted only line-ending normalization warnings for existing working-copy files |
| Pylance signature/syntax checks | Previously passed for the changed call signatures and Python syntax |
| Ruff | Not run; Ruff is unavailable in the selected Python environment |

The 120-test backend command used the repository's configured pytest environment and selected the affected API, runtime, orchestration, dashboard, and visualization suites. This was a targeted regression run, not a full-repository test run. The two frontend test files were rerun after the latest layout assertion. Training was not run.

## Remaining limitations and risks

1. **Disabled by default:** Enabling the planner requires explicit runtime configuration. It should remain disabled until a human-approved model/checkpoint has passed structured-output and behavior acceptance.
2. **Partial renderer coverage:** Only the eight listed mappings are candidates for planning. This does not imply support for every registry visualization.
3. **No live-model acceptance:** Tests use controlled/mocked planner outputs; they do not prove that a deployed model follows the contract reliably.
4. **Edit workflow is proposal-only:** No UI/API approval flow, persistence, or application of edit proposals exists.
5. **No deployment validation:** The Docker image was updated but not built or deployed in this phase.
6. **No dataset approval:** Structural validator results are not human review or explicit training authorization.
7. **Worktree was already dirty:** The repository contains numerous unrelated tracked and untracked changes. They were preserved; no Git metadata, branch, index, commit, or remote operation was performed.

## Recommended next action

Keep the planner disabled. Review this implementation, then decide whether to proceed with a separate acceptance phase using an explicitly approved model/checkpoint, mocked integration tests, and a documented user-approval workflow for edits. Do not start training or promote historical adapters based on this implementation report.
