# InsightOS 2 Phase 1 Visualization Architecture Design

**Status:** Documentation-only design; no implementation authorized or performed  
**Repository:** `C:\Users\NITHIN\Desktop\InsightOs2`  
**Design basis:** Revalidated source and the Phase 0 audit in [INSIGHTOS_2_DASHBOARD_ARCHITECTURE_AUDIT.md](./INSIGHTOS_2_DASHBOARD_ARCHITECTURE_AUDIT.md)  
**Readiness verdict:** **NOT READY** for enabling Qwen3 0.6B visualization generation

## 1. Executive summary

InsightOS has three relevant, separate paths today: a deterministic automatic dashboard path entered directly from the conversation API; a LangGraph analytics path ending in Agent 3; and saved-report chart construction. The Qwen3 0.6B role is a candidate presentation model, but none of these paths currently consumes its visualization specification. The 17-entry training registry and its per-visualization schema are not an application runtime contract, adapter, or end-to-end capability.

The recommended direction is **Option C: one shared visualization-planning capability**, called from both:

1. The actual `automatic_chat_dashboard()` path, after the existing deterministic dashboard report has computed its metrics and charts.
2. Agent 3's existing LangGraph presentation path, after its existing evidence and deterministic-result checks.

The shared capability must use the existing `AgentModelRouter`, receive only bounded, verified analytics results and allowlisted field metadata, and return a strict, versioned plan. A deterministic backend validator and adapter—not the model—must attach provenance, preserve values, enforce registry semantics, and produce renderer payloads. Model/provider/configuration failure must leave the existing deterministic result usable and explicitly identify that the fallback was used.

This recommendation does **not** make Qwen3 0.6B production-ready. It remains marked `candidate`, and its registry entry declares only `text_generation`, not verified structured-output capability. No visualization ID currently has a complete spec-to-renderer application path with end-to-end tests. The training corpus/pipeline also has known contract alignment gaps. Do not expose an ID to the model until its validator, adapter, renderer, and tests are all complete.

### Decisions recommended for Phase 2 approval

| Decision | Recommendation |
|---|---|
| Integration point | Shared capability used by both the real chat dashboard path and Agent 3; do not implement only in the theoretical Agent 3 path. |
| Responsibility split | Deterministic analytics owns values, aggregations, filters, evidence, and provenance. The model may select and configure a view only from verified result candidates. |
| Contract | Add a strict dashboard-level v1 envelope around the existing per-visualization spec where that spec is sufficient. Keep model-authored fields separate from backend-owned status, warnings, and provenance. |
| Initial model exposure | None until the end-to-end support gate is met. Start with a small renderer-backed subset only after tests pass. |
| Fallback | Preserve the already-computed deterministic dashboard or verified analytics charts. Do not claim a table fallback is displayed until a generated-results table renderer actually exists. |
| Runtime | Reuse the configured role router, provider lifecycle, time budget, and telemetry. Do not construct a second hidden Ollama client or make visualization planning a prerequisite for dashboard creation. |
| Training | Do not promote current corpus or historical adapters. Align the training contract only after the runtime contract is approved and frozen. |

## 2. Scope, evidence, and repository paths inspected

This document records current behavior separately from proposed behavior. “Current” findings are supported by the paths below and the Phase 0 audit. New schema fields and flows shown later are proposals, not existing code.

### Primary application and contract paths

- `backend/app/agent/api.py` — authenticated conversation message handling and the direct automatic-dashboard branch.
- `backend/app/agent/automatic_dashboard.py` — `build_dashboard_report()` and `automatic_chat_dashboard()`, including deterministic metrics, charts, and provenance.
- `backend/app/agent/runtime.py` — `execute_agent_request()`, provider/router construction, graph result handling, and Agent 3 reporting.
- `backend/app/agent/specialist_agents.py` — `PresentationResult` and `run_presentation()`.
- `backend/app/agent/langgraph_orchestrator.py` — specialist graph sequencing and presentation node.
- `backend/app/agent/config.py` — model task budgets, timeout, retry, and output constraints.
- `backend/app/agent/model_router.py` — role selection, request bounds, lifecycle lock, total deadline, retry behavior, and telemetry.
- `backend/app/agent/model_registry.py` — model role eligibility and candidate status.
- `backend/app/dashboard_insights.py` — deterministic chart-spec construction from grouped analytics results.
- `backend/app/main.py` — `DashboardLayoutItem` and `DashboardDefinitionRequest`.
- `backend/training/finetuning/visualization/registry.json` — 17 visualization IDs, encodings, data types, configuration, cardinality, limitations, and fallback labels.
- `backend/training/finetuning/visualization/output_schema.json` — strict per-visualization schema v1.
- `backend/training/finetuning/src/insightos_training/visualization.py` — training-package registry and semantic validator.
- `backend/training/finetuning/src/insightos_training/qwen3_0_6b_final/pipeline.py` — training validation/compiler path.
- `frontend/src/Dashboards.jsx` — chart renderers and dashboard metric presentation.
- `frontend/src/ConversationWorkspace.jsx` — structured-result-to-artifact conversion.
- `frontend/src/VisualizationCanvas.jsx` — conversation artifact rendering.

The Phase 0 audit records its targeted test baselines and remaining test-environment limitation. Those baseline results are not represented here as newly run tests. This phase is documentation-only; no application, test, training, model, data, database, or Git changes were made for this document.

## 3. Revalidated current architecture

### 3.1 Current data flow

```mermaid
flowchart TD
    U[User request] --> API[Conversation API]
    API -->|dashboard intent + selected dataset| AD[automatic_chat_dashboard]
    AD --> LOAD[Owner-scoped verified table load]
    LOAD --> DET[build_dashboard_report: deterministic metrics and charts]
    DET --> SNAP[automatic_dashboard structured result / snapshot]
    SNAP --> CANVAS[ConversationWorkspace artifact]
    CANVAS --> RENDER[VisualizationCanvas / ChartCard]

    API -->|other assistant request| RT[execute_agent_request]
    RT --> ROUTER[AgentModelRouter and configured provider]
    RT --> GRAPH[LangGraph specialist workflow]
    GRAPH --> D1[Data Intelligence]
    D1 --> A2[Analytics decision]
    A2 --> ENGINE[Deterministic analytics engine]
    ENGINE --> EV[Evidence/result validation]
    EV --> P3[Agent 3 run_presentation]
    P3 --> TEXT[Status and non-numeric summary]
    TEXT --> CHAT[Conversation response]

    API -->|saved report request| REPORT[dashboard_insights.build_chart_spec]
    REPORT --> SAVED[Saved analytics dashboard]
    SAVED --> RENDER

    TRAIN[Training registry/schema/validator] -. no runtime adapter .-> P3
    TRAIN -. no runtime adapter .-> DET
```

### 3.2 Actual dashboard-generation path

`backend/app/agent/api.py` checks dashboard intent, reserves dashboard quota, and directly calls `automatic_chat_dashboard()` when eligible. `execute_agent_request()` is used only if that direct branch does not produce an outcome. `automatic_chat_dashboard()` loads the selected owner-scoped table and calls `build_dashboard_report()`. The report computes metrics and charts deterministically and includes source identifiers and source/artifact SHA-256 values in provenance. This route bypasses the specialist graph and therefore does not call Agent 3 today.

This is the critical integration constraint: adding a visualization specification only to `run_presentation()` would not enable Qwen3 0.6B for the common automatic dashboard flow.

### 3.3 Agent 3 path

The LangGraph path runs deterministic analysis and evidence checks before `run_presentation()`. The current presentation prompt asks for status and, for non-univariate results, a short non-numeric summary. `PresentationResult.visualization_specification` is optional, but the model output type does not request it and `run_presentation()` returns it unset. Agent 3 currently reports and formats verified output; it does not select or materialize visualizations.

Qwen3 0.6B is eligible only for `insights_visualization` and is marked `candidate` in `backend/app/agent/model_registry.py`. Its declared capability is `text_generation`; structured-output suitability for this role is not verified. Do not assign it orchestration, analytic computation, numeric claims, or data transformation.

### 3.4 Existing contract boundary gaps

- The training schema describes one visualization; the application needs a bounded multi-component dashboard envelope.
- The saved-report API uses `ChartSpecificationRequest` with `bar`, `line`, `scatter`, and `pie`; automatic dashboards emit a different, broader renderer payload.
- The frontend expects payload fields such as `title`, `chart_type`, `x_field`, `y_field`, and `data`. It does not consume registry IDs or `visualization_specification`.
- The training registry is stored within `backend/training/finetuning`; no application runtime import/adapter currently connects it to these paths. Runtime packaging and single-source-of-truth ownership must be resolved before implementation.
- Training `validate_output_contract()` checks JSON Schema and registry ID but does not invoke registry-aware semantic validation. The reconstruction compiler emits role names that can conflict with registry-required names (for example `values` instead of `measure`, and `x`/`y` instead of `x_measure`/`y_measure` for scatter).

## 4. Proposed architecture

### 4.1 Proposed shared path

```mermaid
flowchart TD
    USER[User dashboard request] --> CHAT[Conversation API]
    CHAT --> DET[Existing automatic_chat_dashboard and deterministic report]
    DET -->|verified metrics, charts, result metadata| VP[Shared visualization planner]
    VP --> ROUTER[Existing AgentModelRouter: insights_visualization]
    ROUTER --> MODEL[Qwen3 0.6B candidate, only if configured and enabled]
    MODEL --> PLAN[Strict model plan: IDs, mappings, presentation options]
    PLAN --> VALIDATE[Deterministic schema + registry + result validation]
    VALIDATE --> ADAPTER[Deterministic adapter]
    ADAPTER --> FINAL[Application envelope: payloads + backend provenance/warnings/status]
    FINAL --> ARTIFACT[Existing conversation artifact / dashboard renderer]

    USER2[Analytics request] --> GRAPH[Existing LangGraph]
    GRAPH --> ORCH[Orchestrator and specialist workflow]
    ORCH --> ENGINE[Existing deterministic analytics engine]
    ENGINE --> EVIDENCE[Existing evidence and source validation]
    EVIDENCE --> VP

    VP -->|provider/model/schema/semantic failure| FALLBACK[Keep verified deterministic baseline; attach explicit warning]
    FALLBACK --> ARTIFACT
```

This shared service is a design boundary, not a claim that a service or factory already exists. The normal chat-dashboard route should continue to compute its existing deterministic result first, then optionally call the planner. The planner must not force that request through the orchestrator or Analytics specialist as part of this phase. The analytics graph should pass its already-validated engine result to the same planner from Agent 3.

The shared capability should return a typed result that distinguishes:

- validated model plan successfully adapted;
- partial plan with one or more valid components and explicit omissions;
- deterministic baseline used because model/configuration/output/semantic validation failed;
- blocked result only when no safe existing result can be shown.

Do not treat “the model responded” or “the JSON parsed” as success.

### 4.2 Integration option comparison

| Option | Benefits | Risks and mismatch | Assessment |
|---|---|---|---|
| A. Implement only in `automatic_chat_dashboard()` | Directly affects the user-visible shortcut; low initial wiring cost. | Agent 3 remains unrelated; validation/adapter logic can diverge from the graph; future path parity is harder. | Better than theoretical-only integration, but not the recommended end state. |
| B. Implement only in Agent 3 / LangGraph | Uses the existing specialist role, evidence references, and graph sequence. | Does not affect the direct automatic-dashboard route, which bypasses the graph. It fails the actual dashboard-generation requirement. | Reject as the sole integration. |
| C. Shared planner called from both paths | One contract, router policy, validator, adapter, error/fallback behavior, and tests; reaches both actual call paths. | Requires an explicit way for the direct API branch to reuse request-scoped router/provider dependencies; risks duplicate inference if summary and planning are implemented as separate calls. | **Recommended.** Keep one planner invocation per eligible result and preserve each path's deterministic behavior. |

### 4.3 Router, lifecycle, timeout, and retry requirements

`execute_agent_request()` constructs `AgentModelRouter` with selected settings/provider, workflow token budget, telemetry, lifecycle management, and account ownership. The direct automatic dashboard branch currently does not construct or receive this router. Phase 2 must create a shared, request-scoped dependency boundary or inject the router into the planner without making a second provider client or bypassing the router. Provider setup failure must be handled as a planner-unavailable condition, not a failure of deterministic dashboard generation.

The current router:

- selects the model by role (`insights_visualization`) and resolves task budgets;
- caps request timeout to the lower of configured timeout and task-profile timeout;
- constrains output tokens and context;
- uses a provider-generation lock and a total request deadline;
- retries only retryable provider errors, within the same total deadline and configured maximum attempts; and
- records request telemetry.

Current configuration defaults include 30 seconds for `INSIGHTOS_LLM_TIMEOUT_SECONDS`, two provider attempts (maximum three), and exponential retry delay beginning at 0.25 seconds with a 2-second cap. The `presentation` task budget is 20 seconds and 1,024 output tokens. The router's total deadline includes attempts and retry sleeps. The design should use this existing budget/telemetry behavior; it should not add an independent unbounded retry loop. A stricter per-feature timeout may be recommended during implementation, but it must be a conscious settings decision rather than an invented assumption.

The direct dashboard endpoint must remain usable with provider `none`, missing Ollama, missing role model, model cooldown, malformed output, or planner timeout. A feature flag/rollout gate is recommended until acceptance tests pass. A disabled or unavailable planner should return the deterministic baseline with a visible warning/status and appropriate error telemetry.

## 5. Canonical contract proposal

### 5.1 Contract ownership and boundary

Use one dashboard-level contract, named here **`insightos.dashboard_visualization_plan` v1**. This name is proposed. Embed the existing `visualization-spec-v1` per-visual object only after its schema/registry alignment issues are fixed. The runtime contract should be the source of truth consumed by:

1. model response parsing;
2. strict structural validation;
3. per-ID registry semantic validation;
4. deterministic renderer adaptation; and
5. frontend/backend contract tests.

The training pipeline should consume the same approved contract or a deliberately generated compatible schema. Do not maintain an undocumented second schema or duplicate registry. Since the current registry is under the training package and no active runtime adapter uses it, decide during Phase 2 whether it can be packaged as a shared dependency or should move into an explicitly shared runtime contract package. Do not assume the runtime can import training-package files safely.

### 5.2 Model input

The planner input should be bounded and purpose-limited. Include only:

- a short user objective and presentation context;
- an opaque list of available result references generated by the backend;
- each result's verified dimensions, metric names, field types, row/category counts, and allowed value range/shape metadata;
- existing deterministic KPI/chart candidates and their safe display options, where available;
- supported visualization IDs for this request, not the full registry by default;
- each exposed ID's required/optional roles, accepted field types, configuration allowlists, cardinality limits, limitations, and fallback semantics;
- bounded evidence/result references for backend selection; and
- constraints such as maximum components, layout bounds, and “do not calculate or alter values.”

Do not send full raw datasets or unnecessary raw rows. The model must select only from supplied opaque result references and exact field names. Every field reference and result reference in its output must be checked against the supplied allowlist. The backend retains original analytics values, warnings, evidence, source fingerprints, and dataset/file ownership.

### 5.3 Model response shape

The model response should contain only proposed visualization choices and presentation options:

```json
{
  "contract_version": 1,
  "components": [
    {
      "result_reference": "result-1",
      "specification": {
        "schema_version": 1,
        "visualization_id": "ranked_bar",
        "purpose": "Compare verified revenue across regions.",
        "data_mappings": {
          "category": "region",
          "measure": "revenue"
        },
        "aggregation": {
          "references": [
            {"field": "revenue", "operation": "sum"}
          ]
        },
        "configuration": {
          "orientation": "horizontal",
          "sort": "descending"
        },
        "formatting": {
          "number_format": "currency",
          "currency": "USD",
          "decimal_places": 0
        },
        "legend": {"visible": false, "position": "none"},
        "tooltip": {
          "enabled": true,
          "fields": ["region", "revenue"],
          "show_aggregation": true
        },
        "layout": {
          "width": 640,
          "height": 360,
          "title": "Revenue by region",
          "subtitle": null
        },
        "accessibility": {
          "text_alternative": "Horizontal bars compare verified revenue for each region.",
          "color_mode": "color_with_labels",
          "keyboard_interaction": true
        },
        "rationale": "A ranked comparison is appropriate for the verified regional totals.",
        "fallback": false
      }
    }
  ],
  "layout": [
    {"chart_index": 0, "x": 0, "y": 0, "width": 12, "height": 6}
  ],
  "unsupported_requests": []
}
```

The values above are illustrative only; they are not claims about a current dataset. The field names, result reference, and aggregation must be supplied by an actual verified engine result and pass deterministic checks.

Contract rules:

- `contract_version` is fixed and strictly validated; unknown versions fail closed to deterministic fallback.
- `components` is bounded by the existing eight-chart limit. Each result reference must be supplied by the backend. The backend assigns component identity after validation; model-generated IDs are unnecessary.
- Each `specification` uses `schema_version: 1`, a registry ID, exact registry role keys, and only approved configuration options. The category is derived from the registry; the model does not assert it.
- `layout` reuses the existing `DashboardLayoutItem` fields (`chart_index`, `x`, `y`, `width`, `height`) and constraints, including 12-column bounds, unique placement, and no overlap.
- `unsupported_requests` is a bounded list with machine-readable reason codes such as `unsupported_visualization`, `insufficient_verified_data`, or `ambiguous_field_mapping`. It must not be a free-form route to execute arbitrary analytics.
- Do not let a `fallback` flag bypass required field, type, cardinality, provenance, or renderer validation.
- The planner may choose only values already present in verified result data. `aggregation.references` describes/cross-checks an operation already executed by the deterministic engine; it must never instruct the model or adapter to recompute or reinterpret data.
- Backend-owned status, warnings, provenance, evidence references, and fallback outcome are not model-authored fields.

### 5.4 Validated application envelope

After validation, the backend should produce a distinct application-owned result, conceptually:

```json
{
  "contract_version": 1,
  "status": "completed",
  "components": [
    {
      "result_reference": "result-1",
      "specification": {"visualization_id": "ranked_bar"},
      "render_payload": {
        "title": "Revenue by region",
        "chart_type": "horizontal_bar",
        "x_field": "region",
        "y_field": "revenue",
        "data": {
          "labels": ["North", "South"],
          "series": [
            {"name": "revenue", "values": [120.0, 95.0]}
          ]
        },
        "warnings": []
      }
    }
  ],
  "layout": [
    {"chart_index": 0, "x": 0, "y": 0, "width": 12, "height": 6}
  ],
  "provenance": [
    {
      "result_reference": "result-1",
      "dataset_id": 41,
      "file_id": 73,
      "source_fingerprint": "backend-derived-fingerprint"
    }
  ],
  "warnings": [],
  "fallback_used": false
}
```

This application envelope is a design sketch, not an existing API. It should retain the actual validated provenance structure used by the source path rather than inventing a new fingerprint or copying untrusted values from the model. `status` should reuse existing application outcomes where feasible (`completed`, `partial`, `blocked`, `unsupported`) and be set by the backend. Warnings must preserve deterministic-engine warnings and append validation/fallback warnings; model output cannot remove, rewrite, or suppress them.

The rendering payload should conform to the renderer that consumes it. Where possible, reuse existing shapes from `automatic_dashboard.py`, `dashboard_insights.py`, and `ChartCard`. Do not treat the sample as a new persistence schema without reviewing compatibility and migration implications.

### 5.5 Cardinality and validator correction requirements

The existing schema has `additionalProperties: false` and does not declare a top-level `cardinality` property. The training validator contains optional cardinality checking when a cardinality object is present. Therefore a model-authored cardinality claim cannot be accepted by the current schema, and must not be trusted as proof even if the schema later changes.

The runtime validator should compute cardinalities from verified result rows (distinct category/series counts, time-point count, number of measures) and enforce each registry limit. The model should not self-report cardinality. The validator must also require known field types for all typed encodings, reject missing required roles even when fallback is requested, validate all mappings against the selected result, and validate renderer-specific constraints before the adapter creates output.

## 6. Per-ID support and eligibility matrix

The registry entries and encoding keys below are from `backend/training/finetuning/visualization/registry.json`. “Current renderer equivalent” means a similar frontend renderer may exist; it does **not** mean the registry ID is integrated. At present, **no ID is eligible for model output** because the end-to-end application validator/adapter path and its tests are missing. The “Future gate” column describes the specific work required before a model may select that ID.

| ID / category | Required mappings | Optional mappings | Registry fallback | Current renderer equivalent | Future gate before model eligibility |
|---|---|---|---|---|---|
| `kpi_scorecard` / KPI | `measure` (numeric) | `target` (numeric) | `table` | Deterministic snapshot `MetricCard`; it is not driven by a registry spec. | Adapt only an existing verified metric and any verified target; test units/format and metric fidelity. |
| `ranked_bar` / comparison | `category` (string/category), `measure` (numeric) | `color` (string/category) | `table` | `horizontal_bar` and generic bar payloads. | Map exact roles to renderer fields; test ranking order, categories, numeric values, and category limit. |
| `grouped_bar` / comparison | `category`, `measure`, `series` | `color` | `table` | Multi-series `bar` payload. | Test category/series mapping, series labels/values, cardinality, and legend behavior. |
| `line_chart` / time series | `time` (date/datetime), `measure` | `series` (string/category) | `table` | `line`. | Preserve chronological order and engine granularity; reject unordered categorical axes. |
| `area_chart` / time series | `time`, `measure` | `series` | `line_chart` | No area renderer found. | Implement/test true area semantics or apply the explicit line fallback only when the validated request allows it; otherwise keep baseline. |
| `donut_chart` / composition | `category`, `measure` | None | `table` | `donut`. | Enforce category cap, nonnegative values, valid total, and text values/percentages. |
| `stacked_bar` / composition | `category`, `measure`, `series` | None | `table` | `stacked_bar`. | Test additive semantics, series/category cardinality, normalization, labels, and totals. |
| `histogram` / distribution | `measure` (numeric) | `bins` (integer) | `box_plot` | `histogram`. | Require deterministic precomputed bins/frequencies and disclose sample count/bin choice; do not ask the model to bin raw values. |
| `box_plot` / distribution | `measure` | `category` | `table` | No box-plot renderer found. | Implement a renderer over deterministic quartiles/outliers and test distribution summaries before exposure. |
| `scatter_plot` / relationship | `x_measure`, `y_measure` (numeric) | `color`, `size` | `table` | `scatter`. | Map registry keys to frontend point payload; verify finite pairs, point limits, and sample count. |
| `map_symbol` / geospatial | `geography`, `measure` | `color` | `table` | No map renderer found. | Resolve/validate geography and map renderer semantics; unresolved region names must not be plotted as locations. |
| `treemap` / hierarchical | `hierarchy`, `measure` | `color` | `table` | No treemap renderer found; section placement alone is not rendering. | Establish verified hierarchy and deterministic values; implement accessible renderer and tests. |
| `funnel` / funnel | `stage`, `measure` | None | `table` | No funnel renderer found; section placement alone is not rendering. | Verify ordered stages and non-increasing conversions; add renderer and invalid-stage tests. |
| `table` / table | `field` | `measure` | `table` | `DatasetTablePreview` reads source data; dashboard detail tables are not a generic generated-result table. | Add or generalize a bounded table renderer over verified result rows; do not treat source preview as the fallback. |
| `matrix_pivot` / table | `rows`, `columns`, `measure` | None | `table` | No matrix/pivot renderer found. | Produce a deterministic pivot result and add accessible bounded matrix rendering. |
| `heatmap` / relationship | `x`, `y`, `measure` | None | `table` | `heatmap`. | Verify a complete 2-D result grid, cell bounds, missing-cell semantics, and color legend. |
| `sankey` / flow | `source`, `target`, `measure` | `color` | `table` | No Sankey renderer found. | Verify source-target flow values and cycles/limits; add renderer and text-equivalent tests. |

The registry fallback labels are not sufficient to guarantee a usable fallback: `table` is not currently a generic renderer for generated analytics results, and `histogram` falls back to `box_plot`, which also lacks a renderer. Until a declared fallback is fully implemented and tested, use the preexisting deterministic dashboard/chart baseline. If there is no safe baseline, return an explicit blocked/unsupported state rather than a success-shaped empty chart.

## 7. Deterministic adapter design

The adapter is a trust boundary. It should be a pure, deterministic conversion from a validated plan plus verified engine results to existing application rendering payloads.

### 7.1 Adapter input

- Strictly parsed model plan with version and bounded component count.
- Exact registry entry for each visualization ID.
- The original verified result object(s) selected by allowlisted result reference.
- Authoritative field metadata derived from the selected engine result (name, semantic role, type, nullability/cardinality as known).
- Original analytics warnings, evidence/provenance, and deterministic baseline charts/metrics.
- Existing frontend contract bounds (including chart points/series and dashboard layout constraints).

### 7.2 Adapter checks and transformations

1. Reject unknown schema/contract versions and extra properties.
2. Resolve each result reference only through a backend-owned map; reject unknown or cross-source references.
3. Validate registry ID, required/optional encoding keys, accepted types, field membership, configuration allowlist, and actual cardinality from result values.
4. Verify any aggregation reference against the recorded deterministic operation; do not execute or recompute aggregation.
5. Verify the selected data are already present in the deterministic result and can be represented in the target renderer's data shape.
6. Map registry IDs to renderer payload types only where semantics are equivalent and explicitly approved. Example: `ranked_bar` may map to `horizontal_bar`; this is not an alias until value/order tests pass.
7. Preserve every numeric value exactly as produced by the engine (subject only to safe JSON serialization already used by the application). Do not calculate labels, summaries, metrics, or comparisons with the model.
8. Apply strict bounds, finite-number checks, null handling, safe labels, layout validation, and no-overlap checks before rendering.
9. Attach original provenance/evidence/warnings from the selected result. Never accept provenance or evidence claims from the model.
10. Produce a final result with explicit validated/fallback/partial status and bounded warnings.

### 7.3 Errors and fallback

Reject and record a machine-readable reason for malformed JSON, unknown IDs, unsupported role keys, missing required mappings, unknown fields, type mismatch, unknown aggregation, invalid configuration, exceeded cardinality, mismatched result reference, unsupported renderer, invalid layout, oversized output, or failure to serialize finite data.

For a failed model plan:

- retain the original deterministic dashboard result or already-verified analytics chart payloads;
- add a visible warning that AI visualization planning was unavailable or rejected, without implying the deterministic result is model-generated;
- record the failure stage/code and model/router telemetry without logging raw dataset rows, secrets, or full sensitive prompts;
- do not silently repair invalid mappings or switch to an unimplemented registry fallback; and
- do not retry at the planner layer beyond the existing router's bounded retry policy.

For a single invalid component in a multi-component plan, the preferred behavior is to discard the invalid plan as a whole unless the application can prove independent components and provenance. Partial display is permitted only with explicit component-level validation and a user-visible warning; it must never imply that rejected components were checked.

## 8. Expected input/output examples

### 8.1 Verified result supplied by the backend

Illustrative only:

```json
{
  "result_reference": "result-1",
  "dimensions": [{"name": "region", "type": "category"}],
  "metrics": [{"name": "revenue", "type": "number", "operation": "sum"}],
  "results": [
    {"region": "North", "revenue": 120.0},
    {"region": "South", "revenue": 95.0}
  ],
  "warnings": [],
  "provenance": {
    "dataset_id": 41,
    "file_id": 73,
    "source_fingerprint": "backend-derived-fingerprint"
  }
}
```

The model may select `ranked_bar`, `region`, and `revenue` only if those identifiers are included in the bounded planner input and pass registry checks. The values `120.0` and `95.0` remain engine-owned.

### 8.2 Adapted renderer payload

```json
{
  "title": "Revenue by region",
  "chart_type": "horizontal_bar",
  "x_field": "region",
  "y_field": "revenue",
  "data": {
    "labels": ["North", "South"],
    "series": [{"name": "revenue", "values": [120.0, 95.0]}]
  },
  "warnings": []
}
```

The adapter must derive this payload from the verified result and accepted spec. It must not accept values in the model response or recompute regional revenue.

### 8.3 Model/provider failure

If Ollama is unavailable or the model output fails validation, retain the original automatic dashboard charts and metrics and return a warning such as “AI visualization planning was unavailable; the verified deterministic dashboard is shown.” This wording is illustrative. The status/telemetry should identify the actual failure code. The API should not convert planner failure into a claim that the deterministic computation failed.

## 9. Integration and user-visible behavior

### Normal chat dashboard

1. Keep current authorization, quota reservation, source loading, deterministic metrics/charts, and provenance.
2. After `build_dashboard_report()` returns, pass only its bounded verified result/candidate metadata to the shared planner.
3. If planning is disabled/unavailable/invalid, return the existing report unchanged except for an explicit warning/status.
4. If planning succeeds, use the deterministic adapter and existing conversation artifact path; keep all metrics/findings/warnings and attach the original source provenance.
5. Avoid a second planner call for a summary. Reuse a single structured plan result and derive any non-numeric presentation text through existing deterministic text or a separate already-existing Agent 3 call only when the request path actually uses it.

### LangGraph Agent 3

1. Preserve the existing source fingerprint, dataset/file, evidence-reference, operation, and deterministic engine checks.
2. Extend the bounded presentation input with verified result candidates and supported IDs/field metadata.
3. Have Agent 3 call the same planner contract/service and return the validated plan result to runtime; keep the existing summary and no-unverified-numeric-claim rules.
4. The graph must not mark the visualization as completed until semantic validation and adaptation succeed.
5. If planning fails, preserve verified analytics output and surface its warning. Do not cause a valid analytics result to become a failed workflow solely because a presentation model failed.

### Saved analytics reports

Do not silently migrate the separate saved-report `ChartSpecificationRequest` or persisted dashboard format as a side effect. First decide whether the adapter should be called when these reports are created, or whether the initial scope is limited to conversation dashboards and Agent 3 artifacts. Any persistence/schema migration requires separate approval and compatibility tests.

## 10. Tests and acceptance criteria

These are proposed gates; no tests were added or run in this documentation phase.

### Contract and validator

- Valid v1 single- and multi-component plans parse; unknown version, extra keys, wrong types, excess components, and malformed layout reject.
- Every one of the 17 registry IDs has a registry contract test for exact required/optional role names, accepted types, configuration allowlist, and declared fallback.
- Missing required encodings reject even if `fallback` is true.
- Unknown result references, unknown fields, incompatible field types, duplicate mappings where prohibited, invalid configuration, aggregation mismatch, and actual cardinality violations reject.
- A model-supplied cardinality claim is ignored/rejected; cardinality is calculated from verified result values.
- Provenance, evidence references, warnings, metrics, and numeric output are retained from deterministic backend data and cannot be removed or replaced by model output.

### Adapter and renderer

- Each ID exposed to the model has a golden mapping test from verified result to the exact renderer payload, including missing/null values, empty result, finite-number constraints, ordering, and bounds.
- Unsupported IDs cannot be emitted as if renderable. Declared fallback is accepted only when the fallback has an end-to-end renderer and the request's data meets its semantic rules.
- Existing renderer contract remains backward-compatible for saved dashboards and historic conversation artifacts.
- KPI values, chart values, labels, warning order, source refs, and source fingerprint match deterministic fixtures exactly.
- Generic table fallback tests use generated analytics output, not the source-data preview component.

### Runtime and application integration

- The real `automatic_chat_dashboard()` route invokes the shared planner once when enabled and uses the same deterministic baseline when disabled or on provider/model/validation failure.
- The normal route is tested with provider `none`, Ollama unavailable, malformed JSON, schema error, semantic error, timeout, retryable provider error, and valid response.
- Agent 3 uses the same contract and adapter while preserving evidence, workflow status, and numeric-claim validation.
- Shared router lifecycle, role selection, timeout, total deadline, retry count, telemetry, account ownership, and resource cleanup are covered.
- No dashboard request invokes model computation for analytics, changes deterministic values, or drops warnings/provenance.
- Tests explicitly confirm the API path's dashboard shortcut does not require the LangGraph path to succeed.

### Model acceptance and release gates

- Do not enable a model ID until its contract, semantic validator, adapter, frontend renderer, and end-to-end tests all pass.
- Run structured-output tests on the exact local Ollama model/configuration intended for deployment; do not infer capability from a model tag or parameter count.
- Evaluate representative accepted and adversarial prompts against the role's intended presentation-only responsibility; include field substitution, unsupported chart request, missing evidence, unsupported numeric claim, and malformed structured output.
- Require human review of evaluation data and explicit approval before training; current draft corpus or historical artifacts are not approval.
- Preserve a kill switch and verified deterministic fallback in the release plan.

## 11. Phase 2-9 roadmap

The following is a proposed sequence, not authorization to begin implementation.

| Phase | Objective | Exit gate |
|---|---|---|
| 2. Contract and registry ownership | Approve the dashboard envelope, strict model response subset, backend-owned metadata, versioning, and single canonical runtime/training registry location. Resolve cardinality and fallback rules. | Contract review accepted; schema and registry semantics are unambiguous; compatibility scope approved. |
| 3. Shared runtime boundary | Add a request-scoped planner invocation boundary reused by the direct dashboard route and Agent 3; reuse `AgentModelRouter` and existing budgets/lifecycle. | Unit tests prove same router policy and one planner call per path; provider failure cannot break deterministic baseline. |
| 4. Deterministic semantic validator | Enforce role names, types, allowlists, references, measured cardinality, aggregations, layout, and warnings/provenance ownership. | Negative tests reject malformed, unsupported, or misleading specs; no fallback bypass. |
| 5. Deterministic adapter | Convert only verified results into existing renderer payloads and produce backend-owned statuses/warnings/provenance. | Golden value-preservation tests pass for each initially enabled ID. |
| 6. Frontend and actual-path integration | Connect the validated result to existing `ConversationWorkspace`, `VisualizationCanvas`, and dashboard renderer. Add missing renderers only when explicitly selected and tested. Keep direct chat dashboard behavior covered. | End-to-end mocked tests cover actual chat shortcut and Agent 3; old dashboards/artifacts remain compatible. |
| 7. Training contract alignment | Update the 0.6B compiler, schema validation, manifests, and examples to the approved runtime contract. Resolve mismatched keys (`values`, `value`, `x`/`y`) and configuration leakage. | Corpus records pass both structural and registry semantic validators; human review/approval is independently documented. |
| 8. Offline evaluation and model acceptance | Build responsibility-aligned held-out cases and test exact Ollama structured-output behavior, fallback behavior, and regression fixtures. | Reviewed evaluation report, exact acceptance thresholds approved by owner, and no unverified model claims. |
| 9. Gated rollout | Enable only approved IDs/model/config behind a feature gate; monitor structured-output errors, latency, fallback rate, and renderer errors; retain deterministic kill-switch. | Owner approves measured results and rollback plan before broader enablement. |

## 12. Blockers, risks, and unresolved decisions

### Blockers

1. **No runtime producer/consumer path:** `visualization_specification` is optional but unused, and the normal dashboard route bypasses Agent 3.
2. **No canonical application envelope:** the training schema represents one visual, not a bounded dashboard with layout, unsupported outcomes, warnings, and provenance.
3. **No runtime validator/adapter:** training validation is not part of the application call path.
4. **No complete ID support:** renderer equivalences are not end-to-end registry support; multiple registered visualizations have no renderer.
5. **Fallback gap:** the registry frequently names `table` fallback, but no generic generated-result table renderer consumes that contract.
6. **Semantic-validation mismatch:** training compiler keys do not consistently match registry-required roles; schema-only validation has allowed invalid training reconstructions.
7. **0.6B acceptance not established:** model is `candidate`, declares `text_generation`, and structured visualization output is unverified.
8. **Training/evaluation limitations:** the Phase 0 audit found a small corpus and incomplete registry-ID evaluation coverage; current data are not an approved training set.
9. **Router reuse from direct path:** automatic dashboard currently has no router dependency; implementation must avoid duplicate provider lifecycle or a separate policy path.

### Decisions requiring explicit approval

- Whether Phase 1 implementation scope includes only conversation automatic dashboards and Agent 3 artifacts, or also saved-report creation/persistence.
- Whether renderer gaps (area, box plot, map, treemap, funnel, generated table, matrix, Sankey) are in scope or should remain unsupported.
- Where the single canonical registry/schema should live and how runtime packaging shares it with training.
- Which IDs may be initially exposed after end-to-end support; current recommendation is to expose none until individually gated and tested.
- Whether provider `none` is expected in normal deployment; the design supports it by falling back to deterministic output.
- Which reviewed evaluation thresholds and human approval process will authorize Qwen3 0.6B.
- Any changes to saved dashboard persistence or migration policy.

### Technical risks

- Small-model JSON failure or schema drift can produce plausible but invalid visual instructions.
- A renderer alias can change semantics (for example area-to-line or ranking-to-bar) even when its payload is syntactically valid.
- Model output may claim field relationships or aggregations not present in the deterministic result unless exact references are checked.
- Dashboard fallback can be misleading if the UI does not distinguish an AI-selected plan from deterministic baseline output.
- Registry duplication between runtime and training can drift and invalidate examples or deployed behavior.
- Sending raw dataset content to a presentation model increases exposure without being necessary for a result-selection role.

## 13. Final recommendation and stop point

**Recommendation:** Approve Option C as the architecture direction, with the direct `automatic_chat_dashboard()` path as an explicit required integration target and the existing Agent 3 graph as the shared second caller. Keep deterministic analytics authoritative. Introduce a versioned dashboard envelope, strict result-bound validation, deterministic adapter, and explicit backend-owned fallback/provenance. Reuse the current router and its total deadline/retry policy. Do not enable Qwen3 0.6B or any registry ID until end-to-end support and model acceptance gates pass.

**Current readiness:** **NOT READY** for model-generated visualization. The deterministic automatic dashboard and existing analytics/chart paths remain usable independently and must remain so.

**Phase boundary:** This document completes Phase 1 design only. No Phase 2 implementation, source/schema/test/training changes, model evaluation, dependency installation, database operation, deployment, or Git operation was performed. Stop here and wait for explicit review and approval before implementation.
