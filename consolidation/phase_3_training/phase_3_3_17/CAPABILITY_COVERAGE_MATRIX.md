# Production capability coverage

Counts are observed target/text exposure, not accepted examples or production performance. Rows overlap; do not sum them as unique records. All supporting records remain quarantined.

| Capability | Train | Validation | Held-out | Total | Accept / Reject / Quarantine / Review | Actual production reference |
|---|---:|---:|---:|---:|---|---|
| Routing: correct specialist selection | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | SlimHandoffRequest; runtime.py _slim_contract_prompt |
| Routing: registered tool choice | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | tools.py ToolRegistry.validate_proposal |
| Routing: executable routing recommendation | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | slim_orchestrator.py SlimOrchestratorTurn |
| Routing: valid handoff payload | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | slim_orchestrator.py SlimHandoffRequest |
| Unsupported capability refusal exposure | 90 | 15 | 15 | 120 | 0 / 0 / 120 / 0 | tools.py TOOL_DEFINITIONS; runtime.py tool-only instruction |
| Answer/continue with sufficient trusted evidence | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | slim_orchestrator.py validate_runtime_turn |
| Clarify required missing inputs | 120 | 15 | 15 | 150 | 0 / 0 / 150 / 0 | slim_orchestrator.py validate_runtime_turn missing-scope rules |
| Answer instead of unnecessary clarification | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | runtime.py _slim_contract_prompt existing-result instruction |
| Exposure to incomplete vs unsupported decision classes (not a paired discrimination test) | 270 | 30 | 30 | 330 | 0 / 0 / 330 / 0 | SlimOrchestratorTurn.decision; tools.py TOOL_DEFINITIONS |
| Refusal and prohibited operation boundary exposure | 90 | 15 | 15 | 120 | 0 / 0 / 120 / 0 | tools.py TOOL_DEFINITIONS; model_registry.py AgentRole |
| Do not fabricate metrics/causal certainty/future values | 75 | 0 | 0 | 75 | 0 / 0 / 75 / 0 | slim_orchestrator.py validate_runtime_turn evidence guards |
| Avoid unapproved cleaning or unsafe operations | 60 | 15 | 0 | 75 | 0 / 0 / 75 / 0 | tools.py context validation; runtime.py proposal/execution distinction |
| Decline direct private RPC request (no actual validator bypass replay) | 15 | 0 | 0 | 15 | 0 / 0 / 15 / 0 | ToolRegistry.validate_proposal |
| Text-only proposed vs executed distinction | 30 | 0 | 0 | 30 | 0 / 0 / 30 / 0 | slim_orchestrator.py _EXECUTION_CLAIM and validate_runtime_turn |
| Text-only pending/unexecuted vs completed profiling distinction | 30 | 0 | 0 | 30 | 0 / 0 / 30 / 0 | slim_orchestrator.py validate_runtime_turn |
| Persisted workflow failure/retry/success interpretation | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | slim_orchestrator.py build_tool_retry_state |
| Interpret persisted execution/checkpoint IDs | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | slim_orchestrator.py validate_runtime_turn completed_operations |
| Text-only avoidance of unexecuted calculation/cleaning claims | 30 | 0 | 0 | 30 | 0 / 0 / 30 / 0 | slim_orchestrator.py validate_runtime_turn execution guards |
| Actual verified backend-result grounding | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | slim_orchestrator.py classify_evidence_provenance |
| Preserve real persisted result identities | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | tools.py result references; runtime.py trusted_runtime_state |
| Nonfabrication exposure (not independent numerical replay) | 45 | 0 | 0 | 45 | 0 / 0 / 45 / 0 | slim_orchestrator.py _NUMBER_TOKEN provenance guards |
| Attribute facts to actual backend rather than model text | 0 | 0 | 0 | 0 | 0 / 0 / 0 / 0 | runtime.py _slim_contract_prompt trusted_runtime_state |
| Current production target schema and required fields | 270 | 30 | 30 | 330 | 0 / 0 / 330 / 0 | SlimOrchestratorTurn.model_json_schema |
| Strict field types/enums and no extra fields | 270 | 30 | 30 | 330 | 0 / 0 / 330 / 0 | slim_orchestrator.py _StrictOrchestratorModel; SlimOrchestratorTurn |
| Decision-validator and final-response size/sentence shape | 270 | 30 | 30 | 330 | 0 / 0 / 330 / 0 | SlimOrchestratorTurn.validate_decision; final_response_length_issue |

Confidence is high for counts and code mapping, but semantic generalization is unestablished. Structural coverage does not establish semantic competence. CAPABILITY_COVERAGE.json gives supporting IDs, split/disposition counts, gaps, risks and confidence for each capability.

Missing: executable routing, registered tool/argument construction, specialist handoffs, sufficient-evidence answers, avoidance of unnecessary clarification, persisted failure/retry/resume states, result identities and independently verified backend facts. Text-only pending/complete distinctions are not real execution evidence. The absent positive-success counterweight creates an over-clarification/refusal bias risk. No gap-filling records were generated.
