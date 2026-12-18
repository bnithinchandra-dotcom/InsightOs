# Phase 3.3.1 curation results

**NOT TRAINING READY.** Clean successor packages contain one verified synthetic training fixture per role. Historical and previous successor packages remain preserved. The reduced planning targets replace the earlier 1,440/180/180 volume assumption.

| Model | Audited source occurrences | Unique payloads | Accepted train | Validation | Held-out |
|---|---:|---:|---:|---:|---:|
| 8b | 16770 | 3650 | 1 | 0 | 0 |
| 4b | 16400 | 2771 | 1 | 0 | 0 |
| 0.6b | 18001 | 1802 | 1 | 0 | 0 |

The audit discovers message records in JSONL and nested JSON under backend/training, consolidation, the desktop dataset workspace and preservation snapshots' backend/training directories. The complete path/size/digest inventory includes manifests, CSV fixtures, notebooks, reports, provenance and correction registers in those roots. Original source ordinal and complete payload digest identify every candidate occurrence. Auxiliary files are inventoried as evidence, while only records with a messages list are candidates. Evaluation fixtures discovered under these roots are also conservatively assessed and remain in their original files.

All retained examples use explicit synthetic fixtures. Selection does not rely on previous acceptance status. Current production validators are used unchanged. Semantic checks verify the prospective inventory argument and absence of success claims, recompute the median and finding selection, and rebuild visualization candidates with source reference checks. No targets were corrected in this curation release.

The audit rejects invalid response shapes, unknown tools/arguments and invalid presentation provenance. Valid schemas with incomplete evidence remain quarantined. Older checkout captures were reviewed for available equivalence evidence. Their target-level execution and semantic parity remains unresolved, so they were excluded from the clean splits. Original captures and earlier dispositions remain intact.

Reports distinguish repeated source occurrences from unique accepted exports. Exact accepted duplicates are collapsed by message digest. The three clean packages each have one conversation and no cross-split pairs. Near-duplicate cross-split leakage is zero vacuously. This result does not establish a diverse evaluation set. Independent validation and held-out workflows remain a readiness blocker.

Executed commands were audit.py, verify.py and reports.py in this directory. verification_results.json records export checks and mutated argument, finding-ID and result-reference negative controls. The verifier additionally rehashed 44 existing v2/v3 files against the source inventory. Training, tokenizer modifications and deployment actions were outside this curation pass.

Next work is to recover or generate independent source evidence for the missing capabilities listed in each model's acceptance report, validate targets with the same production checks and perform separate semantic adjudication. The small clean packages are usable acceptance fixtures. Their counts and empty evaluation splits prevent a training-readiness claim.
