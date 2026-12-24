# Dataset policy and authorization correction

The earlier Phase 3.3.11 handoff incorrectly treated wholesale synthetic replacements as an authorized repair of existing corpora. Those alternatives remain clearly labelled but are not accepted under the existing-datasets policy. The original 4B/0.6B evidence gaps are unresolved. Production suitability is not established for any model by this pilot.

Section 9 previously derived dataset approval and owner authorization from the run switch and hard-coded GPU review and production-contract acceptance to true. That was incorrect. Every human approval now defaults independently to false, and reviewed artifact hashes default to empty strings. Toggling the run switch cannot supply those decisions.

Required decisions are owner training authorization, dataset acceptance, dataset-policy acceptance, GPU preflight review, and pilot-contract review. Synthetic replacement corpora additionally require explicit synthetic-dataset acceptance. The runtime enforces each independently and retains manifest/config/GPU evidence binding. `pilot_contract_reviewed` replaces `production_contract_accepted`; no pilot flag asserts production acceptance. Production approval remains false in the artifacts and export policy.

| Model | Pilot usefulness | Production suitability |
|---|---|---|
| 8B | Limited refusal/clarification subset | Incomplete orchestrator coverage |
| 4B | Unapproved synthetic finding-selection alternative | Not established |
| 0.6B | Unapproved synthetic presentation-generation alternative | Not established |

Six CPU regression tests cover the literal false/empty defaults, switch-only denial, independent approval checks, incorrect identity hashes, and disabled training. They never construct a model, Trainer, or optimizer. Actual GPU preflight, training, convergence, export/reload, and production readiness remain untested. No training was run as part of this correction.

Reproduce focused checks:

```powershell
.\.venv\Scripts\python.exe -m pytest consolidation/phase_3_training/phase_3_3_11_repaired/test_approval_gates.py -q -p no:cacheprovider
```

The corrected notebooks and input ZIPs have new manifest identities; use only matching artifacts from the resealed bundle. Older downloaded copies retain the defective defaults and should be replaced.
