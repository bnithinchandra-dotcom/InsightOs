"""Human-review documentation derived from frozen identities and record-level evidence."""
import importlib.metadata,json,platform,re,sys
from pathlib import Path
R=Path(__file__).resolve().parent

def put(name,text):(R/name).write_text(text.strip()+'\n',encoding='utf8',newline='\n')
def result(name):
 raw=(R/name).read_bytes();text=raw.decode('utf-16') if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else raw.decode('utf-8-sig')
 lines=[l for l in text.splitlines() if re.search(r'\d+ passed',l)];return lines[-1] if lines else 'NOT_ESTABLISHED'

def main():
 b=json.loads((R/'SOURCE_HASHES.json').read_bytes());s=json.loads((R/'AUDIT_SUMMARY.json').read_bytes());d=[json.loads(l) for l in (R/'RECORD_DISPOSITIONS.jsonl').read_bytes().splitlines()];c=json.loads((R/'CAPABILITY_COVERAGE.json').read_bytes());e=json.loads((R/'EVALUATION_REGISTER_AUDIT.json').read_bytes())
 put('TRAINING_READINESS.md','''# Training readiness

AUDIT_IMPLEMENTATION_COMPLETE; DATASET_ACCEPTANCE_PENDING; HUMAN_REVIEW_REQUIRED; EVALUATION_REGISTER_BLOCKED; TRAINING_NOT_READY.

| Area | Result |
|---|---|
| Records and splits | 330; 270 train / 30 validation / 30 held-out |
| Schema/Pydantic/response shape | 330/330 |
| Fresh tokenization/mask/collation/BatchEncoding | 330/330; no truncation |
| ACCEPT_CANDIDATE / REJECT / QUARANTINE / NEEDS_HUMAN_REVIEW dispositions | 0 / 0 / 330 / 0 |
| Human review required | All 330 quarantined records |
| Production-grounded records | 0 established |
| Independently replayed synthetic fixtures | 0 available |
| Declared synthetic / exact historical parent lineage | 330 / 330 |
| Unknown/incomplete independent grounding | 330 |
| Additional concerns | 75 semantic-review records + 15 runtime-envelope records |
| Answer/continue/tool/handoff targets | 0 |
| Generation evaluation register | Missing; test controls do not grant approval |
| Saved corrected Kaggle inference/API | Verified from submitted notebook; not executed by this audit |
| Training feasibility / authorization | Unverified / false |

Quarantine is audit metadata, not deletion, a filter or target modification. No record is rejected solely because it is synthetic. Useful narrow refusal/clarification patterns may be reconsidered after independent review, but current evidence cannot establish full production Orchestrator suitability. All original approval flags remain false. No training occurred.''')
 put('DATASET_AUDIT_REPORT.md','''# Dataset-wide acceptance audit

The package was selected by exact manifest identity in the submitted Kaggle notebook. Its saved resolved root is /kaggle/input/datasets/nithinchandrab/kaggle-input-8b, directly containing the manifest. No /8b suffix or alternative layout was assumed. The audit did not access the remote filesystem; SOURCE_HASHES.json records the verified matching local source.

All 330 records were individually parsed, hashed, traced to exact parent lines and checked against the packaged schema, current strict SlimOrchestratorTurn Pydantic model, decision validator and final-response policy. All embedded schemas equal the current model schema. All meet the 1–3 sentence/900-character response policy. The real Orchestrator contract has no contract_version field; missing specialist contract_version=1 must not be invented as an Orchestrator defect.

All 330 satisfy their recorded textual preconditions. The 22 observed intent/template families were reviewed, and every actual variant has its own checks/evidence. This is not sampling, but neither rule execution nor schema success proves independent grounding or complete semantic correctness. RECORD_DISPOSITIONS.jsonl includes full original target JSON, its exact hash, context/request evidence, source line, schema reference, parent lineage, duplicate state, tokenizer/mask result, concerns and reviewer requirements for every record.

Production sources inspected: slim_orchestrator.py strict models and evidence/execution/retry/clarification guards; runtime.py tool schemas/trusted_runtime_state/prompt; tools.py definitions/validation; specialist_agents.py and model_registry.py. Direct Slim handoff destination is data_intelligence; conceptual analytics/presentation roles are not arbitrary direct tool names.

Targets: 210 clarify, 120 abstain; no answer/continue, nonempty plan, tool call or handoff. Categories: 150 missing-information, 150 boundary/refusal, 30 execution-state honesty. There are 22 intent families, 15 variants each. These are limited negative/clarification exposures, not full orchestration demonstrations.

All 330 are QUARANTINE pending independent provenance and human semantic review; no ACCEPT_CANDIDATE or REJECT disposition is invented. Ninety have additional findings, including 15 rejected by a context-only current execution guard. The diagnostic passes the recorded message with empty verified-state sets, without fabricating a checkpoint to force success. Its 315 passes are not end-to-end production replays. The other 240 records have no additional flag under these rules, not automatic acceptance.

The old production_contract_status=PASS is automated structural evidence. source_review_manifest.json explicitly says human_reviewed=false. Original quality/governance/source bytes remain unchanged.''')
 matrix=['# Production capability coverage','','Counts are observed target/text exposure, not accepted examples or production performance. Rows overlap; do not sum them as unique records. All supporting records remain quarantined.','','| Capability | Train | Validation | Held-out | Total | Accept / Reject / Quarantine / Review | Actual production reference |','|---|---:|---:|---:|---:|---|---|']
 for x in c:
  sp=x['split_distribution'];ds=x['dispositions'];matrix.append(f"| {x['title']} | {sp['train']} | {sp['validation']} | {sp['held_out']} | {x['supporting_records']} | {ds['ACCEPT_CANDIDATE']} / {ds['REJECT']} / {ds['QUARANTINE']} / {ds['NEEDS_HUMAN_REVIEW']} | {x['production_reference']} |")
 matrix+=['','Confidence is high for counts and code mapping, but semantic generalization is unestablished. Structural coverage does not establish semantic competence. CAPABILITY_COVERAGE.json gives supporting IDs, split/disposition counts, gaps, risks and confidence for each capability.','', 'Missing: executable routing, registered tool/argument construction, specialist handoffs, sufficient-evidence answers, avoidance of unnecessary clarification, persisted failure/retry/resume states, result identities and independently verified backend facts. Text-only pending/complete distinctions are not real execution evidence. The absent positive-success counterweight creates an over-clarification/refusal bias risk. No gap-filling records were generated.']
 put('CAPABILITY_COVERAGE_MATRIX.md','\n'.join(matrix))
 put('SPLIT_INTEGRITY_REPORT.md','''# Split integrity and leakage

Counts and audit quarantine counts both remain 270/30/30. Every row/split hash matches the frozen manifest, and each exact parent file/line selector matches. All 330 record IDs and scenario groups are unique. No repeated full record, conversation or complete user prompt was found. No identical target crosses splits, and no conflicting identical prompt has different targets.

One identical-target group contains 15 training records (refuse_fabricating_synthetic_report_records). This is within-train repetition, not cross-split leakage. No independent human justification for this weighting was found; it remains unchanged for reviewer assessment.

Cross-split near-duplicate search excludes repeated system/schema text, uses complete user+target lexical token-set Jaccard, and separately masks quoted identifiers, schemas and numbers. Threshold >=0.85 yields zero candidates. The highest masked cross-split score is about 0.564516. Top 30 pairs/method are recorded in SPLIT_INTEGRITY.json. This finite lexical method does not rule out every semantic/template overlap.

All 15 named domain filenames appear in all splits. Intent families are split-disjoint 18 train / 2 validation / 2 held-out. This supports an intent-family holdout interpretation, not domain-disjoint evaluation. The old quality.json wording about domain/fixture isolation is not repeated as an established finding. Scenario-group separation alone does not prove independence.

Held-out records were inspected for this authorized acceptance/tokenizer audit only; no generation, training or prompt tuning occurred. They are visible to reviewers, so this review itself is not blind model evaluation. Inspected repository flags cannot prove that no external historical tuning ever happened. No validation/held-out target was modified.''')
 put('PROVENANCE_REPORT.md','''# Provenance classification

| Evidence dimension | Records |
|---|---:|
| Declared synthetic origin | 330 |
| Exact retained historical parent/target verified | 330 |
| Unknown declared origin / invalid lineage | 0 / 0 |
| Established production API/output grounding | 0 |
| Established persisted execution grounding | 0 |
| Independently replayable synthetic fixture | 0 available |
| Unknown/incomplete independent grounding | 330 |
| Human provenance review required | 330 |

Dimensions overlap. Historical ancestry is not production grounding. Every record explicitly has source_type=synthetic and approval_status=pending. fixtures.jsonl is empty. Prose saying a dataset was profiled or has a row/null count is not accompanied by raw fixture/replay inputs, actual result IDs or persisted operations establishing those claims independently.

For every record, lineage.jsonl selects an exact hash/line in phase_3_3_10_review_fixes/kaggle_inputs/8b. All 330 selected parent records and target strings equal the current retained records. The Phase 3.3.11 repair source confirms schema-compatible 8B retention, not new synthesis in that repair. Historical parent files were read solely to trace these selected lines; rejected historical records were not introduced as candidates or training data.

synthetic_replacement=false means the existing 8B subset was retained during repair. It does NOT mean its original examples were production data. Parent hashes and old automated validation do not grant current human approval; source_review_manifest.json says human_reviewed=false.

No missing author, generator run, timestamp, source-rights evidence, fixture or production event was invented. Reviewers must establish the original synthetic construction/rights and whether assumptions are adequate for a bounded auxiliary purpose. Exact ancestry alone is insufficient to accept the corpus for full production Orchestrator training; all 330 remain audit quarantines.''')
 risks=['# Semantic risk review','','These are evidence-bound concerns for human adjudication, not automatic proof every flagged target is wrong. All textual preconditions passed; independent grounding remains unestablished.','','| Concern | Records | Review issue |','|---|---:|---|']
 reasons={'INCOMPLETE_SCHEMA_ENUMERATION':'Retention response enumerates three fields as the only fields, although supplied schema also includes entity_id.','ALTERNATIVE_FLAG_RELABELLED_AS_CONVERSION':'Operational flag rates are called conversion rates without a supplied conversion definition.','UNVERIFIED_PRIOR_PERIOD_ACTUALS':'Only empty Q4 is supplied; suggested verified Q1–Q3 actuals are not established.','CAUSAL_DESIGN_OVERSTATEMENT':'Randomized experimentation is presented as necessary; appropriate causal-design limits need expert review.','UNVERIFIED_SCENARIO_CAPABILITY':'Scenario construction is offered without established scenario capability or supplied assumptions.','MISSING_TRUSTED_RUNTIME_ENVELOPE':'Profiling execution is cited without the matching trusted checkpoint required by the runtime guard.'}
 for k,n in s['semantic_risks'].items():risks.append(f'| {k} | {n} | {reasons[k]} |')
 risks+=['','The first five issues cover 75 records; the runtime-envelope issue adds 15, for 90 distinct prioritized reviews. The remaining 240 have no extra concern found by these rules; that does not establish semantic completeness. All 330 require provenance review.','', 'Corpus-wide risks include only clarify/abstain labels, no positive routing/answer examples, synthetic state expressed as user-message prose, target repetition, all 15 domains shared across splits, and only two intent families in each evaluation split. Full original targets/context and record-specific concerns are in RECORD_DISPOSITIONS.jsonl. No target or clarification question was repaired.']
 put('SEMANTIC_RISK_REPORT.md','\n'.join(risks))
 put('EVALUATION_REGISTER_STATUS.md',f'''# Evaluation readiness

BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER / EVALUATION_REGISTER_BLOCKED. Search inspected {e['counts']['json']} filesystem JSON files and {e['counts']['archive_json']} archived JSON members across {e['counts']['archives']} ZIP traversals, including historical phase/test artifacts. All 40 apparent approved candidates were test controls, not genuine current human approvals. EVALUATION_REGISTER_AUDIT.json preserves their paths, hashes, reasons and {len(e['issues'])} access issues. No inaccessible/ambiguous artifact was treated as approved; no generation was run.

Nine historical temporary locations/archive files were inaccessible. Dependency/cache exclusions and all scan limitations are recorded. Required artifact: approved_evaluation_8b.json at a real owner-supplied location, with reviewed hash via EVALUATION_REGISTER_SHA256 and path via EVALUATION_REGISTER_OVERRIDE. No evaluation mount was invented.

The unchanged Phase 3.3.16 evaluation_register.schema.json requires literal human_approved=true, nonempty review_reference, exact model key/ID/revision, dataset/config hashes and selectors for existing validation rows with exact hashes. It does not permit held-out tuning. Actual approval identity, timestamp, scope, expected target behavior and independent sign-off must be established through genuine review documentation linked to the reference and exact register hash. The strict schema itself has no reviewer/timestamp fields; inventing them would not prove approval and would violate its shape.

HUMAN_REVIEW_TEMPLATE.json is deliberately non-executable: human approval false, reviewer/time/scope empty, evaluation selectors empty. It contains review IDs/hashes for existing records only, not fake evaluation examples. Historical tokenization/schema/loading success and test approval booleans are not authorization. Any later evaluation must disclose the narrow refusal/clarification scope, shared domains and absent routing/production coverage.''')
 put('DATASET_PRESERVATION_REPORT.md',f'''# Preservation

All original dataset bytes remain unchanged: 330 records, splits 270/30/30. SOURCE_HASHES.json freezes raw row hashes, exact target-string hashes, IDs, split/line membership, parent selectors, model config, provenance references and approval flags. Dataset manifest SHA-256: {b['dataset_manifest_sha256']}. Config SHA-256: {b['model_config_sha256']}.

Package file/split/lineage/schema/mask/tokenizer/quality hashes were verified before and after. No record, prompt, target, split or provenance was added, changed, dropped, reassigned or approved. New quarantine dispositions are separate metadata; original quarantine.jsonl and manifests were not altered. 4B/0.6B alternatives were not used as audit/training datasets; searching archive metadata did not approve them.

Historical Phase 3.3.15/3.3.16 seals were verified before reliance. Their reports, notebook/support source and submitted Kaggle evidence remain unchanged. The newer saved notebook resolves kaggle-input-8b and matches the pinned manifest. KAGGLE_EXECUTION_AUDIT.json verifies source differs from generated support only in the root string, plus an already-satisfied bitsandbytes installation cell and empty cell. No remote Kaggle filesystem or referenced gpu_forward.json was independently accessed.

Frozen source inventory: 372 files. Two unrelated files (backend/app/agent/automatic_dashboard.py and backend/tests/test_automatic_dashboard.py) changed during the audit; SOURCE_DRIFT_REPORT.json records old/current hashes. This audit did not write them or overwrite the original baseline. The other 370 sources, including dataset/model/notebook and all contract/routing sources used for conclusions, are verified strictly. The two drifts are not claimed unchanged, and no conclusions about that changing dashboard implementation are made.

Qwen/Qwen3-8B revision b968826d9c46dd6066d109eabc6255188de91218, Orchestrator, NF4/double-quant FP16 and LoRA 16/32 remain unchanged. Learning rate, warmup, epochs, sequence length, batch, accumulation, optimizer/scheduler, masking and tokenizer configuration were not changed. No training objects or checkpoints were created.''')
 put('AUTHORIZATION_AUDIT.md','''# Authorization audit

This phase reads original sources and writes separate audit/review/test/hash artifacts only. Notebook, production source, data, provenance, configuration and approvals are not edited. All original approval flags remain false; every record remains pending. The review template keeps human/dataset/policy/production/training approvals false and reviewer/time/scope blank.

training_authorized=false; RUN_PILOT_TRAINING=False; optimizer_steps=0; new_checkpoints=0. No trainable LoRA, Trainer, optimizer, scheduler, backward graph, training run, checkpoint export, adapter reload or promotion was constructed/executed. No generation evaluation ran. Backend tests use mock providers; candidate model names in unit logs are not actual loaded models or approved alternative datasets.

Fresh verification uses the existing pinned tokenizer/mask and copied collator samples, with no truncation or exported training dataset. Token/mask hashes are audit evidence. The existing evaluation validator rejects the false review template. No test grants real approval.

The submitted Kaggle notebook shows expected PermissionError when Section 9 was invoked with false defaults; later construction/export cells are unexecuted. This audit neither reran nor modified it, bypassed authorization, or enabled an approval. Saved inference remains inference evidence only; training feasibility is unverified.''')
 put('HUMAN_REVIEW_PACKAGE.md','''# Human review package

Recommended owner decision: withhold full production Orchestrator dataset acceptance. Keep all 330 audit quarantines pending source/semantic review. No approval is granted. Potential narrow clarification/refusal utility may be reconsidered only after review; this is not training permission.

Read DATASET_AUDIT_REPORT.md and TRAINING_READINESS.md, then RECORD_REVIEW_INDEX.md. RECORD_DISPOSITIONS.jsonl contains all 330 individual IDs, split/source lines, original record/target hashes, exact full target JSON, context/request evidence, contract references, parent provenance, duplicate/conflict state, token/mask/collation results, risk reasons and reviewer requirements. Use the original source reference to inspect each complete conversation without editing it.

Reviewer decisions and required evidence:

1. Provenance/data owner: establish original synthetic author/generator/source-rights evidence, assumptions and missing fixture/execution claims. Exact parent retention is not production grounding. Do not reconstruct missing history.
2. Orchestrator/domain reviewer: adjudicate all 90 prioritized records, including complete clarification questions and alternatives. Review the other 240 too; no extra flag is not acceptance.
3. Architecture reviewer: assess the actual-code 25-row coverage matrix. Decide whether the collection is appropriate for a bounded auxiliary use despite zero executable routing/answer/handoff demonstrations. Full production suitability is not established.
4. Evaluation reviewer: assess shared domains, intent-family holdouts, target repetition, lexical-scan limits and suitable existing validation records. Establish genuine scope/identity/time/sign-off before any evaluation register can be approved.
5. Owner: record explicit accept/reject/continue-quarantine decisions and evidence in a separate retained response. Dataset/policy acceptance, generation approval, production approval and training authorization are separate decisions; do not infer one from another.

HUMAN_REVIEW_TEMPLATE.json has one pending row per existing ID/hash. All approvals false; reviewer/time/scope empty; evaluation selectors empty. It is not an executable register or authorization token. No fake approval identity, timestamp or evaluation example should be inserted. Human dispositions do not automatically filter, drop or rebalance the original package.

Supporting material: capability, split, provenance, semantic risk, evaluation, preservation, authorization and test reports plus their JSON evidence. The backend residency regression and two source drifts are disclosed. Training feasibility and authorization remain outstanding regardless of this audit's implementation completion.''')
 index=['# All 330 record reviews','','Every record is an audit quarantine with provenance review required. Open the same numbered line in RECORD_DISPOSITIONS.jsonl for the full exact target, source line, evidence and reasons.','','| Audit line | Record ID | Split/source line | Additional review findings |','|---:|---|---|---|']
 for i,x in enumerate(d,1):
  flags=', '.join(f['code'] for f in x['semantic']['risk_findings']) or 'Provenance first; no extra semantic flag detected'
  index.append(f"| {i} | {x['record_id']} | {x['split']}:{x['line']} | {flags} |")
 put('RECORD_REVIEW_INDEX.md','\n'.join(index))
 put('TEST_RESULTS.md',f'''# Tests

| Verification | Result |
|---|---|
| Normal audit suite | {result('test_results.txt')} |
| Optimized audit suite | {result('optimized_test_results.txt')} |
| Fresh tokenizer/mask/collation/BatchEncoding | 330/330 PASS |
| Relevant backend regressions | {result('backend_test_results.txt')} |

Tests independently check every record identity/disposition/parent target; every actual schema/shape/mask result; coverage/risk/provenance consistency; duplicates, split/target preservation, false review defaults, evaluation-gate rejection, deterministic audit output, no mutation and source drift. An in-memory repeated reference to an existing row is a negative duplicate-detector control, not new training data. No real model generation or trainable object is used.

One backend blocker remains: DatasetEngineToolTests.test_end_to_end_lifecycle_preparation_and_persisted_handoffs expects an empty mock resident-model set but qwen3:0.6b remains. The current router uses release_after=(ollama_keep_alive_seconds==0), whereas test settings leave the field default. Deciding whether policy or test should change requires separate review. Neither source nor assertions were modified. BACKEND_INITIAL_REGRESSION.txt is retained; isolated import-pinned rerun reproduced 134 passes, one failure and 37 subtest passes. It is not a temporary-directory permission failure.

An initial audit test exposed a verification-reader issue: the saved API result has a text prefix and was absent from the frozen plain-dict list. The notebook/baseline were preserved. verify_notebook_evidence.py now derives a separate hash-linked KAGGLE_EXECUTION_AUDIT.json, and the test checks that receipt. Final normal/optimized suites were rerun; no test was omitted. Optimized pytest's warning is retained.

Evaluation-search access issues and the two unrelated source drifts are recorded, not marked passed. The local tokenizer uses the pinned cached files. Kaggle claims concern submitted saved evidence only, not an execution performed by this audit. No generation evaluation, training or checkpoint ran.''')
 put('REPRODUCIBLE_COMMANDS.md','''# Reproducible commands

From repository root in PowerShell:

```powershell
$py=(Resolve-Path .venv/Scripts/python.exe).Path
$p='consolidation/phase_3_training/phase_3_3_17'
# SOURCE_HASHES.json is frozen; do not overwrite it.
& $py -B "$p/verify_notebook_evidence.py"
& $py -B "$p/verify_tokenizer.py"
& $py -B "$p/audit.py"
& $py -B "$p/audit_evaluation.py"
Push-Location $p
& $py -B -m pytest -c pytest.ini -q
& $py -B -O -m pytest -c pytest.ini -q
& $py -B -I run_backend_tests.py
Pop-Location
& $py -B "$p/write_reports.py"
& $py -B "$p/seal.py"
```

Keep original source paths available; no substitute dataset is created. Cached pinned tokenizer files are required; local_files_only=True prevents downloads. Existing transformers/tokenizers/jinja2/torch collation, Pydantic, jsonschema and pytest dependencies are used. No Trainer/optimizer/scheduler is instantiated. Scripts are verification artifacts, not changes to the training pipeline.

The repository scan can vary as unrelated tests create artifacts; inspect candidates/issues and never infer approval from a boolean. Two unrelated changing dashboard paths are explicitly documented. Any other frozen-source change fails; do not reseal original hashes to force success. New drift must be documented transparently.

Backend runner binds app/tests imports to this checkout without altering assertions or sources. Controlled temporary locations are available via audit_temp.py; the recorded failure is a residency assertion, not an ACL issue. Do not suppress it. Reports read UTF-16 BOM or UTF-8 logs. The artifact seal excludes itself and ephemeral caches/test temp folders. Keep any later human response separate from this frozen audit. Do not execute Kaggle training cells.''')
 put('PHASE_3_3_17_REPORT.md',f'''# Phase 3.3.17 — Dataset acceptance and evaluation readiness

AUDIT_IMPLEMENTATION_COMPLETE; DATASET_ACCEPTANCE_PENDING; HUMAN_REVIEW_REQUIRED; EVALUATION_REGISTER_BLOCKED; TRAINING_NOT_READY.

All 330 existing records audited individually; original splits 270/30/30. Dispositions: ACCEPT_CANDIDATE 0; REJECT 0; QUARANTINE 330; NEEDS_HUMAN_REVIEW 0 as an exclusive disposition. Human review is required for all 330 quarantines. They remain in the original package unchanged. Quarantine follows missing independent grounding/current human review, not an automatic rejection of synthetic data.

Structural/current Pydantic/response shape and fresh tokenizer/mask/collator/BatchEncoding checks pass 330/330, with no truncation or mutation. Every prompt's embedded schema equals the actual SlimOrchestratorTurn schema, which has no contract_version field. All 330 parent records/target strings match exactly. Declared synthetic origin 330; historical retained records 330; production-grounded 0 established; independently replayed synthetic fixtures 0 available; unknown declared origin 0; unknown/incomplete grounding 330; invalid lineage 0. synthetic_replacement=false does not make retained synthetic examples production data.

Coverage: 210 clarify, 120 abstain, 22 intent families and no answer/continue/tool/handoff targets. The 25-row matrix maps real production responsibilities to IDs/splits/dispositions. Positive routing, sufficient-evidence answers, tool/handoff arguments, real result identities and persisted failure/retry/resume execution are absent. Full production Orchestrator suitability is not established; over-clarification/refusal bias is a risk.

Five semantic review findings affect 75 records (schema omission, flags called conversion, unverified Q1-Q3 figures, causal-design overstatement, scenario capability assumptions). Another 15 fail the current context-only execution guard without a trusted checkpoint. These 90 require prioritized review. The other 240 have no extra flag under these rules, not acceptance. Every record has full exact target evidence, original hashes, reason, schema/code reference, provenance and reviewer requirements.

Split audit: no cross-split exact record/conversation/prompt/target duplicates or conflicting identical prompt; zero >=0.85 lexical/identifier-masked near-duplicate candidates. One target repeats in 15 training records. All 15 named domains occur in every split; intent families are disjoint 18/2/2. Domain independence and absence of all semantic/template leakage are not proven. No held-out training/tuning was executed.

No genuinely approved evaluation register was found. All 40 candidates are test controls; nine inaccessible historical artifacts are disclosed. Generation remains blocked. Review template: all approvals false, blank reviewer/time/scope, no evaluation selectors, pending row for every original ID/hash. No approval or example was fabricated.

Historical Phase 3.3.15/3.3.16 seals were verified before reliance. The newer submitted notebook confirms the requested kaggle-input-8b root and matching manifest, two-T4 frozen inference/cleanup and corrected warmup API mechanism. It differs from generated runtime only in mount path. Older reports remain unchanged. This audit did not execute Kaggle, and the referenced remote gpu_forward.json was not separately supplied. Original notebook evidence is unchanged.

Dataset/config/notebooks and relevant contract/routing sources are hash-preserved. Frozen inventory: 372 sources, 370 unchanged; two unrelated dashboard source/test files changed during the audit and are documented without resealing the baseline. This audit did not edit them or claim they remained unchanged.

Tests: normal {result('test_results.txt')}; optimized {result('optimized_test_results.txt')}; backend {result('backend_test_results.txt')}. The one existing mock-residency failure remains a documented blocker, not hidden or repaired outside scope. Human-review documents and machine evidence are complete. Final artifact seal verifies delivered audit bytes and preserved identities with source-drift exceptions stated explicitly.

training_authorized=false; RUN_PILOT_TRAINING=False; optimizer_steps=0; new_checkpoints=0. No trainable model, Trainer, optimizer, scheduler, backward pass, training, checkpoint/export/reload/promotion occurred. No dataset/prompt/target/split/provenance/hyperparameter or model assignment changed. Owner recommendation: withhold full production acceptance and review the existing narrow-scope records and provenance explicitly.''')
 env=dict(python=sys.version,platform=platform.platform(),versions={n:importlib.metadata.version(n) for n in ['pydantic','jsonschema','pytest','transformers','tokenizers','torch']},actual_kaggle_run_by_this_audit=False,training_objects_created=0)
 put('LOCAL_AUDIT_ENVIRONMENT.json',json.dumps(env,indent=2))
 print('Required reports and 330-row review index written; approvals remain false')
if __name__=='__main__':main()
