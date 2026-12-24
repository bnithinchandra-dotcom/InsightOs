# Phase 3.3.15 — Engineering correction and remaining blockers

Implemented three model-specific notebooks and deterministic self-contained input ZIPs, strict tokenizer API normalization, verified dataset discovery and retained default-deny lifecycle. Actual cached tokenizers independently reproduce 8B 330/330 and 4B/0.6B 300/300 each. All protected data/configuration bytes are preserved. No training occurred.

| Area | 8B | 4B | 0.6B |
|---|---|---|---|
| Dataset path resolved | Exact mount configured; Kaggle inspection pending | BLOCKED; INPUT_OVERRIDE required | BLOCKED; INPUT_OVERRIDE required |
| Dataset integrity | Local protected hashes PASS | Local prior alternative PASS | Local prior alternative PASS |
| Tokenization parity | Local + extracted 330/330 | Local + extracted 300/300 alternative | Local + extracted 300/300 alternative |
| Masking validation | Local PASS | Local PASS alternative | Local PASS alternative |
| Collator validation | Local PASS | Local PASS alternative | Local PASS alternative |
| Production contract | Automated 330/330; human approval false | Automated 300/300; human approval false | Automated 300/300; human approval false |
| Provenance | Lineage verified; policy review pending | Unapproved synthetic alternative | Unapproved synthetic alternative |
| Environment compatibility | Local tokenizer PASS; Kaggle untested | Local tokenizer PASS; Kaggle untested | Local tokenizer PASS; Kaggle untested |
| Base-model loading | NOT TESTED | NOT TESTED | NOT TESTED |
| Inference preflight | NOT TESTED | NOT TESTED | NOT TESTED |
| GPU memory evidence | BLOCKED; local CPU only | BLOCKED; local CPU only | BLOCKED; local CPU only |
| Authorization gate | Default denial tested | Default denial tested | Default denial tested |
| Training authorized | NO | NO | NO |

Implemented and locally tested are distinct from Kaggle-tested. The extracted distribution is independently checked with original source reads denied; FINAL_EXTRACTION_VERIFICATION.json contains exit codes and detailed results. No Kaggle validation is claimed. All models remain NOT READY for training.

Remaining blockers: inspect the actual authoritative 8B Kaggle directory; supply/verify approved independent 4B/0.6B dataset mounts and selection (the inherited alternatives remain unapproved); run actual Kaggle dependency/NF4/base-model/forward/memory tests; supply a pre-existing approved evaluation register for generation latency; resolve the preserved training API mismatch where applicable; obtain independent dataset, policy and training approvals outside this phase. Three backend export regressions also remain blocked by host staging-directory ACLs.

Read TOKENIZATION_PARITY_REPORT.md for the confirmed bug and independent comparisons; DATASET_INTEGRATION_REPORT.md for source identity limitations; NOTEBOOK_IMPLEMENTATION_REPORT.md and AUTHORIZATION_SECURITY_REPORT.md for execution flow. ARTIFACT_HASHES.json seals delivered artifacts; SOURCE_HASHES.json pins audited parent inputs. No dataset, approval, training configuration or protected source was semantically transformed.
