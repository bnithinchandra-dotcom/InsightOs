# Pass A — Model Runtime Mapping

## Scope and evidence boundary

This is a read-only mapping of the consolidated target's model registry,
router, providers, specialist workflow, and preserved model files. No model
was loaded, no inference or training was run, no model files were opened or
changed, and no provider endpoint was contacted. The original worktrees and
preservation backups remain read-only.

## Current runtime model routing

`backend/app/agent/model_registry.py` defines Ollama model identifiers and
role eligibility. `backend/app/agent/model_router.py` chooses the configured
default or a role-specific environment override and applies the registry gate
only for the Ollama provider. The OpenAI-compatible provider manages its own
model namespace and bypasses this Ollama registry.

| Runtime role | Override variable | Registry model eligibility |
|---|---|---|
| `orchestrator` | `INSIGHTOS_LLM_MODEL_ORCHESTRATOR` | `qwen3:8b` only; tool calling, structured output, and text generation are required. |
| `data_intelligence` | `INSIGHTOS_LLM_MODEL_DATA_INTELLIGENCE` | `qwen3:8b`, `qwen3:4b-instruct`, or `qwen3:4b`. |
| `analytics_modelling` | `INSIGHTOS_LLM_MODEL_ANALYTICS` | `qwen3:8b`, `qwen3:4b-instruct`, or `qwen3:4b`. |
| `insights_visualization` | `INSIGHTOS_LLM_MODEL_PRESENTATION` | All four registered IDs, including `qwen3:0.6b`. |

The registry marks `qwen3:8b` as the sole validated default. The other three
entries are candidates. Candidate status is not a hard dispatch prohibition:
the router can accept an explicitly configured candidate if it is role- and
capability-eligible, and logs a warning. Thus “candidate” must not be reported
as live-validated.

The target runtime uses a LangGraph specialist workflow with the specialist
roles `data_intelligence`, `analytics_modelling`, and
`insights_visualization`; the orchestrator has its own role. The handoff
contracts carry dataset/file identity, fingerprints, evidence references,
permitted tools, and result status. This is runtime orchestration evidence,
not evidence that any particular model artifact was loaded.

## Preserved artifact comparison

The prior independent preservation audit recorded the following Windows
primary files as hash-matching both primary preservation snapshots and absent
from the consolidated target:

| Primary artifact | Size | SHA-256 | Target active path |
|---|---:|---|---|
| `backend/artifacts/qwen3-0.6b-hf-c1899de/model.safetensors` | 1,503,300,328 bytes | `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` | Absent |
| `temp-06b-audit/adapter/adapter_model.safetensors` | 20,236,472 bytes | `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab` | Absent |

These are preserved files, not active runtime dependencies. The registry entry
`qwen3:0.6b` is an Ollama tag. No code path in `backend/app` was found that
loads a Hugging Face checkpoint or PEFT adapter through `from_pretrained`,
`AutoModel`, `PeftModel`, or a `.safetensors` path. The provider implementation
dispatches provider/model identifiers; it does not establish a mapping from
the preserved local checkpoint or adapter to an Ollama tag.

Accordingly:

- The preserved 0.6B base and adapter are not shown to be loaded by the current
  app.
- The target's default `qwen3:8b` Ollama ID is not a reference to either
  preserved 0.6B artifact.
- Registry eligibility and the word `validated` do not independently prove
  that an Ollama model is installed, reachable, or has passed a live check in
  the target environment.
- No local model artifact should be substituted for an Ollama ID without an
  explicitly implemented and tested loader and exact model/revision mapping.

## Recommended authority and minimum future checks

For current app behavior, use the target registry and role router as the
candidate authority for provider IDs, capabilities, and specialist routing.
Keep the preserved primary model files as immutable preservation targets.
Treat local-model integration as **not established**, rather than assuming
that artifact preservation constitutes integration.

Before any later integration decision, the minimum checks are:

1. Select the intended provider and model ID for each role; record whether it
   is an Ollama tag or an OpenAI-compatible provider identifier.
2. Verify each role override resolves to a registered, capability-eligible
   model for Ollama; separately verify candidate status and approval.
3. If a local artifact is intended, establish exact base-model identity,
   immutable revision, tokenizer, adapter compatibility, and a real loader
   path. Do not infer identity from the `qwen3:0.6b` name.
4. In an explicitly approved isolated environment, verify provider
   availability and run only the specifically authorized minimal validation;
   record model/runtime versions and results. Do not use production accounts,
   datasets, or quotas.
5. Add focused tests for role resolution, candidate warnings, unsupported
   capabilities, provider-specific namespace behavior, and configuration
   errors.

No such runtime check was performed in Pass A. The target's provider endpoint
and environment values were not contacted or read.

## Files and evidence examined

- `backend/app/agent/model_registry.py`
- `backend/app/agent/model_router.py`
- `backend/app/agent/providers.py`
- `backend/app/agent/runtime.py`
- `backend/app/agent/specialist_agents.py`
- `consolidation/STAGE_2_FINAL_PRESERVATION_VERIFICATION.md`
- `consolidation/stage-2-remediation/model_artifact_preservation_report.md`

The file sizes and hashes above are transcribed from the fresh final
preservation report; this Pass A did not reread binary model files.
