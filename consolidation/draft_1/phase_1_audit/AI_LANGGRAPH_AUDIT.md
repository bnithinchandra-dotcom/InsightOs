# AI and LangGraph audit

Audit date: 2026-12-16. Current checkout; audit only.


Preserved assignments: `qwen3:8b` orchestration; `qwen3:4b-instruct` data intelligence/analytics evidence; `qwen3:0.6b` presentation. No downloads, training, adapters, promotions, configuration edits or generated training datasets.

Assigned tags were listed by native Ollama `/api/tags`. Configured `.env` endpoint `host.docker.internal:11434` was unreachable natively; loopback answered. Native process allowlisted provider configuration was empty; local_runner does not load .env. Docker Compose and native configuration must be distinguished.

MODEL_DIAGNOSTIC.json uses a labelled process-only loopback override. Actual `runtime.execute_agent_request` 8B general question timed out after 46.775 s with provider_timeout. Actual 4B role-router transport timed out after 32.533 s. Actual 0.6B role-router returned READY in 4.410 s. The smaller prompts test transport only, not specialist semantics. Model tag availability and READY do not establish chart correctness. Available RAM/resource contention/cold loads are suspected contributors, not established timeout causes or quality scores.

| Required scenario | Actual control evidence | Acceptance |
|---|---|---|
| General question | Python runtime direct response path | Diagnostic timeout; no useful answer accepted |
| Dataset exploration/EDA/analytics | tools, specialist graph and deterministic execution gate | Implemented; live data workflow blocked |
| Clarification/missing dataset | runtime context/input validation | Source/tests; live semantics unverified |
| Cleaning | plan/confirmation tools and persisted plans | Live approval/rejection unverified |
| Visualization | 0.6B planner, candidates, schema/evidence validators, renderer | No live data-to-chart acceptance |
| Follow-up | conversation records, selected context, graph state | Conversation reload passed; semantic continuity unverified |
| Invalid request/tool failure | contracts, budgets, failure exits, final-response policy | Component cases only; restart/retry integration needed |
| Model unavailable | ProviderError normalization | Actual component error path and diagnostic timeout observed |
| Conflicting/insufficient evidence | evidence/reference/numeric claim guards | Implemented; adversarial full-stack acceptance unverified |
| Specialist delegation/resume | specialist graph and PostgresSaver | Complete live handoff/restart not verified |

`build_specialist_graph` is used by runtime and resume paths. `build_request_orchestration_graph` explicitly describes a scaffold; outer request orchestration remains a custom Python loop. Request-level LangGraph integration required by mission is MISSING; specialist graph is PARTIALLY VERIFIED. Keep LangGraph central during correction, retaining all model roles and deterministic execution/claim validators.

PostgresSaver is the only durable saver. Optional SQLite mode disables it; required mode rejects SQLite. Application workflow/task records are not a substitute for graph checkpoints. Dedicated Postgres tests require an isolated DSN; no existing user database was used. Provider retries, token reservations, serialized generation and model eligibility controls exist but do not prove correct end-to-end recovery under real contention.
