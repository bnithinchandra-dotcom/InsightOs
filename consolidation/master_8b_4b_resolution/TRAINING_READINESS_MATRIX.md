# Training Readiness Matrix

| Gate | 8B | 4B | Pass criterion |
|---|---|---|---|
| Structural JSONL/role validation | PASS | PASS | 0 parse/role errors |
| Split isolation | PASS | PASS | 0 exact cross-split overlap |
| Runtime schema compatibility | FAIL | N/A | 100% target-turns pass current contract or approved adapter contract |
| Tool argument validation | BLOCKED | N/A | Every tool proposal has a registered name and schema-valid arguments |
| Execution-state honesty | FAIL | N/A | Every completed claim has trusted backend evidence |
| Routing/handoff correctness | BLOCKED | N/A | 100% route/handoff examples pass approved contract |
| Multi-turn consistency | PASS | N/A | Alternating roles and turn continuity verified |
| Failure recovery | BLOCKED | N/A | Retry and failure examples pass runtime retry state |
| Arithmetic consistency | N/A | FAIL | 0 lift mismatches; 100% recomputed values pass |
| Source provenance | N/A | FAIL | 45 authoritative fixtures recovered and verified |
| Unsupported claim detection | N/A | FAIL | 0 unsupported numeric skewness estimates |
| Deterministic-result interpretation | N/A | BLOCKED | 100% claims trace to supplied deterministic result |
| Backend integration tests | BLOCKED | BLOCKED | Approved adapter and result-normalization tests pass |
| Held-out evaluation | BLOCKED | BLOCKED | Separate held-out pass thresholds approved |
| Human approval | BLOCKED | BLOCKED | Record-level approval and explicit training authorization |
| Overall | **BLOCKED** | **BLOCKED** | All critical gates PASS and approvals explicit |

## Measurable pass/fail criteria

### 8B

- 0 runtime schema failures after approved adapter contract.
- 0 tool proposal with missing name/arguments.
- 0 execution claim without backend result reference.
- 0 invalid dependency graph.
- 0 cross-split overlap.
- 100% held-out routing/tool/handoff cases pass the approved evaluation suite.

### 4B

- 0 lift arithmetic mismatch.
- 0 unsupported numeric skewness claim.
- 45/45 source fixtures recovered and hash-verified.
- 100% numerical claims trace to source or deterministic result.
- 100% held-out examples pass approved analytical-grounding tests.
