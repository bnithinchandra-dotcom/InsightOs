# Automatic dashboard readiness

## Existing components

Use the existing ingestion metadata, profile, normalization, quality reports, EDA, schema analysis and multi-dataset analytics as the data plane. `schema_architect.py` provides source relationships and dimensional-model evidence. The existing report endpoints, dashboard definition model, dashboard save paths, chart specification types and visualization workspace already support display and storage. `dashboard_insights.py` and assistant specialist plans are natural inputs to a proposal.

## Proposed workflow

1. Accept a ready dataset and explicit file/table scope. Pin an input manifest containing source checksums, table indices, schema and normalized artifact identities.
2. Resolve persisted profiling and quality artifacts and surface blockers such as ambiguous types, invalid denominators and high null coverage. Run only required operations through their existing execution paths.
3. Use schema analysis to identify grain, dimensions and candidate keys. Require relationship and fan-out validation before joining. Use star or snowflake layouts only when supported by relationships and grain.
4. Select eligible KPI definitions and chart specifications. Each KPI needs source columns, aggregation, filter, unit, null policy, denominator where applicable, grouping and provenance. Bound chart cardinality and use existing chart encodings.
5. Compute each metric in the deterministic analytics layer. Validate result evidence, chart encodings, temporal grouping, join behavior and layout. Report failed or partial charts individually.
6. Present an editable preview with evidence and warnings. Save approved definitions through existing owner-scoped dashboard persistence. Mark results stale when the pinned source changes.

## Requirements and gaps

- **API.** Define a versioned proposal and validation contract with input manifest, idempotency key and per-stage outcomes. Use the existing workflow ledger for long runs and recovery. Support explicit cancellation where engines allow it. Persist dashboard state only after authorization and preview approval.
- **Frontend.** Reuse dashboard editing and visualization. Add dataset and table selection, candidate KPI review, quality or stale-source warnings, and visible validation status. Keyboard, mobile and empty-state acceptance belong in feature testing.
- **AI.** Suggest metric candidates, chart mappings, layout and explanatory text. Use typed structured output with an allowlisted capability catalog and bounded context. All values and derived comparisons come from deterministic runs and claim validation.
- **Performance.** Reuse verified artifacts by identity, bound rows, joins, series and model tokens, and keep one generation active. Establish benchmark limits on representative small and large fixtures before choosing rollout defaults.
- **Security.** Require authenticated ownership and dataset permission checks at proposal, execution, recovery, render, export and save. Revalidate any persisted inputs against the caller. Keep aggregate evidence scoped to the same resources. Add two-user isolation and stale-source tests before release.

The missing feature is coordinated dataset-to-dashboard proposal, validation and approval. This phase produced the design only.
