"""Render evidence-linked reports from executed curation results."""
import collections
import json
from audit import OUT,sha,save

summary=json.loads((OUT/'summary.json').read_bytes())
verification=json.loads((OUT/'verification_results.json').read_bytes())
ledger=[json.loads(l) for l in (OUT/'dispositions.jsonl').read_bytes().splitlines()]
inventory=[json.loads(l) for l in (OUT/'source_inventory.jsonl').read_bytes().splitlines()]
coverage={'8b':'Prospective registered list_datasets call with a supplied project ID. Missing capabilities include ETL/EDA sequencing, analytics delegation, failure/recovery, partial execution and verified completion.',
          '4b':'Median finding selection with a recomputed synthetic median. Missing capabilities include variance, standard deviation, IQR, percentiles, covariance/correlation, quality, anomalies and forecasting.',
          '0.6b':'Ranked-bar selection, source reference, field mappings and single-component layout. Missing capabilities include other renderers, unsupported requests, blocked/no-data flows and independent rendering evaluation.'}
for model,s in summary.items():
    original=[e for e in ledger if e.get('model')==model and 'Insightos Datasets' in e['source']]
    counts=s['dispositions']
    prose=f'''# {model} clean successor acceptance

The desktop original package contributes {len(original)} record occurrences. Across original, historical, preservation and successor packages this audit inspected {s['source_occurrences']} occurrences, representing {s['unique_payloads']} unique payloads and {s['unique_conversations']} distinct message sequences. Repeated versions are counted as occurrences in the audit ledger and exported once in the clean dataset.

| Disposition | Source occurrences |
|---|---:|
| ACCEPTED | {counts.get('ACCEPTED',0)} |
| CORRECTED_WITH_EVIDENCE | 0 |
| REJECTED | {counts.get('REJECTED',0)} |
| QUARANTINED | {counts.get('QUARANTINED',0)} |
| PENDING_REVIEW | {counts.get('PENDING_REVIEW',0)} |

The clean package contains {s['accepted_unique']} accepted unique examples, all assigned to train. Validation and held-out are empty. Planning targets are 300/50/50 for 8B, 250/40/40 for 4B and 200/40/40 for 0.6B. They are acceptance-independent planning values.

{coverage[model]}

Every exported row passed the current model contract and an explicit semantic evidence replay. The provenance register records the original payload digest and review reason. The 8B fixture uses a registered typed proposal without claiming execution. The 4B fixture recomputes its supplied statistic. The presentation fixture rebuilds candidates from the retained chart fixture and validates the plan against those full candidates. Source checkouts for old live captures remain unresolved and none were admitted through an old ACCEPTED flag.

The verifier re-read exported files, checked manifest hashes, payload duplication and group isolation, and rejected {verification['models'][model]['negative_controls_rejected']} mutated target control(s). There is one unique accepted conversation in this package. There are zero cross-split pairs because evaluation splits are empty. This is insufficient evaluation diversity. No model evaluation or external human adjudication is claimed.

Current source compatibility is established for these retained fixtures by importing workspace validators. This does not establish compatibility of a deployed runtime. Complete source-level reasons for excluded records remain in ../dispositions.jsonl. Records with incompatible target schemas are rejected for this successor version. Structurally valid records with missing source/execution/semantic evidence remain quarantined. A future version can reconsider them using recovered evidence.

Training is unauthorized. This package has insufficient coverage and independent evaluation for training readiness.
'''
    (OUT/model/'acceptance_report.md').write_text(prose,encoding='utf8')

rows='\n'.join(f"| {m} | {s['source_occurrences']} | {s['unique_payloads']} | {s['accepted_unique']} | 0 | 0 |" for m,s in summary.items())
text=f'''# Phase 3.3.1 curation results

**NOT TRAINING READY.** Clean successor packages contain one verified synthetic training fixture per role. Historical and previous successor packages remain preserved. The reduced planning targets replace the earlier 1,440/180/180 volume assumption.

| Model | Audited source occurrences | Unique payloads | Accepted train | Validation | Held-out |
|---|---:|---:|---:|---:|---:|
{rows}

The audit discovers message records in JSONL and nested JSON under backend/training, consolidation, the desktop dataset workspace and preservation snapshots' backend/training directories. The complete path/size/digest inventory includes manifests, CSV fixtures, notebooks, reports, provenance and correction registers in those roots. Original source ordinal and complete payload digest identify every candidate occurrence. Auxiliary files are inventoried as evidence, while only records with a messages list are candidates. Evaluation fixtures discovered under these roots are also conservatively assessed and remain in their original files.

All retained examples use explicit synthetic fixtures. Selection does not rely on previous acceptance status. Current production validators are used unchanged. Semantic checks verify the prospective inventory argument and absence of success claims, recompute the median and finding selection, and rebuild visualization candidates with source reference checks. No targets were corrected in this curation release.

The audit rejects invalid response shapes, unknown tools/arguments and invalid presentation provenance. Valid schemas with incomplete evidence remain quarantined. Older checkout captures were reviewed for available equivalence evidence. Their target-level execution and semantic parity remains unresolved, so they were excluded from the clean splits. Original captures and earlier dispositions remain intact.

Reports distinguish repeated source occurrences from unique accepted exports. Exact accepted duplicates are collapsed by message digest. The three clean packages each have one conversation and no cross-split pairs. Near-duplicate cross-split leakage is zero vacuously. This result does not establish a diverse evaluation set. Independent validation and held-out workflows remain a readiness blocker.

Executed commands were audit.py, verify.py and reports.py in this directory. verification_results.json records export checks and mutated argument, finding-ID and result-reference negative controls. The verifier additionally rehashed {verification['preserved_v2_v3_files']} existing v2/v3 files against the source inventory. Training, tokenizer modifications and deployment actions were outside this curation pass.

Next work is to recover or generate independent source evidence for the missing capabilities listed in each model's acceptance report, validate targets with the same production checks and perform separate semantic adjudication. The small clean packages are usable acceptance fixtures. Their counts and empty evaluation splits prevent a training-readiness claim.
'''
(OUT/'CURATION_REPORT.md').write_text(text,encoding='utf8')
save(OUT/'artifact_hashes.json',{str(f.relative_to(OUT)):sha(f) for f in sorted(OUT.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='artifact_hashes.json'})
print('Reports and artifact hashes written')
