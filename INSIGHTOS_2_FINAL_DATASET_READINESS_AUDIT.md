# InsightOS 2 Final Dataset Readiness Audit

**Audit date:** 2026-12-11  
**Dataset root inspected:** `C:\Users\NITHIN\Desktop\Insightos Datasets`  
**Repository inspected:** `C:\Users\NITHIN\Desktop\InsightOs2`

## Executive disposition

| Candidate | Disposition | Training authorized? |
|---|---|---:|
| Qwen3 8B Orchestrator V2 | **REQUIRES_DATASET_CORRECTION** | No |
| Qwen3 4B Analytics Specialist V3.1 | **REQUIRES_DATASET_CORRECTION** | No |
| Qwen3 0.6B Presentation Specialist V2.1 | **BLOCKED_PENDING_TECHNICAL_VALIDATION** | No |

No training, dataset regeneration, model deployment, application-code edits, dataset edits, deletion, or approval was performed. The source split files were read-only throughout. All three manifests explicitly leave training approval false or pending. A passing package checksum, structural validation, or sampled review is not training authorization.

## 1. Inventory, hashes, and split integrity

The split byte counts and SHA-256 digests match the values declared in each dataset manifest. JSONL parsing, basic ChatML message structure, exact duplicate-line checks, canonical-record checks, and cross-split checks were performed locally.

**Important filename discrepancy:** each manifest refers to canonical names (`train.jsonl`, `validation.jsonl`, `held_out.jsonl`), while the delivered folders contain OS collision-suffixed names. Their bytes and hashes match, but a consumer that opens the manifest filename literally will not find the file. The originals were not renamed.

| Dataset | Manifest split name → delivered filename | Records train / validation / held-out | JSONL parse / role-sequence errors | Exact duplicate lines |
|---|---|---:|---:|---:|
| 8B | `train.jsonl` → `train (1).jsonl`; `validation.jsonl` → `validation (1).jsonl`; `held_out.jsonl` → `held_out (1).jsonl` | 1,440 / 180 / 180 | 0 / 0 | 0 |
| 4B | `train.jsonl` → `train (2).jsonl`; `validation.jsonl` → `validation (3).jsonl`; `held_out.jsonl` → `held_out (3).jsonl` | 720 / 90 / 90 | 0 / 0 | 0 |
| 0.6B | `train.jsonl` → `train (5).jsonl`; `validation.jsonl` → `validation (6).jsonl`; `held_out.jsonl` → `held_out (6).jsonl` | 1,440 / 180 / 180 | 0 / 0 | 0 |

All records have the expected system/user/assistant ordering. The 8B records are genuine alternating multi-turn conversations: 1,515 one-assistant-turn records, 195 two-turn records, and 90 three-turn records. Exact user-conversation overlap and canonical record overlap across splits were zero for all packages.

### Split SHA-256 comparisons

| Dataset / artifact | Actual SHA-256 | Manifest SHA-256 |
|---|---|---|
| 8B train | `de5c79a5d63bd95e81e92854329cc37cf96c553483c57fdd1d8309ff8d8ba2ad` | Match |
| 8B validation | `eddc9e51d97edbdc6b15ea466d11fd450bb73fe6b1344339b23bd59f619922f8` | Match |
| 8B held-out | `9db9d035796d6bCCE3BBF3CD6BF21B448BAA2E4BA399E7EFDF565F5B41E7A0B0` | Match |
| 4B train | `ce026ffc5d09560d22683aa5c00203cb1473dea209a8aefd5d0dd545d1cb7d03` | Match |
| 4B validation | `24087c2ccf548fcc38a945fc02f52722e881ed60a60792aebfdf75b947e63ef4` | Match |
| 4B held-out | `a80828fdfb8c244ffbf6495352c6427640324d7b1d808dc6a419029ecadb124a` | Match |
| 0.6B train | `1ff24366e5a54e985e5be9fd6a096860b540b984ed880c6bce90f407167c0403` | Match |
| 0.6B validation | `198ac1e8c4323c93b46baaa64f1d89f18faf5ec08affc047c5d1aa0e07f797c9` | Match |
| 0.6B held-out | `f682d04a73793c2b0460576010996e528c5be08249b4f7671725317e43e5f435` | Match |

Manifest and review-manifest digests were also recorded and compared with the delivered files; the full digest inventory is in `INSIGHTOS_2_DATASET_VALIDATION_RESULTS.json`.

### Leakage and held-out boundaries

- **8B:** confirmed 1,440/180/180 unique scenario groups and 96/12/12 unique scenario families, with zero ID, user-prompt, group, or family overlap across splits. The review manifest reports 19 full-first-user-message lexical-similarity pairs still requiring human review; this audit did not substitute exact-match checks for that semantic review.
- **4B:** confirmed 36 train, 5 validation, and 4 held-out synthetic table IDs, with zero table overlap across splits. There are no duplicate user prompts across splits. Per-example JSONL records contain only `messages`; record IDs in the review manifest are not carried in the JSONL record itself.
- **0.6B:** confirmed 1,800 unique record IDs, 90 families, 30 base schemas, and 60 prompt-template families, with zero cross-split overlap for record ID, family, base schema, schema fingerprint, dataset ID, file ID, source fingerprint, or prompt-template family. Metadata-to-prompt provenance and selected candidate/reference bindings matched for all 1,800 records.

Held-out records remain isolated as delivered; none was moved into training.

## 2. 8B Orchestrator: proposed schema is not the runtime contract

The manifest explicitly calls `insightos.orchestration.v1` a **proposed training interchange schema**, not an existing API contract. The active runtime uses strict `SlimOrchestratorTurn` validation in `backend/app/agent/slim_orchestrator.py`. A direct Pydantic check rejected **all 2,175 assistant turns** because each turn is missing runtime-required fields and contains unknown top-level fields.

| Concern | Dataset output | Active runtime contract | Incompatibility |
|---|---|---|---|
| Decision / intent | `schema_version`, `intent`, `objective` | Required `decision` (`answer`, `continue`, `clarify`, `abstain`) and `intent` | Missing `decision`; `schema_version`/`objective` are not accepted fields. |
| Plan | `ordered_steps[]` objects with `step_id`, `specialist`, `action`, `depends_on` | `plan: list[str]`, maximum 8 | Object shape and property name do not match. Dependency graph is not a runtime plan field. |
| Tool choice | Free-text step `action` | `tool_calls[]` with registered tool `name` and JSON `arguments`, maximum 4 | No executable tool names or arguments; action prose cannot dispatch tools. |
| Specialist routing | `routing_handoff` with `handoff_state` and targets such as `analytics_specialist`, `presentation_specialist`, `deterministic_backend` | `handoff_request` is either null or `{agent: "data_intelligence", objective: ...}` | No valid direct handoff representation or matching agent name. |
| Clarification | Nested `{needed, questions}` | `clarification_questions: list[str]`; decision must be `clarify` or `abstain` | Shape and decision semantics differ. |
| Execution honesty/state | `execution_state` with free-form completed/pending action labels | Runtime validates proposals and trusted prior execution; actual tool activity/results are separate runtime evidence | The envelope is not accepted and its completion claims are not bound to tool/checkpoint evidence. |
| User-facing answer | `user_response` | Required `response` | Required response field absent. |
| Error recovery | Narrative error/recovery steps | Runtime-specific retry state, prior tool identity, and retrieval tools | No executable retry identity/status contract. |
| Multi-turn context | Valid alternating messages; up to three turns | Conversation history is supplied by runtime; each assistant turn must satisfy the strict turn schema | Message alternation is sound, but each target assistant turn is not runtime-valid. |

The available runtime tools are registered names (for example `get_profile`, `run_eda_analysis`, `get_eda_result`, `run_monthly_forecast`, and `get_inspection_handoff`), not generic specialist-action prose. Correcting only field names would not make these examples executable or validate their claimed execution state.

Additional inherited review blockers remain: all examples are synthetic and pending approval; the review manifest requires independent human review of 19 similarity pairs and generated multi-turn transitions. The 8B training config in the repository points to a different dataset path and sets a 512-token sequence length; it must not be assumed to be a tested config for this external V2 candidate.

**Disposition:** `REQUIRES_DATASET_CORRECTION` to target the current runtime contract, followed by human review and explicit authorization.

## 3. 4B Analytics Specialist: arithmetic errors and missing source fixtures

The delivered 900 examples are well-formed three-message exchanges; the table IDs are split-isolated. The manifest/review metadata says `pending_human_review`. Its `numerical_verified: true` flags are inherited claims, not independently verifiable now: no synthetic CSV fixtures are in the 4B directory or in the supplied `Insightos Datasets.zip`.

Local arithmetic checks that need no source CSV found:

1. **150/150 treatment-lift examples are internally inconsistent.** Recomputed `(treatment mean - control mean) / control mean × 100` differs from the stated relative lift by more than rounding tolerance in every example. Split counts: train 120, validation 15, held-out 15.
2. **150/150 median-segment-lift examples are internally inconsistent.** Recomputed `(Segment A median - Segment B median) / Segment B median × 100` differs from the stated lift by more than rounding tolerance in every example. Split counts: train 120, validation 15, held-out 15.
3. **150 EDA answers give numerical skewness estimates not derivable from the supplied prompt statistics.** A mean greater than a median does not determine a numeric skewness coefficient. Split counts: train 120, validation 15, held-out 15.

Example: the held-out manufacturing prompt gives treatment mean 723.52 and control mean 641.72, labels the lift `+6.5%`, and the assistant repeats it. The ratio from the supplied means is approximately **+12.75%**. Another prompt gives medians 171.41 and 101.30 but says `+22.0%`; the ratio is approximately **+69.21%**.

The experiment-style responses also recommend a 50/50 sample-ratio check and discuss treatment effects without the missing fixture, assignment counts, or randomization evidence. At least one example groups by a continuous field (`throughput_units`), which cannot itself establish a binary randomized treatment assignment. Source-level p-values, group sizes, medians, IQRs, missingness, and recommendations cannot be independently checked without the CSVs.

### Missing-fixture recovery finding

The inherited 4B verification report describes an earlier candidate archive and 45 files under `synthetic_tables_v3/`. Those artifacts are not in the currently delivered 4B directory. The supplied `C:\Users\NITHIN\Desktop\Insightos Datasets.zip` has 21 entries and contains neither the cited `InsightOS_2_Analytics_Specialist_V3_Candidate.zip` nor the 45 CSVs/statistics index. **The fixtures cannot be recovered from the provided archive package.** No substitute fixture was fabricated.

**Disposition:** `REQUIRES_DATASET_CORRECTION`; recover the authoritative fixture archive before recomputing or reapproving values.

## 4. 0.6B Presentation Specialist: production contract and adapter checks

The package's `insightos.dashboard_visualization_plan` v1 header and output shape match the active Draft 2020-12 schema in `backend/training/finetuning/visualization/output_schema.json`. Local active-code checks found:

- Plan schema: **1,800/1,800 pass**.
- Component visualization-spec schema: **4,050/4,050 pass**.
- Active layout bounds/non-overlap validator: **1,800/1,800 pass**.
- Packaged candidate component ID, result-reference, renderer, and specification (allowing title-only changes): **4,050/4,050 pass**.
- Backend tests `backend/tests/test_visualization_contract.py` and `backend/tests/test_visualization_planner.py`: **22 passed**.
- The packaged semantic IDs map to registered renderers: ranked bar → `horizontal_bar`, grouped bar → `bar`, line → `line`, donut → `donut`, stacked bar → `stacked_bar`, histogram → `histogram`, scatter → `scatter`, heatmap → `heatmap`.

These are real local checks, not manifest-reported passes. They do **not** amount to a full semantic/provenance validation or adapter run. The records provide candidate IDs/specifications/references but omit the actual deterministic result charts, candidate `chart_index`, chart data, verified provenance object, field types, and cardinalities required by the active validator and `apply_validated_plan_to_charts`. Consequently, production result-reference SHA recomputation and the deterministic chart adapter cannot be faithfully run against this package without the missing baseline results. No synthetic replacement chart data was constructed.

### Refusal traceability differs from runtime output

The active `_sanitize_unsupported_requests` function was executed on the packaged requests:

- All **360 G9/G10 refusal requests** have their field-specific or request-specific message replaced by the runtime's generic reason-code message.
- For G10 `area_chart`, the requested ID remains (it is a registry ID) but the explanatory message is generic.
- For G10 `waterfall_bridge`, both the ID (not registered) and the specific message are removed/replaced.
- The two G9 field-specific refusals per record likewise lose field/pair context.

Thus the V2.1 G9/G10 traceability correction is present in the training targets but is not preserved in the active runtime's sanitized result. The planner is disabled by default, and this training candidate's manifest keeps `training_approved: false`.

**Disposition:** `BLOCKED_PENDING_TECHNICAL_VALIDATION` until the intended refusal UX is resolved, full candidate provenance/result data is available for semantic validation and adapter execution, and sequence length is corrected.

## 5. Model and tokenizer preflight

Tokenizer measurements used the full conversation messages and the pinned model chat template with `add_generation_prompt=False` and `enable_thinking=False`. Tokenization was untruncated. Only tokenizer files were downloaded; **no model weights were downloaded**. Details, immutable revisions, and remote weight SHA-256 digests are in `INSIGHTOS_2_MODEL_PREFLIGHT_CHECKLIST.md`.

| Dataset / tokenizer used | Split | n | Mean | p50 | p90 | p95 | p99 | Max | Over current/configured limit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8B exact Qwen3-8B | Train | 1,440 | 553.21 | 491 | 811 | 1,028 | 1,258 | 1,288 | 596 over 512; 73 over 1,024 |
| 8B exact Qwen3-8B | Validation | 180 | 565.16 | 488 | 767 | 1,354 | 1,394 | 1,409 | 58 over 512; 15 over 1,024 |
| 8B exact Qwen3-8B | Held-out | 180 | 553.54 | 495 | 677 | 1,268 | 1,284 | 1,287 | 84 over 512; 15 over 1,024 |
| 4B **provisional** Instruct-2507 candidate | Train | 720 | 327.60 | 309 | 415 | 421 | 431 | 434 | 0 over 512 or 2,048 |
| 4B **provisional** Instruct-2507 candidate | Validation | 90 | 328.37 | 310 | 415 | 421 | 432 | 434 | 0 over 512 or 2,048 |
| 4B **provisional** Instruct-2507 candidate | Held-out | 90 | 328.83 | 311 | 419 | 421 | 425 | 427 | 0 over 512 or 2,048 |
| 0.6B exact Unsloth Qwen3-0.6B | Train | 1,440 | 2,901.04 | 2,845 | 3,143 | 3,235 | 3,357 | 3,420 | **1,440/1,440 over 2,048** |
| 0.6B exact Unsloth Qwen3-0.6B | Validation | 180 | 2,927.03 | 2,865 | 3,156 | 3,182 | 3,386 | 3,389 | **180/180 over 2,048** |
| 0.6B exact Unsloth Qwen3-0.6B | Held-out | 180 | 2,944.21 | 2,902 | 3,216 | 3,266 | 3,429 | 3,459 | **180/180 over 2,048** |

The 8B repository's existing 512-token config would exceed the cap on 738/1,800 conversations; its existing 1,024-token Kaggle config would exceed the cap on 103/1,800. A 1,536-token cap covers the measured 8B maximum. The 0.6B training notebook sets 2,048, below even the shortest complete conversation; a cap of at least 3,459 is needed for these records, with **4,096** the practical measured-fit choice. Do not silently truncate assistant JSON or use held-out rows for training. The 4B lengths are provisional because the dataset's declared model repository cannot be verified; see the checklist.

Kaggle memory figures are estimates only. No Kaggle GPU session, CUDA compatibility, OOM test, or training smoke test was run.

## 6. Governance and authorization

| Candidate | Source / rights | Human review | Approval and authorization |
|---|---|---|---|
| 8B | Synthetic; no dataset owner/license/usage-permission grant found in the package | Independent human review is required; 19 similarity pairs and multi-turn transitions remain outstanding | Manifest approval `pending`, `training_approved: false`; not authorized |
| 4B | Synthetic fixtures are claimed by the inherited report; fixture provenance and dataset usage permission are not verifiable without the absent archive | Review manifest marks all 900 records `pending_human_review`; its `numerical_verified` flags are uncorroborated | `pending_human_review`; not authorized |
| 0.6B | Synthetic; dataset ownership/usage permission is not explicitly stated | 40/1,800 sample passed; 38 families/26 schemas represented; not exhaustive | Human sample review complete, but `training_approved: false`, `eligible_for_training_execution: false`; not authorized |

The base-model repositories report Apache-2.0 licensing where verified. That model license does not substitute for dataset ownership/permission documentation.

## 7. Exact blockers for user review

### 8B
1. Select the active runtime as the target contract or explicitly approve a separate runtime contract. To train for the current runtime, correct all assistant outputs to `SlimOrchestratorTurn`, including decision, bounded string plan, executable registered tool calls, allowed `data_intelligence` handoff, response, and clarification list.
2. Revalidate routing, tool selections, dependency planning, recovery, and claimed execution state against actual runtime evidence; do not treat free-text `ordered_steps` as dispatched work.
3. Complete the 19 flagged similarity reviews and review all generated multi-turn state transitions.
4. Choose a no-truncation training length of at least 1,409 tokens (1,536 or more); establish a matching dataset-specific training config and Kaggle run feasibility.
5. Document dataset ownership/usage permission and obtain explicit human approval and training authorization.

### 4B
1. Recover and provide the original authoritative V3.1 archive containing the 45 CSV fixtures and statistics index. The delivered ZIP cannot restore them.
2. Correct/recompute the 150 treatment lifts and 150 median-segment lifts; verify all p-values and source statistics from the authoritative CSVs.
3. Remove unsupported numeric skewness estimates or ground them in fixture calculations; inspect the experiment assignment/grouping fields and justify recommendations.
4. Add stable per-example IDs to a future release or provide a verifiable mapping from review-manifest IDs to JSONL rows.
5. Complete human review, rights/permission documentation, model repository selection, and explicit training authorization.

### 0.6B
1. Revise the candidate training config to retain complete sequences (measured maximum 3,459; use at least 4,096) and document/test truncation behavior.
2. Provide deterministic chart-result fixtures and verified candidate provenance so the active production semantic validator, `_result_reference` recomputation, and adapter can be run on the packaged examples.
3. Decide whether G9/G10 field/request-specific refusals must reach users. Current production sanitization replaces them; waterfall-bridge identity is also dropped.
4. Confirm the intended model/runtime rollout; the planner is disabled by default. Document dataset ownership/permission, expand review beyond 40 examples if required, and obtain explicit training authorization.

**Stop condition:** all three reports were produced. No gate was converted into approval.
