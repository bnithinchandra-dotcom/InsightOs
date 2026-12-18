# InsightOS 2 Dashboard Architecture Audit

**Scope:** Phase 0 read-only audit of Agent 3 / Qwen3 0.6B dashboard-generation integration.  
**Repository:** `C:\Users\NITHIN\Desktop\InsightOs2`  
**Status:** Verified from current source on 2026-12-10. No application code, configuration, datasets, or model artifacts were changed.

## Executive finding

Agent 3 is currently a reporting summarizer, not a visualization-specification generator. `PresentationResult.visualization_specification` is optional, but the live prompt and typed model never request it, `run_presentation()` does not populate it, and no active application consumer was found. The current chat dashboard-generation shortcut instead produces deterministic dashboard data in `automatic_dashboard.py`; other saved reports use their own chart-request contract. The training-time registry/schema/validator is a separate interface with no runtime adapter to either path.

**Readiness for the requested 0.6B visualization integration: NOT READY.** The main blockers are the missing runtime contract and adapter, mismatched training mappings/configuration, incomplete renderer coverage, and the lack of end-to-end tests across those boundaries. The existing deterministic dashboard and analytics paths should be preserved.

## A. Current architecture and dashboard-generation flow

There are three distinct paths:

1. **Chat-generated dataset dashboard:** authenticated `POST /conversations/{id}/messages` checks dashboard intent and reserves quota, then calls `automatic_chat_dashboard()` directly. That path loads the selected owner-scoped dataset table, computes metrics/charts deterministically, returns an `automatic_dashboard` result, and persists an `automatic_snapshot`. It bypasses the agent specialist graph. Evidence: `backend/app/agent/api.py:2803-2810, 3060-3095, 3238-3285`; `backend/app/agent/automatic_dashboard.py:50-70, 473-530`.
2. **Agent analytics workflow:** the chat runtime handles normal tool requests; for registered engine operations it invokes `build_specialist_graph()`. The graph validates the source, runs Data Intelligence, has Analytics approve the operation, executes the deterministic engine, validates claims/evidence, then runs Presentation. The graph checks source fingerprints and dataset/file identity before presentation. Evidence: `backend/app/agent/runtime.py:1640-1695, 2478-2550`; `backend/app/agent/langgraph_orchestrator.py:1027-1198, 1200-1236`.
3. **Saved analytics report:** dashboard APIs accept an `analysis_request`, chart requests, and layout. The request contract currently limits chart types to `bar`, `line`, `scatter`, and `pie`; `build_chart_spec()` validates result fields and constructs chart data from deterministic grouped results. Evidence: `backend/app/main.py:296-305, 363-395, 2606-2656`; `backend/app/dashboard_insights.py:41-204`.

The training registry is not used by any of these live paths. A repository search found `visualization_specification` in the active application only as a field declaration in `PresentationResult`; no producer, validator, adapter, or frontend consumer exists.

## B. Actual Agent 3 execution path

After the deterministic engine succeeds and evidence validation passes, the LangGraph `presentation_specialist` node schedules `run_presentation()`. The runtime records the typed result as `agent3_insights_visualization`, adds its summary to the assistant response, and records the model in the workflow trace. This is a summary handoff, not a chart-generation handoff.

Qwen3 0.6B is eligible only for `insights_visualization` and is marked `candidate`, not validated, in `backend/app/agent/model_registry.py:203-219`. It can be selected with `INSIGHTOS_LLM_MODEL_PRESENTATION`; absent a role override, `model_for()` uses the shared configured model. The model specialization prompt says “Reporting formatter only; add no claims or causes” (`backend/app/agent/business_intelligence.py:95-140`). The router test explicitly assigns `qwen3:0.6b` to this role (`backend/tests/test_agent_model_router.py:42-70`).

## C. Exact current Agent 3 input/output contract

`_invoke()` wraps specialist context in strict `SpecialistInputContract` v1: `workflow_id`, `task_id`, `conversation_id`, `agent`, `objective`, `dataset_id`, `file_id`, `source_fingerprint`, `evidence_references`, `permitted_tools`, and a free-form `context`. Encoded input is limited to 48 KiB; the presentation request has a 1,024-token output budget. Evidence: `backend/app/agent/specialist_agents.py:27-34, 275-390`.

For presentation, `context` contains the user objective, Data Intelligence result, engine result, and allowed evidence references. Univariate EDA is deliberately reduced to status, result identity, analysis type, analyzed columns, and warnings. Neither branch supplies a bounded list of supported visualization IDs, registry-approved mappings/configuration, KPI candidates, or dashboard-layout options. Evidence: `backend/app/agent/specialist_agents.py:607-660`.

The model-facing output is only:

- Univariate: `contract_version: 1`, `status`.
- Other operations: those fields plus a short `summary`.

`PresentationResult` adds `evidence_references` and has an optional `visualization_specification`, but `run_presentation()` returns only the summary and references, leaving the optional field unset. Numeric claims in the summary are rejected. The output schema passed to the model is `PresentationStatus` or `PresentationAssessment`, neither of which includes a visualization specification. Evidence: `backend/app/agent/specialist_agents.py:84-96, 607-688`.

## D. Existing visualization contract and support matrix

`backend/training/finetuning/visualization/output_schema.json` defines a strict, single-visualization v1 object with mappings, aggregation references, formatting, legend, tooltip, layout, accessibility, rationale, and fallback. `registry.json` defines 17 IDs and per-ID encodings/configuration options. `insightos_training.visualization.validate_visualization_spec()` can enforce required/optional mappings, field availability/types, configuration allowlists, and aggregation references when supplied field metadata (`:97-166`). This contract is reusable evidence, but it is not the application contract: it describes one visual at a time and does not define a multi-component dashboard envelope.

In the matrix, **PARTIAL_SUPPORT** means a similar frontend renderer exists but no contract adapter connects the registry ID to it. **REGISTERED_ONLY** means no matching generated-visual renderer was found in the application. The training-time validator is separate and does not make an application path supported. **No ID has FULL_SUPPORT** because no end-to-end spec → validation → adapter → renderer test exists.

| Registry ID | Required registry mappings | Frontend equivalent (not connected) | End-to-end test | Status |
|---|---|---|---|---|
| `kpi_scorecard` | `measure` | KPI `MetricCard` for deterministic snapshot metrics, not visualization specs | None | PARTIAL_SUPPORT |
| `ranked_bar` | `category`, `measure` | `horizontal_bar` | None | PARTIAL_SUPPORT |
| `grouped_bar` | `category`, `measure`, `series` | multi-series `bar` | None | PARTIAL_SUPPORT |
| `line_chart` | `time`, `measure` | `line` | None | PARTIAL_SUPPORT |
| `area_chart` | `time`, `measure` | None | None | REGISTERED_ONLY |
| `donut_chart` | `category`, `measure` | `donut` | None | PARTIAL_SUPPORT |
| `stacked_bar` | `category`, `measure`, `series` | `stacked_bar` | None | PARTIAL_SUPPORT |
| `histogram` | `measure` | `histogram` | None | PARTIAL_SUPPORT |
| `box_plot` | `measure` | None | None | REGISTERED_ONLY |
| `scatter_plot` | `x_measure`, `y_measure` | `scatter` | None | PARTIAL_SUPPORT |
| `map_symbol` | `geography`, `measure` | None | None | REGISTERED_ONLY |
| `treemap` | `hierarchy`, `measure` | None; it is only assigned a dashboard section | None | REGISTERED_ONLY |
| `funnel` | `stage`, `measure` | None; it is only assigned a dashboard section | None | REGISTERED_ONLY |
| `table` | `field` | Detail-values table/source table preview do not consume this spec | None | REGISTERED_ONLY |
| `matrix_pivot` | `rows`, `columns`, `measure` | None | None | REGISTERED_ONLY |
| `heatmap` | `x`, `y`, `measure` | `heatmap` | None | PARTIAL_SUPPORT |
| `sankey` | `source`, `target`, `measure` | None | None | REGISTERED_ONLY |

`frontend/src/Dashboards.jsx:207-498` renders payload `chart_type` values `scatter`, `pie`, `donut`, `horizontal_bar`, `heatmap`, `combo`, `bar`, `line`, `histogram`, and `stacked_bar`. These are not the registry identifiers or semantic mapping contract. In particular, section placement for `treemap`, `funnel`, and map types does not add a renderer; `ChartCard` displays “No chartable values are available” when `chartPoints()` cannot render them.

## E. Backend-to-frontend adapter gaps

- The app has separate chart contracts: `ChartSpecificationRequest` permits four chart types; automatic dashboards emit a broader set of payload types; the training contract uses registry IDs and semantic mappings. No adapter translates registry fields into the frontend’s `title/chart_type/x_field/y_field/data` shape.
- The frontend can display multiple generic chart payloads, deterministic KPI metrics, warnings, and detail tables. `VisualizationCanvas` consumes artifacts built from structured results; `toVisualizationArtifact()` extracts existing charts/metrics/findings, not `visualization_specification`. Because Agent 3 currently returns no charts, it does not produce a visualization artifact. Evidence: `frontend/src/ConversationWorkspace.jsx:102-177`; `frontend/src/VisualizationCanvas.jsx`; `frontend/src/Dashboards.jsx:950-963`.
- `dashboard_insights.build_chart_spec()` and `automatic_dashboard` perform deterministic field checks/calculations. Keep those responsibilities in the backend; the model should choose/structure views, not compute metric values.
- A dashboard-level contract is still needed for multiple components, layout/order, unsupported requests, and shared warnings/provenance. The existing training schema is per visualization; `DashboardDefinitionRequest` has a separate chart-request/layout envelope.

## F. Training pipeline defects and dataset evidence

`qwen3_0_6b_final.pipeline.validate_output_contract()` validates the JSON Schema and registry ID only; it does not invoke `validate_visualization_spec()` (`pipeline.py:116-135`). `compile_visual_reconstruction()` also produces mappings that conflict with registry-required encodings (`:150-260`):

- KPI: emits `value`; registry requires `measure`.
- Scatter: emits `x`/`y`; registry requires `x_measure`/`y_measure`.
- Table/matrix: emits `fields`; registry requires `field` or `rows`/`columns`/`measure`.
- Other chart targets emit `values`; registry generally requires `measure` (and chart-specific encodings).
- It writes `power_bi_visual_type`, `source_visual_id`, `native_formatting_json`, and `missing_information` as configuration keys. The registry configuration allowlists do not define these keys.

This is confirmed without touching files: an in-memory `barChart` reconstruction compiled to `{"category":"region","values":"revenue"}` and passed `validate_output_contract()`, but registry-aware validation rejected it for missing `ranked_bar`’s `measure` encoding.

The separate training corpus has 24 examples (12 train, 6 validation, 6 evaluation) and 12 evaluation cases. Corpus examples pass the training validator and tests check unique IDs and template/scenario split separation. However, the corpus union lacks `kpi_scorecard`, `grouped_bar`, and `area_chart`; the 12-case evaluation set covers only 12 of 17 registry IDs. These data/evaluation contracts are not evidence of live application integration or model performance. `PACKAGE_ROOT` resolution is correct for the current package layout; the isolated visualization tests successfully load the registry.

## G. Files likely to change after approval

**Application:** `backend/app/agent/specialist_agents.py`, `business_intelligence.py`, `langgraph_orchestrator.py`, `runtime.py`, and the dashboard/API contract and adapter boundary in `backend/app/main.py`, `backend/app/dashboard_insights.py`, and/or `backend/app/agent/tools.py`. Frontend integration is likely limited to `frontend/src/Dashboards.jsx` and the existing artifact path in `ConversationWorkspace.jsx`/`VisualizationCanvas.jsx`. Add focused backend and frontend tests alongside those existing suites.

**Training, only after the runtime contract is stable:** `backend/training/finetuning/src/insightos_training/qwen3_0_6b_final/pipeline.py`, `src/insightos_training/visualization.py`, `visualization/output_schema.json`, registry/decision rules, and later-reviewed training/evaluation examples.

These are candidate files, not authorization to modify them.

## H. Recommended implementation order

1. Approve a minimal dashboard-level v1 envelope that reuses the registry’s per-visual spec where sufficient; explicitly define multi-component layout, provenance, warnings, and unsupported/fallback outcomes.
2. Implement backend schema + registry + real dataset-field/type validation and a deterministic adapter to the existing renderer payload. Reject invalid output rather than silently repairing it; derive all values from verified analytics results.
3. Update Agent 3’s bounded input and structured output, then validate before reporting completion or persisting a dashboard.
4. Connect validated payloads to existing frontend components; preserve existing saved dashboards, interactions, and deterministic generation.
5. Add focused mapping/configuration/fallback tests and end-to-end mocked-specialist tests.
6. Align the 0.6B compilation/validation pipeline and evaluation examples to the now-stable runtime contract; do not approve or train on the current draft corpus as part of this phase.
7. Verify renderer support per ID, run targeted and broader regressions, and only then consider live local-model acceptance.

## I. Risks and compatibility considerations

- Qwen3 0.6B is a candidate for a formatter-only role, not a validated structured visualization generator.
- Mapping a registry identifier to a similar renderer is insufficient: payload shape, field types, aggregation provenance, warnings, and unsupported fallbacks must also be verified.
- Preserve the distinct automatic-dashboard and saved analytics/forecast workflows; do not route their deterministic calculations through the model.
- Preserve source fingerprint, dataset/file ownership, and evidence checks in the existing graph.
- The current worktree was already dirty before this audit, including unrelated tracked changes and untracked reports/data. Those changes were left untouched; no application source file was modified by this audit.

## J. Targeted baseline tests

These are targeted baselines, not a full repository run:

| Command/scope | Result |
|---|---|
| Backend: model router, LangGraph orchestrator, agent runtime/API, automatic dashboard, dashboard insights/API | **162 passed**, 41 subtests passed; 666 deprecation warnings; 0 failures |
| Frontend: `Dashboards.test.jsx`, `ConversationWorkspace.test.jsx`, `DataWorkspace.test.jsx` | **43 passed** across 3 files |
| Finetuning: `test_visualization.py` | **18 passed** |
| Finetuning: `test_qwen3_0_6b_final.py` in the combined run | **1 passed, 8 failed** because required user-local Power BI extraction/archive files under `~/.cache/insightos/` are absent; no training was run |

The historical 880-backend/74-frontend counts in the prompt were not re-run as full suites and are not treated as current results. The pipeline failures are an environment/input availability blocker, not evidence that the application regression tests failed.

## Phase 0 conclusion

The repository has reusable building blocks—the registry v1, strict training-time validator, deterministic analytics, typed specialist handoffs, existing chart components, and evidence-aware LangGraph workflow—but they are not yet connected as a visualization-generation path. **Wait for explicit approval before starting Phase 1 or changing application code.**
