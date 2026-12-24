# Training readiness — NOT READY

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

Technical acceptance does not grant human approval. No training, backward pass, adapter attachment, optimizer, checkpoint export, promotion or deployment was performed. Extracted verification concerns the preserved local packages, not a Kaggle-mounted copy. 4B/0.6B results refer only to the inherited unapproved alternatives; they do not resolve the required approved dataset selection.
