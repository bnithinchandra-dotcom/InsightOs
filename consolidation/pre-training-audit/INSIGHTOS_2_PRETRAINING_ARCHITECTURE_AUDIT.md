# InsightOS 2 Pre-Training Architecture and OpenAI Removal Audit

**Scope:** read-only audit of `C:\Users\NITHIN\Desktop\InsightOs2`

**Status:** VERIFIED WITH LIMITATIONS

No application code, configuration, dataset, model, package, service, Docker state, worktree or Git metadata was modified. No model or application service was started for this audit.

## 1. Executive architecture overview

InsightOS 2 is a FastAPI/PostgreSQL/MinIO/Redis application with a React frontend and a local Ollama model runtime.

The implemented request path has three important layers:

1. **Deterministic pre-routing** in `backend/app/agent/runtime.py` for inspection, arithmetic and other locally executable requests.
2. **The active slim orchestrator contract** in `backend/app/agent/slim_orchestrator.py`, used when API context sets `orchestration_contract_version` to `1`.
3. **A LangGraph specialist graph** in `backend/app/agent/langgraph_orchestrator.py` for data-intelligence, analytics-decision, deterministic execution, claim/evidence validation and presentation stages.

The chat API creates or loads a conversation, adds workflow/task state and then calls `execute_agent_request(...)`. The runtime may perform a deterministic direct result before provider routing. When provider routing is needed, it uses the slim contract and can either return a final answer or request a specialist handoff. A specialist handoff invokes the LangGraph graph.

The LangGraph graph is therefore a specialist execution graph, not the entire chat request router. The slim orchestrator is the active live chat planning contract for requests carrying contract version 1.

## 2. Component inventory

| Area | Verified components |
|---|---|
| API | `backend/app/agent/api.py`; synchronous chat, streaming foundation, provider status and workflow persistence |
| Runtime | `backend/app/agent/runtime.py`; deterministic routing, model routing, specialist dispatch and result assembly |
| Slim orchestration | `backend/app/agent/slim_orchestrator.py`; strict Pydantic planning/tool/handoff contract |
| Specialist graph | `backend/app/agent/langgraph_orchestrator.py`; LangGraph StateGraph nodes and conditional edges |
| Legacy/alternative orchestration | `backend/app/agent/orchestrator.py`; handoff/workflow contracts and deterministic orchestration helpers |
| Checkpointing | `backend/app/agent/checkpointer.py`; pooled PostgreSQL LangGraph checkpointer |
| Specialists | `backend/app/agent/specialist_agents.py`; data-intelligence, analytics and presentation role implementations |
| Tools | `backend/app/agent/tools.py`; registered provider-facing analytics/data tools |
| Provider runtime | `backend/app/agent/providers.py`; Ollama and OpenAI-compatible implementations |
| Model registry | `backend/app/agent/model_registry.py`; static eligibility and validation metadata |
| Model router | `backend/app/agent/model_router.py`; role selection, budgets and lifecycle |
| Data engines | `backend/app/multi_dataset_analytics.py`, EDA, quality, normalization and schema modules |
| Persistence | SQLAlchemy conversation, workflow, dataset, dashboard and artifact models |
| Frontend | React assistant, data, dashboard, reports and visualization components |

## 3. Active orchestrator identification

**Verified active live chat orchestrator:** the slim orchestration contract in `slim_orchestrator.py`.

Evidence:

- Chat context sets `orchestration_contract_version: 1` in `backend/app/agent/api.py`.
- `runtime.py` enables slim orchestration when that context field is 1.
- `runtime.py` builds a strict model turn, validates the response, dispatches allowed tools and can build specialist handoffs.
- Deterministic inspection/arithmetic routines execute before provider routing.

**Verified specialist workflow orchestrator:** LangGraph `StateGraph`.

The graph flow is:

`START -> validate_input -> data_intelligence -> analytics_decision -> execution_gate -> deterministic_bi_engine -> claim_and_evidence_validation -> presentation_specialist -> END`

Conditional edges stop the graph after validation or execution failures. The graph can pause before presentation when PostgreSQL checkpointing is supplied.

**Alternative implementation:** `orchestrator.py` and the request orchestration scaffold remain in the repository. `build_request_orchestration_graph(...)` explicitly describes live integration as separate. It is not established as the active chat router.

**Not verified:** an end-to-end live LangGraph checkpoint resume was not executed.

## 4. Specialist-agent inventory

| Role | Current implementation | Reuse for intended architecture |
|---|---|---|
| Orchestrator | Slim model turn + strict tool/handoff response; 8B registered as validated default | Reuse routing contract and handoff validation; replace model runtime only |
| Data intelligence | `run_data_intelligence(...)`; structured profile/inspection interpretation | Candidate for Qwen3 4B Analytics if validation passes; retain tool/claim boundaries |
| Analytics modelling | `run_analytics_decision(...)`; deterministic execution decision and result validation | Candidate for Qwen3 4B; analytics results must remain engine-computed |
| Presentation | `run_presentation(...)`; chart/result presentation | Candidate for Qwen3 0.6B after numeric claims and chart values remain validated outside the model |

Model role support is static in `model_registry.py`. Only `qwen3:8b` is marked validated today. The 4B and 0.6B entries are candidates.

## 5. Backend tools and deterministic calculations

Verified registered tools include:

- `list_projects`
- `list_datasets`
- `list_files`
- `get_profile`
- `get_quality_report`
- `get_inspection_handoff`
- `normalize_file`
- `run_quality_analysis`
- `run_eda_analysis`
- `run_monthly_forecast`
- `list_eda_results`
- `list_schema_analyses`
- `get_schema_analysis`
- `recommend_multi_dataset_joins`
- `analyze_multiple_datasets`
- `analyze_single_source`
- evidence/report generation tools

The tool registry validates proposals and owners, scopes requests to authorized data, and executes existing APIs. Key deterministic surfaces include:

- Profile, quality, EDA and schema calculations in backend APIs.
- `execute_join_aggregation(...)` and single-source analytical operations.
- Monthly forecasting and persisted workflow results.
- Chart specifications built separately from model-produced prose.

**Verified calculation boundary:** grouped metrics and chart values come from deterministic engine results. Model output is validated and constrained from inventing execution evidence.

**Remaining risk:** intent extraction and regex routing remain substantial planning logic. They should be tests for supported natural-language phrasings, not a replacement for the tool registry.

## 6. Model runtime assessment

### Verified Ollama runtime

`OllamaProvider` provides:

- Health/model inventory.
- Buffered and streaming HTTP interfaces.
- JSON/structured output transport.
- Tool-call parsing.
- Model unloading and lifecycle leases.
- Immediate unload through `INSIGHTOS_OLLAMA_KEEP_ALIVE=0`.
- Role-routed model selection.

The static registry identifies `qwen3:8b`, `qwen3:4b-instruct`, `qwen3:4b`, and `qwen3:0.6b`.

### OpenAI-compatible runtime

`OpenAICompatibleProvider` is a separate HTTP implementation. It uses model/base URL/API-key settings and supports JSON/tool-call payloads. It is explicitly not paid-OpenAI-only; it rejects hosted `openai.com` endpoints. It is nevertheless outside the intended local-only architecture and must be removed or migrated.

### LoRA/QLoRA infrastructure

Verified training/evaluation code exists:

- `backend/training/reference_eda/train_lora.py`
- `backend/training/reference_eda/evaluate_adapter.py`
- 0.6B LoRA/QLoRA config
- 8B bounded LoRA preparation config
- PEFT/Transformers/QLoRA package requirements in the training-specific environment

No existing historical adapter or checkpoint is verified as a production model.

### Existing adapter loading

`evaluate_adapter.py` loads a base model with 4-bit bits-and-bytes configuration and applies `PeftModel.from_pretrained(adapter_dir)`.

No application runtime path is shown to load a PEFT adapter. The current backend uses provider-level Ollama/OpenAI-compatible model IDs, not PEFT weights directly.

**Gap:** before fine-tuned models can be served locally, a deployment/export mapping is required from PEFT QLoRA artifacts to Ollama or a separately designed Transformers runtime. That mapping does not currently exist.

## 7. Structured contracts

Reusable contracts include:

- Pydantic tool arguments in `agent/tools.py`.
- `SlimOrchestratorTurn`, tool proposals and specialist handoff requests in `slim_orchestrator.py`.
- `HandoffContract` and `WorkflowTaskContract` in `orchestrator.py`.
- Specialist graph state and `_GraphInput` in `langgraph_orchestrator.py`.
- `InspectionHandoffModel` in `inspection_handoff.py`.
- `ChartSpecificationRequest`, `DashboardDefinitionRequest`, `DashboardAnalyticsResultRequest`, and monthly forecast contracts in `main.py`.
- Provider-neutral `ModelRequest`, `ModelResponse`, `ProviderCapabilities`, `ToolResult`, and stream events in `contracts.py`.
- SQLAlchemy persistence models for conversations, workflows, datasets, dashboards and preprocessing.

**Recommendation:** reuse these contracts for the three-model architecture. A replacement schema should only be introduced if measured requirements demonstrate that the existing strict Pydantic contracts cannot represent a new capability.

## 8. Frontend integration

The frontend consumes:

- Provider status and role model status.
- Chat/streaming events.
- Tool/analytics execution results.
- Persisted workflow and dashboard definitions.
- Chart specifications and dashboard layout data.
- Agent text responses and structured warnings/errors.

Key surfaces include `frontend/src/ConversationWorkspace.jsx`, `Dashboards.jsx`, `VisualizationCanvas.jsx`, `api.js`, and `assistantStream.js`.

The frontend correctly distinguishes persisted chart/dashboard objects from free-form model prose. Three-model integration should continue to send public workflow and result metadata, while avoiding internal reasoning/raw model output.

## 9. Testing coverage

Verified backend test areas include:

- Slim orchestrator and LangGraph orchestration.
- Provider parsing/health/routing.
- Ollama and OpenAI-compatible provider behavior.
- Model lifecycle and multi-model routing.
- Inspection handoff and claim validation.
- Quality, EDA, schema, normalization and forecast engines.
- Single-source and multi-source analytics.
- Conversation/workflow persistence.
- Dashboard, quota, upload and preprocessing flows.
- Qwen 8B, 0.6B and Ollama evaluation preparations.

Verified frontend test areas include chat, assistant streaming, dashboard design, data workspace, route behavior and visualization/dashboard rendering.

### Missing or insufficient integration coverage

- No verified end-to-end test loads three fine-tuned PEFT/QLoRA adapters and routes all three roles.
- No verified test proves QLoRA artifacts can be exported/loaded through the production Ollama runtime.
- No verified live three-model resource and model-switching test.
- No verified test compares the primary, acceptance and target dataset variants as fine-tuning candidates.
- No approved sample dataset exists for all three specialist adapters.
- No verified adapter provenance test links base revision, adapter hash, dataset hashes, training run and evaluation run.
- No live PostgreSQL checkpoint resume test was run as part of this audit.
- No deployment test covers Ollama plus fine-tuned models in Docker/host networking and host GPU/CPU resource limits.

## 10. Gaps against the three-model architecture

1. The runtime is provider/model-tag oriented, not PEFT-adapter-oriented.
2. The 8B role is validated; 4B Instruct and 0.6B are candidates.
3. No direct PEFT-to-Ollama deployment pipeline exists.
4. No immutable three-model model/dataset/adapter/evaluation provenance chain exists.
5. No approved/fine-tuning-ready datasets are established.
6. Local-only provider behavior exists but needs the OpenAI-compatible provider removed.
7. Resource switching and unloading are not proven for all three models.
8. Historical training/evaluation artifacts are not evidence of production readiness.

## 11. Components recommended for reuse

- Slim orchestrator contract and tool proposal validation.
- LangGraph specialist graph and checkpointing abstractions.
- Strict provider-neutral `ModelRequest`/`ModelResponse`/`ToolResult` contracts.
- Tool registry and deterministic engine execution boundaries.
- Role-based model router and static eligibility registry.
- Ollama provider and model lifecycle release.
- Dataset, workflow and dashboard persistence.
- Frontend result/chart/workflow rendering.
- Existing PEFT training/evaluation scripts after provenance and review gates are resolved.

## 12. Components requiring future changes

- Introduce explicit local fine-tuned model identities or version mappings.
- Add PEFT/QLoRA artifact deployment/export support.
- Add model/adapter compatibility checks for base revision, tokenizer and target modules.
- Replace or remove OpenAI-compatible configuration and tests.
- Add role-specific resource budgets and preemption rules.
- Add base/dataset/adapter/evaluation manifest validation.
- Add live three-model smoke, switching and rollback tests.

## 13. Dependencies and risks

Key dependencies:

- Ollama HTTP runtime.
- LangGraph and LangGraph PostgreSQL checkpointing.
- Hugging Face Transformers/PEFT/bitsandbytes/TRL for future training.
- PostgreSQL, Redis, MinIO and SQLAlchemy.
- React and existing chart/dashboard components.

Main risks:

- Incorrectly treating Ollama tags or historical adapters as Hugging Face checkpoints.
- Removing an HTTP abstraction used by Ollama.
- Leaving stale OpenAI environment/configuration branches.
- Starting a model switch while a lease or persisted workflow is active.
- Approving draft datasets for fine-tuning.
- Deploying fine-tuned PEFT weights without a compatible base model and tokenizer.
- Overloading presentation role with unsupported numeric claims.

## 14. Recommended implementation sequence

1. Remove the OpenAI-compatible provider and configuration only after Ollama-local tests pass.
2. Consolidate provider configuration to local Ollama plus shared provider-neutral contracts.
3. Extend the model registry with the three explicit fine-tuned model identities only after validation.
4. Establish approved, hash-pinned datasets and append-only review manifests.
5. Produce or validate immutable base-model and adapter provenance.
6. Export/deploy compatible local model artifacts or adapters for Ollama/local Transformers runtime.
7. Add resource, switching, unload and rollback tests.
8. Run adapter evaluation against held-out/approved cases.
9. Enable orchestrator, 4B analytics and 0.6B presentation roles individually.
10. Run end-to-end persistence/checkpointer and frontend integration tests.

# OpenAI-compatible provider removal audit

## Verified OpenAI references

Active repository references are concentrated in:

- `backend/app/agent/providers.py`: `OpenAICompatibleProvider`, provider creation branch and OpenAI-compatible HTTP behavior.
- `backend/app/agent/config.py`: provider allowlist and OpenAI-compatible settings/environment variables.
- `backend/app/agent/model_registry.py`: provider registry type includes `openai_compatible`.
- `backend/app/agent/model_router.py`: comment and the fallback namespace gate.
- `backend/app/agent/api.py`: missing-configuration text and provider-status handling.
- `.env.example`: three OpenAI-compatible variables.
- `README.md`: user-facing alternative-provider setup instructions.
- `backend/tests/test_agent_runtime.py`: 29 active `openai`-related matches.
- `backend/tests/test_hardening.py`: 14 active matches.
- `backend/tests/test_slim_orchestrator.py`: 4 active matches.
- `backend/tests/test_agent_api.py`: 1 active match.

The exact active inventory is in `OPENAI_PROVIDER_REFERENCE_INVENTORY.csv`.

## Shared abstractions that must remain

- `_HttpProvider`, HTTP transport, timeout/retry/telemetry and provider-neutral `ModelProvider` contracts must remain for Ollama.
- `httpx2` is used by Ollama and must not be removed because OpenAI-compatible provider code is removed.
- `ModelIdentity`, `ProviderCapabilities`, `ProviderHealth`, `ModelRequest`, `ModelResponse`, `ToolCall`, usage and telemetry types must remain.
- LangGraph/LangChain dependencies must remain for orchestration/checkpointing; they include general library modules that may contain OpenAI-compatible parser names.

## Dependency finding

No `openai` Python package is declared in `backend/requirements.txt`, and the read-only package check did not find an installed `openai` package.

The current HTTP dependency is `httpx2>=2.0.0`, shared with Ollama. Removing OpenAI-compatible code does not justify removing `httpx2`.

No PEFT/Transformers/bitsandbytes/TRL/Accelerate package was found in the base Python environment package check. Training-specific environments remain a separate implementation concern.

## Storage and cache findings

Read-only cache totals:

| Path | Bytes | Approximate |
|---|---:|---:|
| `C:\Users\NITHIN\.ollama` | 10,742,635,851 | 10.74 GB |
| `C:\Users\NITHIN\.cache\huggingface` | 656,510,048 | 656.51 MB |
| `C:\Users\NITHIN\.cache` | 667,238,287 | 667.24 MB |
| `C:\Users\NITHIN\AppData\Local\pip\cache` | 1,405,966,762 | 1.41 GB |
| `C:\Users\NITHIN\AppData\Local\uv\cache` | 1,551,253,118 | 1.55 GB |

No OpenAI-hosted model weights, OpenAI-specific Hugging Face cache directory, or OpenAI-specific Ollama artifact was identified.

The Hugging Face cache includes Qwen3 0.6B weight bytes and unrelated dataset caches. The Ollama cache includes Qwen3 tags and a custom InsightOS 8B tag. These are local runtime assets and must not be removed for OpenAI-provider removal.

No exact OpenAI artifact storage recovery is established. Estimated removable OpenAI-provider **source/configuration/test footprint** is not a cache size and must be measured from a future diff. There is no verified downloaded OpenAI model cache to recover.

## Removal classification

| Finding | Classification |
|---|---|
| `OpenAICompatibleProvider` class and factory branch | Safe to remove after provider tests are migrated |
| OpenAI-compatible configuration settings/environment variables | Requires dependency migration |
| `openai_compatible` provider registry enum/type | Requires dependency migration |
| OpenAI-compatible environment variables in `.env.example` | Safe to remove from active template |
| OpenAI-compatible README instructions | Safe to remove; local Ollama instructions retained |
| OpenAI-compatible tests | Requires replacement or removal; add equivalent Ollama/local-only cases |
| `_HttpProvider`, retry, timeout, HTTP transport and telemetry | Must retain for Ollama |
| LangGraph/LangChain packages | Must retain for orchestration |
| `httpx2` | Must retain for Ollama |
| Hugging Face/Ollama caches | Must retain until separately approved |
| Historical `_preservation` LangSmith/OpenAI parser `.pyc` names | Requires further verification; preservation evidence must not be deleted |

## Startup and runtime effects

Removing provider configuration must change the provider allowlist and factory without affecting Ollama startup. A startup that is set to `none` remains disabled. A stale `openai_compatible` environment value should become an explicit configuration error or be rejected during validation, with no fallback.

No remote fallback is currently implemented. Removing OpenAI-compatible code should reduce the provider matrix but should not change deterministic tool/EDA/dashboard behavior.

Orchestration and LangGraph checkpoint initialization are independent of provider selection; however provider requests inside specialist graph nodes will continue to use Ollama and must be tested after removal.

## Proposed removal plan

Exact candidate files:

1. `backend/app/agent/providers.py`: remove `OpenAICompatibleProvider` and the `openai_compatible` factory branch.
2. `backend/app/agent/config.py`: remove `openai_compatible` from provider validation and remove compatible-only settings construction.
3. `backend/app/agent/model_registry.py`: remove `openai_compatible` from the provider literal and local-only assumptions.
4. `backend/app/agent/model_router.py`: remove OpenAI-compatible namespace comments/gates if the registry becomes Ollama-only.
5. `backend/app/agent/api.py`: update provider-not-configured text and remove compatible-key status checks.
6. `.env.example`: remove `OPENAI_COMPATIBLE_*` variables.
7. `README.md`: remove compatible-provider setup instructions.
8. Test files: remove or replace OpenAI-specific cases in `test_agent_runtime.py`, `test_hardening.py`, `test_slim_orchestrator.py`, and `test_agent_api.py`.

No package uninstall or cache deletion is proposed.

## Required test changes

- Replace OpenAI-compatible routing tests with Ollama-only routing.
- Add tests asserting unknown providers, including `openai_compatible`, are rejected.
- Add tests for role-specific Ollama model overrides for 8B/4B/0.6B.
- Add tests for Ollama-only startup without API keys.
- Add tests for provider-status text and missing-model behavior.
- Add tests for no OpenAI environment-variable construction.
- Preserve all shared `_HttpProvider`, retry, streaming, timeout and telemetry tests.
- Add live local-only smoke tests for all three models after fine-tuning.

## Regression test plan

1. Backend unit suite for config, provider, registry and router.
2. Ollama health and model inventory tests.
3. Chat orchestrator tests for plain chat, tool use and handoff.
4. LangGraph specialist graph tests and PostgreSQL checkpoint tests.
5. Deterministic EDA, quality, analytics and dashboard tests.
6. Frontend chat/provider-status tests.
7. Local host/Docker Ollama reachability test.
8. Three-model switch/unload/resource test.

## Risks and rollback

- **Risk:** removing provider enum values used in persisted configuration or tests. Mitigation: migrate and validate `INSIGHTOS_LLM_PROVIDER`, retain a compatibility rejection message.
- **Risk:** accidentally deleting `_HttpProvider` or `httpx2` while shrinking provider code. Mitigation: retain the shared HTTP base for Ollama.
- **Risk:** cache deletion removes local model availability. Mitigation: no cache deletion in this audit or removal implementation.
- **Rollback:** preserve the provider diff and environment template until Ollama-only suites pass; reintroduce only the old class branch if a separately authorized compatibility requirement appears.

# Assumptions and limitations

- Local package and cache values are point-in-time observations.
- No live Ollama/OpenAI endpoint was called.
- No Docker container or application process was started.
- No model load or inference was performed.
- No PEFT package environment was executed.
- “No OpenAI downloaded artifact” means no repository or examined cache path matching OpenAI/GPT/ChatGPT was found, not an exhaustive system-wide scan.
- The full machine may contain additional caches outside the inspected paths.
