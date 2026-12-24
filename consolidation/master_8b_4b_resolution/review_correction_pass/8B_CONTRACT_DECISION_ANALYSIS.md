# 8B Contract Decision Analysis

## Current evidence

The dataset manifest explicitly calls `insightos.orchestration.v1` a proposed training interchange schema, not a confirmed runtime API contract. The dataset system prompt teaches that envelope. The current runtime uses `SlimOrchestratorTurn` and strict JSON schema validation.

## Option A — Train on the interchange envelope; use a backend adapter

### Tool selection responsibility

The model teaches conceptual `ordered_steps`, but it does not emit registered tool names or exact arguments. An adapter cannot safely recover missing arguments.

### Handoff behavior

The adapter can translate `routing_handoff` to the runtime's `handoff_request`, but only for supported handoff agents.

### Execution-state ownership

The model's `execution_state` is scenario context, not trusted execution evidence. The backend must ignore it for completed-state claims.

### Error recovery

The adapter can map prose, but retry identity and runtime retry state are absent.

### Backward compatibility

Option A preserves the proposed dataset contract and can be backward-compatible for existing interchange consumers.

### Required changes

- Add explicit tool names and exact arguments to training targets.
- Add a lossless adapter and strict validator.
- Add execution-evidence gates.
- Add a separate runtime contract for actual execution status.

## Option B — Train 8B to emit `SlimOrchestratorTurn` directly

### Tool selection responsibility

The model emits exact registered tool names and schema-valid arguments. The runtime already validates them.

### Handoff behavior

The model emits `handoff_request` directly. Current runtime supports `agent=data_intelligence`.

### Execution-state ownership

The backend owns execution status and tool results. The model proposes work and communicates verified outcomes only after backend evidence.

### Error recovery

The runtime already validates retry state, completed operation identities, and persisted result retrieval.

### Backward compatibility

Option B is less compatible with the existing interchange-envelope dataset. A dual parser or adapter is needed during migration.

### Required changes

- Rewrite or re-target the 8B training data to the runtime contract.
- Add exact tool arguments and execution-state examples.
- Preserve multi-turn history behavior.
- Update evaluation and held-out suites.

## Recommendation

**Recommend Option B for the intended InsightOS 2 architecture.**

The current runtime is already strict, backend-owned, and tool-registry-driven. The model should emit runtime-valid tool proposals and handoffs directly. The interchange envelope is useful as a migration/compatibility format, but it cannot safely become the primary target without adding exact tool arguments and execution evidence.

Option A remains valid as a compatibility adapter only. It should not be chosen as the primary architecture unless the product explicitly requires the interchange envelope as the model-facing contract.
