# Model acceptance summary

| Model | Source records | Assistant turns | Phase 2.1 changed records | Accepted | Rejected | Unresolved | Provenance verified | Training eligible |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8B | 1,800 | 2,175 | 0 | 0 | 0 | 1,800 | 0 | 0 |
| 4B | 900 | 900 | 150 | 0 | 0 | 900 | 0 | 0 |
| 0.6B | 1,800 | 1,800 | 0 | 0 | 0 | 1,800 | 0 | 0 |

All source records are present in train/validation/held-out splits. The 4B change count is the new removal of unsupported IQR values; earlier arithmetic corrections are retained. Unresolved is a record-level status; the 8B turn register separately accounts for all 2,175 turns.
