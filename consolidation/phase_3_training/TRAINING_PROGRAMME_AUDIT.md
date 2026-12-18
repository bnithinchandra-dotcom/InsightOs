# Fresh Qwen3 training programme · Stage 1

**NOT TRAINING READY.** Four accepted examples exercise the successor pipeline. Each model still needs a representative training corpus, accepted validation and held-out records, and measurements on the target accelerator. The backend retains execution authority. Training authorization is false in all three manifests and configurations.

| Role | Historical records reconciled | Accepted historical after correction | Newly authored synthetic | Accepted train / validation / held-out |
|---|---:|---:|---:|---|
| 8B orchestration | 1,800 | 1 | 1 | 2 / 0 / 0 |
| 4B analytics | 900 | 0 | 1 | 1 / 0 / 0 |
| 0.6B presentation | 1,800 | 0 | 1 | 1 / 0 / 0 |

The desktop dataset workspace supplies the original JSONL, release manifests and review manifests. Phase 2.3 supplies the transformed candidates, per-record source identities, split register, correction decisions, recovered-fixture register and notebook copies. Its integrity audit recorded zero mismatches across 9, 8 and 8 package files respectively. The historical review manifests document sampling or pending governance. They do not establish production compatibility. The historical artifact inventory and Stage 2.1 weight verification remain the evidence for old artifacts.

The historical base revisions, intended split counts and registered source identities were usable. Split-to-manifest hashes, training tokenizer provenance, per-turn target labels and deployable dependency compatibility needed work. Phase 3 writes separate accepted-only packages. It uses production Python validators for decisions and candidate plans and carries original and transformed content digests through the ledger. All three historical notebooks place the semantic/authorization gate before the tokenizer probe. The three successor preparation notebooks allow inspection while training stays disabled.

## Executed checks

From the repository root, using the system Python with the backend dependencies:

```powershell
python consolidation/phase_3_training/prepare.py
$env:PYTHONPATH="$env:TEMP\insightos-phase3-tokenizers"
python consolidation/phase_3_training/preflight.py
python consolidation/phase_3_training/build_notebooks.py
python -m pytest -q backend/tests/test_agent_orchestrator.py backend/tests/test_visualization_contract.py --disable-warnings
python -m pytest -q backend/tests/test_langgraph_orchestrator.py -k 'interpretation or covariance or anomaly' --disable-warnings
```

Preparation, package verification, tokenizer checks and compilation of generated notebook code cells completed. The two pytest selections returned 36 passes with 17 subtests, and 8 passes with 30 deselections. The scorer passed seven positive structural controls and rejected an unregistered tool. These are backend and harness results. Model scores require actual predictions. The local tokenizer probe used tokenizers 0.22.2 and the exact snapshot files. See `artifact_hashes.json` for the phase deliverables.

Start the next data pass with 8B multi-step and failure cases. Capture the user objective, available authorized tools, exact argument context, state transitions and verified result or explicit absence of a result. Review these cases by source group before assigning accepted examples to each split.
