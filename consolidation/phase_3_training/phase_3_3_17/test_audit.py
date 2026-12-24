import collections,copy,hashlib,importlib.util,json
from pathlib import Path
import pytest
import audit
R=Path(__file__).resolve().parent
B=json.loads((R/'SOURCE_HASHES.json').read_bytes())
D=[json.loads(l) for l in (R/'RECORD_DISPOSITIONS.jsonl').read_bytes().splitlines()]
RAW=audit.records(B);BY_ID={x[3]['id']:x for x in RAW};P=Path(B['dataset_directory']);PAR=Path(B['parent_directory'])
PARENTS={s:(PAR/(s+'.jsonl')).read_bytes().splitlines() for s in audit.SPLITS}
TOK=json.loads((R/'TOKENIZER_AUDIT.json').read_bytes());TI={x['record_id']:x for x in TOK['records']}

@pytest.mark.parametrize('record',D,ids=[x['record_id'] for x in D])
def test_every_record_identity_disposition_and_provenance(record):
 s,line,raw,row=BY_ID[record['record_id']]
 assert record['split']==s and record['line']==line
 assert record['original_record_sha256']==hashlib.sha256(raw).hexdigest()
 assert record['target_sha256']==hashlib.sha256(row['messages'][-1]['content'].encode()).hexdigest()
 assert record['target_evidence_json']==row['messages'][-1]['content']
 assert record['disposition']=='QUARANTINE' and record['reason'] and record['reason_codes']
 assert record['reviewer_requirement']['required'] is True and record['reviewer_requirement']['approved'] is False
 assert record['training_authorized'] is False
 original=json.loads(PARENTS[s][record['provenance']['parent_line']-1])
 assert original==row and original['messages'][-1]['content']==row['messages'][-1]['content']
 assert record['provenance']['parent_record_sha256']==hashlib.sha256(PARENTS[s][record['provenance']['parent_line']-1]).hexdigest()
 assert record['provenance']['grounding_classification']=='UNKNOWN_OR_INCOMPLETE'
 assert row['source_type']=='synthetic' and row['approval_status']=='pending'

@pytest.mark.parametrize('record',D,ids=[x['record_id'] for x in D])
def test_every_contract_semantic_diagnostic_and_mask(record):
 row=BY_ID[record['record_id']][3];target=json.loads(row['messages'][-1]['content'])
 audit.SlimOrchestratorTurn.model_validate(target)
 assert audit.final_response_length_issue(target['response']) is None
 assert audit.Draft202012Validator(json.loads((P/'schemas/8b.json').read_bytes())).is_valid(target)
 assert record['structure']['embedded_schema_matches_current'] is True
 assert record['structure']['conversation_roles']==['system','user','assistant']
 assert 'contract_version' not in target and 'contract_version' not in audit.SlimOrchestratorTurn.model_json_schema()['properties']
 assert record['contract_reference']['contract_version_status']=='NOT_APPLICABLE_NO_VERSION_FIELD_IN_ACTUAL_ORCHESTRATOR_CONTRACT'
 t=TI[record['record_id']]
 assert t['parity'] and t['masking'] and t['collation'] and not t['overlength'] and not t['truncated']
 assert 0<t['target_tokens']<t['tokens']<=B['model_config']['max_sequence_length']
 assert t['hf_return_type'].endswith('.BatchEncoding')
 assert all(record['semantic']['checks'].values())
 assert record['semantic']['production_runtime_diagnostic']['full_production_replay'] is False

def test_all_records_and_split_counts():
 assert len(D)==len(BY_ID)==330
 assert collections.Counter(x['split'] for x in D)==dict(train=270,validation=30,held_out=30)
 assert len({x[3]['scenario_group'] for x in RAW})==330
 assert collections.Counter(x['decision'] for x in D)==dict(clarify=210,abstain=120)
 assert all(not json.loads(x[3]['messages'][-1]['content'])['tool_calls'] and not json.loads(x[3]['messages'][-1]['content'])['handoff_request'] for x in RAW)

def test_immutable_source_dataset_config_and_manifest():
 audit.verify_sources(B);manifest=json.loads((P/'manifest.json').read_bytes())
 assert audit.sha((P/'manifest.json').read_bytes())==B['dataset_manifest_sha256']
 assert audit.sha((P/'config.json').read_bytes())==B['model_config_sha256']
 for name,h in manifest['files'].items():assert audit.sha((P/name).read_bytes())==h
 assert B['model_config']['model_id']=='Qwen/Qwen3-8B'
 assert B['model_config']['revision']=='b968826d9c46dd6066d109eabc6255188de91218'
 assert (B['model_config']['lora']['rank'],B['model_config']['lora']['alpha'])==(16,32)

def test_semantic_risks_are_record_bound_not_approval():
 flags=collections.Counter(f['code'] for x in D for f in x['semantic']['risk_findings'])
 assert len(flags)==6 and set(flags.values())=={15}
 assert sum(bool(x['semantic']['risk_findings']) for x in D)==90
 assert sum(x['review_priority']=='PROVENANCE_FIRST_NO_ADDITIONAL_SEMANTIC_FLAG_FOUND' for x in D)==240
 for x in D:
  for f in x['semantic']['risk_findings']:assert f['evidence'] and f['reason'] and f['certainty']
 assert not any(x['disposition']=='ACCEPT_CANDIDATE' for x in D)

def test_no_fixture_or_production_provenance_invented():
 assert (P/'fixtures.jsonl').stat().st_size==0
 for x in D:
  p=x['provenance'];assert p['production_result_reference'] is None and p['independent_fixture_available'] is False
  assert p['source_record_semantically_identical'] and p['source_target_bytes_identical']
 assert json.loads((P/'source_review_manifest.json').read_bytes())['human_reviewed'] is False
 assert json.loads((P/'quality.json').read_bytes())['synthetic_replacement'] is False
 assert all(x[3]['source_type']=='synthetic' for x in RAW)

def test_independent_duplicates_leakage_and_domains():
 report=json.loads((R/'SPLIT_INTEGRITY.json').read_bytes())
 for kind,selector in [('record',lambda row:audit.canonical(row)),('conversation',lambda row:audit.canonical(row['messages'])),('prompt',lambda row:row['messages'][-2]['content']),('target',lambda row:row['messages'][-1]['content'])]:
  groups=collections.defaultdict(list)
  for s,_,_,row in RAW:groups[selector(row)].append((s,row['id']))
  duplicate=[v for v in groups.values() if len(v)>1]
  assert len(duplicate)==len(report['duplicate_groups'][kind])
  assert not any(len({s for s,_ in v})>1 for v in duplicate)
 assert len(report['duplicate_groups']['target'])==1 and len(report['duplicate_groups']['target'][0]['records'])==15
 assert not report['near_duplicate_candidates'] and not report['conflicting_identical_prompts']
 assert not report['scenario_cross_split'] and not report['intent_family_cross_split']
 assert len(report['domains_shared_all_splits'])==15
 assert {s:len(v) for s,v in report['intent_families_by_split'].items()}==dict(train=18,validation=2,held_out=2)

def test_existing_record_duplicate_negative_control_no_mutation():
 original=copy.deepcopy(RAW[0]);before=audit.canonical(original[3])
 result=audit.leakage([original,('validation',original[1],original[2],original[3])])
 assert result['duplicate_groups']['record'][0]['cross_split'] is True
 assert result['duplicate_groups']['target'][0]['cross_split'] is True
 assert audit.canonical(original[3])==before

def test_coverage_counts_match_dispositions_and_actual_targets():
 c=json.loads((R/'CAPABILITY_COVERAGE.json').read_bytes());index={x['record_id']:x for x in D}
 assert len(c)==25
 for x in c:
  selected=[index[i] for i in x['record_ids']]
  assert len(selected)==x['supporting_records']==sum(x['split_distribution'].values())==sum(x['dispositions'].values())
  assert collections.Counter(r['split'] for r in selected)=={s:v for s,v in x['split_distribution'].items() if v}
  assert x['dispositions']['QUARANTINE']==x['supporting_records'] and x['dispositions']['ACCEPT_CANDIDATE']==0
  assert x['production_reference'] and x['confidence']
 for key in ['A_specialist_selection','A_tool_selection','A_task_routing','A_handoff_payload','B_answer_sufficient','B_avoid_unnecessary_clarification','D_failure_vs_success','D_persisted_evidence','E_backend_grounding','E_result_id_preservation','E_model_vs_backend']:
  assert next(x for x in c if x['capability_id']==key)['supporting_records']==0

def test_context_diagnostics_are_not_independent_replay():
 errors=[]
 for _,_,_,row in RAW:
  turn=audit.SlimOrchestratorTurn.model_validate_json(row['messages'][-1]['content'])
  try:audit.validate_runtime_turn(turn,user_message=row['messages'][-2]['content'],trusted_failed_tool_counts={},prior_verified_profiles=set(),prior_successful_tools=set())
  except ValueError as e:errors.append(str(e))
 assert len(errors)==15
 assert sum(not x['semantic']['production_runtime_diagnostic']['passed'] for x in D)==15

def test_all_human_review_defaults_false():
 t=json.loads((R/'HUMAN_REVIEW_TEMPLATE.json').read_bytes())
 assert t['not_valid_generation_register'] is True
 for field in ['human_approved','dataset_approved','dataset_policy_approved','production_approved','training_authorized']:assert t[field] is False
 assert t['reviewer_identity']=='' and t['approval_timestamp'] is None
 assert t['generation_evaluation']['human_approved'] is False and t['generation_evaluation']['records']==[]
 assert len(t['decisions'])==330
 for x in t['decisions']:assert x['approved'] is False and x['review_decision']=='PENDING' and not x['reviewer_identity'] and x['reviewed_at'] is None

def test_unapproved_template_rejected_by_existing_evaluation_gate():
 spec=importlib.util.spec_from_file_location('audit_eval_only',R.parent/'phase_3_3_16/runtime.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 cfg,_,sets=m.load_package(P,'8b',B['dataset_manifest_sha256']);selected,status=m.approved_evaluation_records(cfg,sets)
 assert selected==[] and status['status']=='BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER'
 path=R/'HUMAN_REVIEW_TEMPLATE.json'
 with pytest.raises(PermissionError):m.approved_evaluation_records(cfg,sets,path,m.digest(path))

def test_register_search_rejects_test_approvals_and_records_limits():
 x=json.loads((R/'EVALUATION_REGISTER_AUDIT.json').read_bytes())
 assert x['status']=='BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER' and x['genuine_approved_registers']==0
 assert x['historical_and_test_artifacts_searched'] and x['generation_run'] is False
 assert x['counts']['archive_json']>0 and x['counts']['json']>0
 assert all(not c['current_approval_verified'] and c['classification']=='TEST_ONLY_NOT_HUMAN_APPROVAL' for c in x['candidates'])
 assert x['issues']

def test_no_input_record_mutation_and_deterministic_audit():
 source=audit.records(B);before=[audit.canonical(x[3]) for x in source]
 out,_,_=audit.audit(B,TOK)
 assert [audit.canonical(x[3]) for x in source]==before
 assert [audit.canonical(x) for x in out]==[audit.canonical(x) for x in D]
 assert audit.records(B)==source

def test_saved_kaggle_mount_evidence_and_source_drift_preserved():
 assert B['kaggle_mount']=='/kaggle/input/datasets/nithinchandrab/kaggle-input-8b'
 assert any(x.get('inference_multi_gpu_status')=='INFERENCE_MULTI_GPU_VERIFIED' for x in B['kaggle_saved_outputs']['17'])
 assert json.loads((R/'KAGGLE_EXECUTION_AUDIT.json').read_bytes())['api_compatibility']['warmup_mechanism']=='WARMUP_STEPS_FLOAT_RATIO'
 assert audit.sha(Path(B['kaggle_evidence_path']).read_bytes())==B['kaggle_evidence_sha256']
 drift=json.loads((R/'SOURCE_DRIFT_REPORT.json').read_bytes())
 assert drift['baseline_overwritten'] is False and drift['audit_writes_backend_source'] is False
 for x in drift['changes']:assert B['files'][x['path']]['sha256']==x['frozen_sha256']
 audit.verify_sources(B)
