# Remediation Roadmap

## Dependency-ordered plan

1. **Preserve evidence**
   - Keep source datasets and hashes unchanged.
   - Preserve the issue registers and correction manifests.

2. **Resolve 4B source provenance**
   - Recover the original 45 CSV fixtures and statistics index.
   - Verify hashes and source-table mapping.
   - No replacement fixture fabrication.

3. **Correct 4B arithmetic**
   - Apply all 300 lift corrections only after explicit approval.
   - Recompute and verify against authoritative source fixtures.
   - Remove or source-ground 150 unsupported skewness estimates.

4. **Resolve 4B model identity**
   - Decide `Qwen/Qwen3-4B-Instruct` versus `Qwen/Qwen3-4B`.
   - Pin exact model and tokenizer revisions.

5. **Define 8B target contract**
   - Decide whether to retain `insightos.orchestration.v1` as an interchange schema or rewrite to current runtime contract.
   - If retained, approve a lossless adapter.

6. **Add explicit 8B tool information**
   - For direct runtime training, add registered tool names and schema-valid arguments.
   - Do not infer missing arguments.

7. **Separate execution evidence**
   - Generate execution status in backend code.
   - Reject model completion claims without trusted result references.

8. **Build adapter/result-normalization layer**
   - Implement only after an approved contract.
   - Add parser, validator, and claim-grounding tests.

9. **Create model-specific Kaggle notebooks**
   - Pin model/tokenizer revisions, dataset hashes, LoRA settings, sequence length, evaluation, and adapter export.

10. **Run baseline and held-out evaluation**
    - Independent base-model baseline.
    - Adapter comparison.
    - 8B routing/tool/handoff suite.
    - 4B arithmetic/grounding suite.

11. **Human approval and training authorization**
    - Record-level approvals.
    - Explicit training authorization.
    - No automatic approval.

## Approval points

- 4B correction values and source-fixture recovery.
- 8B target contract and adapter behavior.
- 4B Analytics Explanation contract.
- Kaggle sequence/configuration and evaluation thresholds.
- Final training authorization.
