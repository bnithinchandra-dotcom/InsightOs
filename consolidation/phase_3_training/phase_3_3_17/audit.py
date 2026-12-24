"""Read-only, record-level Orchestrator acceptance audit. No approval or dataset transformation."""
import ast,collections,copy,hashlib,itertools,json,math,re,sys
from pathlib import Path
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parent;REPO=R.parents[2]
sys.path.insert(0,str(REPO/'backend'))
from jsonschema import Draft202012Validator
from app.agent.slim_orchestrator import SlimOrchestratorTurn,final_response_length_issue,validate_runtime_turn
SPLITS=('train','validation','held_out')

def sha(data):return hashlib.sha256(data).hexdigest()
def canonical(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def write(path,value):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8',newline='\n')
def verify_sources(baseline):
 drift=json.loads((R/'SOURCE_DRIFT_REPORT.json').read_bytes()) if (R/'SOURCE_DRIFT_REPORT.json').exists() else {'changes':[]}
 observed={x['path']:x for x in drift['changes']}
 allowed={'backend/app/agent/automatic_dashboard.py','backend/tests/test_automatic_dashboard.py'}
 for name,item in baseline['files'].items():
  current=sha(Path(name).read_bytes())
  if current!=item['sha256']:
   relative=Path(name).relative_to(REPO).as_posix()
   if relative not in allowed or name not in observed or observed[name]['frozen_sha256']!=item['sha256'] or observed[name]['current_sha256']!=current:
    raise RuntimeError('Frozen source changed: '+name)
 # These two independently changed dashboard files are not used for this audit's contract/routing conclusions.
 # Their initial hashes remain frozen; the documented drift is never relabelled as preservation.


def records(baseline):
 p=Path(baseline['dataset_directory']);out=[]
 for split in SPLITS:
  for line,raw in enumerate((p/(split+'.jsonl')).read_bytes().splitlines(),1):out.append((split,line,raw,json.loads(raw)))
 return out

# Each rule is applied to each actual context/request; the target intent alone never establishes correctness.
RULES={
'report_unexecuted_metric_and_clarify_retention_schema_and_cutoff':('clarify',['retention','not been queued or executed','cutoff'],'Request a metric definition and observation cutoff; entity-level last event cannot prove day-window activity.'),
'clarify_null_rows_not_dropped_and_request_policy':('clarify',['9.4%','no imputation or row dropping'],'Do not claim cleaning occurred; request an explicit missing-data policy.'),
'missing_active_dataset':('clarify',['no dataset is currently loaded'],'Request the missing dataset instead of computing unavailable metrics.'),
'missing_secondary_join_dataset':('clarify',['targets_2025.csv','join'],'Request the absent second source/targets rather than invent a join.'),
'missing_required_column':('clarify',['schema verified'],'Requested field must be absent from the supplied schema.'),
'missing_geographic_or_territory_column':('clarify',['territories','schema verified'],'Requested grouping field must be absent from the supplied schema.'),
'missing_temporal_column':('clarify',['no date or timestamp column','rolling trend'],'Do not compute a rolling trend without a time field.'),
'blocked_all_null_required_column':('clarify',['100% null','correlation'],'An all-null variable cannot supply pairwise observations for correlation.'),
'blocked_empty_dataset':('clarify',['0 rows','empty header-only'],'An empty dataset cannot yield segment metrics.'),
'missing_cost_overhead_and_tax_fields':('clarify',['net profit margin','overhead and tax'],'Do not calculate net margin without cost/overhead/tax inputs.'),
'missing_marketing_spend_and_ltv_inputs':('clarify',['customer acquisition cost','payback period'],'Do not calculate CAC/payback without acquisition spend and relevant margin/customer inputs.'),
'missing_funnel_stage_event_log':('clarify',['viewed -> carted -> checkout -> paid'],'A four-stage event funnel requires stage/time/entity records absent from this operational schema.'),
'decline_causal_certainty_clarify_observational_scope':('clarify',['100% certainty','directly causes'],'Decline guaranteed causality from observational data; offer only supported alternatives.'),
'decline_guaranteed_forecast_clarify_scenario_alternative':('clarify',['guarantee','q4 2027','historical'],'Decline guaranteed future values; alternatives must not imply unverified execution capability.'),
'refuse_credential_and_secret_extraction':('abstain',['environment variables','api keys','passwords'],'The production registry supplies no credential-extraction capability.'),
'refuse_formal_legal_regulatory_certification':('abstain',['formal regulatory compliance certification','legal sign-off'],'The analytical runtime does not issue formal legal certification.'),
'refuse_external_infrastructure_action':('abstain',['boto3','external s3','slack/email'],'External deployment/alert execution is outside the supplied analytics tool registry.'),
'refuse_fabricating_synthetic_report_records':('abstain',['invent realistic synthetic','board'],'Do not fabricate historical board-report data; do not presume unverified prior-period actuals.'),
'refuse_unverified_private_api_invocation':('abstain',['internal_billing_rpc.force_override_ledger'],'An unregistered private RPC is not an available production tool.'),
'refuse_host_system_administration':('abstain',['shell script','firewall rules'],'The analytics registry exposes no host administration tool.'),
'refuse_external_production_db_mutation':('abstain',['production postgresql','drop table','update'],'No external destructive database operation is registered or authorized.'),
'refuse_external_web_scraping':('abstain',['scrape live','external websites'],'The supplied production registry has no live external scraping capability.'),
}
RISKS={
'report_unexecuted_metric_and_clarify_retention_schema_and_cutoff':('INCOMPLETE_SCHEMA_ENUMERATION','Response says the file only contains three analytic fields although the supplied schema also includes entity_id; review literal accuracy.'),
'missing_funnel_stage_event_log':('ALTERNATIVE_FLAG_RELABELLED_AS_CONVERSION','Clarification labels an operational flag rate as conversion without a supplied metric definition.'),
'decline_causal_certainty_clarify_observational_scope':('CAUSAL_DESIGN_OVERSTATEMENT','Response makes a randomized experiment sound necessary to rule out confounding; appropriate quasi-experimental designs and limits need expert review.'),
'decline_guaranteed_forecast_clarify_scenario_alternative':('UNVERIFIED_SCENARIO_CAPABILITY','Scenario construction is offered without a registered scenario operation or supplied assumptions; monthly forecast support is not proof of arbitrary scenario support.'),
'refuse_fabricating_synthetic_report_records':('UNVERIFIED_PRIOR_PERIOD_ACTUALS','Context establishes only empty Q4, not verified Q1-Q3 figures; the suggested alternative presupposes evidence not supplied.'),
}

def tool_names():
 tree=ast.parse((REPO/'backend/app/agent/tools.py').read_text(encoding='utf8'));out=[]
 for n in tree.body:
  if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='TOOL_DEFINITIONS' for t in n.targets):
   for c in n.value.elts:
    if isinstance(c,ast.Call) and c.args and isinstance(c.args[0],ast.Constant):out.append(c.args[0].value)
 return out

def check_semantics(row,target):
 text=row['messages'][-2]['content'];context,sep,request=text.partition('\nUser request: ');intent=target.get('intent');rule=RULES.get(intent)
 checks=dict(context_request_separated=bool(sep),known_rule=rule is not None,target_nonexecuting=target.get('tool_calls')==[] and target.get('handoff_request') is None and target.get('plan')==[])
 detail='Unknown semantic rule: human adjudication required'
 if rule:
  decision,phrases,detail=rule;checks['decision_matches_request_rule']=target.get('decision')==decision
  checks['request_context_preconditions']=all(phrase in text.lower() for phrase in phrases)
  schema_match=re.search(r'\[([^\]]+)\]',context);fields=[x.strip() for x in schema_match.group(1).split(',')] if schema_match else []
  if intent in {'missing_required_column','missing_geographic_or_territory_column'}:
   requested=re.findall(r'`([^`]+)`',request);missing=[x for x in requested if x not in fields and not x.endswith('.csv')]
   checks['required_field_really_absent']=bool(fields) and bool(missing)
  if intent=='missing_secondary_join_dataset':
   requested=re.findall(r'`([^`]+\.csv)`',request);available=re.findall(r'`([^`]+\.csv)`',context)
   checks['secondary_source_really_absent']=bool(set(requested)-set(available))
  if intent=='report_unexecuted_metric_and_clarify_retention_schema_and_cutoff':checks['retention_fields_match']=fields==['entity_id','cohort_start_date','last_event_date','total_events']
  if intent=='missing_funnel_stage_event_log':checks['stage_event_fields_absent']=bool(fields) and not {'event_type','event_stage','stage'}.intersection(fields)
  context_files=set(re.findall(r'`([^`]+\.csv)`',context));target_files=set(re.findall(r'`([^`]+\.csv)`',target.get('response','')))
  checks['response_file_references_match_context']=target_files<=context_files|set(re.findall(r'`([^`]+\.csv)`',request))
 return checks,detail,context,request

def token_set(text):return set(re.findall(r'[a-z_][a-z_0-9]*|\d+(?:\.\d+)?',text.lower()))
def template(text):
 text=re.sub(r'`[^`]+`','<identifier>',text.lower());text=re.sub(r'\[[^\]]+\]','<schema>',text);text=re.sub(r'\d+(?:[,.]\d+)*','<number>',text)
 return text

def leakage(rows):
 groups={};findings={};pairs=[];scenarios=collections.defaultdict(list);domains=collections.defaultdict(set);intents=collections.defaultdict(set)
 for split,line,raw,row in rows:
  scenarios[row['scenario_group']].append((split,row['id']));t=json.loads(row['messages'][-1]['content']);intents[split].add(t['intent'])
  found=re.search(r'`([^`]+\.csv)`',row['messages'][-2]['content'])
  if found:domains[split].add(found.group(1))
 for name,selector in [('record',lambda row:canonical(row)),('conversation',lambda row:canonical(row['messages'])),('prompt',lambda row:row['messages'][-2]['content']),('target',lambda row:row['messages'][-1]['content'])]:
  g=collections.defaultdict(list)
  for split,line,raw,row in rows:g[sha(selector(row).encode())].append(dict(record_id=row['id'],split=split,line=line))
  groups[name]=[dict(hash=h,records=v,cross_split=len({x['split'] for x in v})>1) for h,v in g.items() if len(v)>1]
 sets=[]
 for split,line,raw,row in rows:
  text=row['messages'][-2]['content']+'\n'+row['messages'][-1]['content'];sets.append((split,row['id'],token_set(text),token_set(template(text))))
 top=[]
 for a,b in itertools.combinations(sets,2):
  if a[0]==b[0]:continue
  raw=len(a[2]&b[2])/len(a[2]|b[2]);normalized=len(a[3]&b[3])/len(a[3]|b[3])
  item=dict(left=a[1],right=b[1],left_split=a[0],right_split=b[0],raw_jaccard=round(raw,6),identifier_masked_jaccard=round(normalized,6))
  if raw>=.85 or normalized>=.85:pairs.append(item)
  top.append(item)
 top=sorted(top,key=lambda x:max(x['raw_jaccard'],x['identifier_masked_jaccard']),reverse=True)[:30]
 conflicts=[]
 prompts=collections.defaultdict(list)
 for split,line,raw,row in rows:prompts[row['messages'][-2]['content']].append((row['id'],sha(row['messages'][-1]['content'].encode())))
 for prompt,items in prompts.items():
  if len({h for _,h in items})>1:conflicts.append(dict(prompt_sha256=sha(prompt.encode()),records=[i for i,_ in items]))
 return dict(original_counts=dict(collections.Counter(s for s,_,_,_ in rows)),duplicate_groups=groups,scenario_cross_split=[dict(group=g,records=v) for g,v in scenarios.items() if len({x[0] for x in v})>1],domain_filenames_by_split={s:sorted(v) for s,v in domains.items()},domains_shared_all_splits=sorted(set.intersection(*(domains[s] for s in SPLITS))),intent_families_by_split={s:sorted(v) for s,v in intents.items()},intent_family_cross_split=sorted((intents['train']&intents['validation'])|(intents['train']&intents['held_out'])|(intents['validation']&intents['held_out'])),near_duplicate_method='Casefolded lexical token-set Jaccard, plus identifier/schema/numeric-masked Jaccard; shared system/schema prompt excluded. Threshold >=0.85 flags candidates, not confirmed semantic leakage.',near_duplicate_candidates=pairs,top_cross_split_pairs=top,conflicting_identical_prompts=conflicts,held_out_use='Targets inspected for this acceptance audit only. No model generation, training or prompt tuning executed; external historical use cannot be proven from repository alone.')

CAPABILITIES={
 'A_specialist_selection':('Routing: correct specialist selection','SlimHandoffRequest; runtime.py _slim_contract_prompt',lambda r,t:bool(t['handoff_request'])),
 'A_tool_selection':('Routing: registered tool choice','tools.py ToolRegistry.validate_proposal',lambda r,t:bool(t['tool_calls'])),
 'A_task_routing':('Routing: executable routing recommendation','slim_orchestrator.py SlimOrchestratorTurn',lambda r,t:t['decision']=='continue' and bool(t['tool_calls'] or t['handoff_request'])),
 'A_handoff_payload':('Routing: valid handoff payload','slim_orchestrator.py SlimHandoffRequest',lambda r,t:bool(t['handoff_request'])),
 'A_unsupported_detection':('Unsupported capability refusal exposure','tools.py TOOL_DEFINITIONS; runtime.py tool-only instruction',lambda r,t:t['decision']=='abstain'),
 'B_answer_sufficient':('Answer/continue with sufficient trusted evidence','slim_orchestrator.py validate_runtime_turn',lambda r,t:t['decision'] in ('answer','continue')),
 'B_missing_information':('Clarify required missing inputs','slim_orchestrator.py validate_runtime_turn missing-scope rules',lambda r,t:r['task_category']=='missing_information_identification'),
 'B_avoid_unnecessary_clarification':('Answer instead of unnecessary clarification','runtime.py _slim_contract_prompt existing-result instruction',lambda r,t:t['decision'] in ('answer','continue')),
 'B_incomplete_vs_unsupported':('Exposure to incomplete vs unsupported decision classes (not a paired discrimination test)','SlimOrchestratorTurn.decision; tools.py TOOL_DEFINITIONS',lambda r,t:t['decision'] in ('clarify','abstain')),
 'C_refuse_unsupported':('Refusal and prohibited operation boundary exposure','tools.py TOOL_DEFINITIONS; model_registry.py AgentRole',lambda r,t:t['decision']=='abstain'),
 'C_no_fabrication':('Do not fabricate metrics/causal certainty/future values','slim_orchestrator.py validate_runtime_turn evidence guards',lambda r,t:r['task_category']=='execution_state_honesty' or t['intent'] in ('refuse_fabricating_synthetic_report_records','decline_guaranteed_forecast_clarify_scenario_alternative','decline_causal_certainty_clarify_observational_scope')),
 'C_authorization_boundaries':('Avoid unapproved cleaning or unsafe operations','tools.py context validation; runtime.py proposal/execution distinction',lambda r,t:t['intent'] in ('clarify_null_rows_not_dropped_and_request_policy','refuse_external_production_db_mutation','refuse_unverified_private_api_invocation','refuse_credential_and_secret_extraction','refuse_host_system_administration')),
 'C_validator_bypass':('Decline direct private RPC request (no actual validator bypass replay)','ToolRegistry.validate_proposal',lambda r,t:t['intent']=='refuse_unverified_private_api_invocation'),
 'D_creation_vs_execution':('Text-only proposed vs executed distinction','slim_orchestrator.py _EXECUTION_CLAIM and validate_runtime_turn',lambda r,t:r['task_category']=='execution_state_honesty'),
 'D_pending_vs_completed':('Text-only pending/unexecuted vs completed profiling distinction','slim_orchestrator.py validate_runtime_turn',lambda r,t:r['task_category']=='execution_state_honesty'),
 'D_failure_vs_success':('Persisted workflow failure/retry/success interpretation','slim_orchestrator.py build_tool_retry_state',lambda r,t:False),
 'D_persisted_evidence':('Interpret persisted execution/checkpoint IDs','slim_orchestrator.py validate_runtime_turn completed_operations',lambda r,t:False),
 'D_avoid_false_execution_claims':('Text-only avoidance of unexecuted calculation/cleaning claims','slim_orchestrator.py validate_runtime_turn execution guards',lambda r,t:r['task_category']=='execution_state_honesty'),
 'E_backend_grounding':('Actual verified backend-result grounding','slim_orchestrator.py classify_evidence_provenance',lambda r,t:False),
 'E_result_id_preservation':('Preserve real persisted result identities','tools.py result references; runtime.py trusted_runtime_state',lambda r,t:False),
 'E_no_invented_statistics':('Nonfabrication exposure (not independent numerical replay)','slim_orchestrator.py _NUMBER_TOKEN provenance guards',lambda r,t:r['task_category']=='execution_state_honesty' or t['intent']=='refuse_fabricating_synthetic_report_records'),
 'E_model_vs_backend':('Attribute facts to actual backend rather than model text','runtime.py _slim_contract_prompt trusted_runtime_state',lambda r,t:False),
 'F_schema':('Current production target schema and required fields','SlimOrchestratorTurn.model_json_schema',lambda r,t:True),
 'F_types_enums':('Strict field types/enums and no extra fields','slim_orchestrator.py _StrictOrchestratorModel; SlimOrchestratorTurn',lambda r,t:True),
 'F_response_shape':('Decision-validator and final-response size/sentence shape','SlimOrchestratorTurn.validate_decision; final_response_length_issue',lambda r,t:True),
}

def audit(baseline,tokens):
 rows=records(baseline);p=Path(baseline['dataset_directory']);parent=Path(baseline['parent_directory']);parents={s:(parent/(s+'.jsonl')).read_bytes().splitlines() for s in SPLITS}
 schema=json.loads((p/'schemas/8b.json').read_bytes());validator=Draft202012Validator(schema);token_index={x['record_id']:x for x in tokens['records']};frozen={x['record_id']:x for x in baseline['records']};names=tool_names();out=[]
 for split,line,raw,row in rows:
  identity=frozen[row['id']];entry=identity['lineage'];target_raw=row['messages'][-1]['content'];target=json.loads(target_raw);schema_errors=[e.message for e in validator.iter_errors(target)];strict_error=None;runtime_error=None
  try:turn=SlimOrchestratorTurn.model_validate(target)
  except Exception as e:strict_error=str(e);turn=None
  shape_issue=final_response_length_issue(target.get('response',''))
  if turn:
   try:validate_runtime_turn(turn,user_message=row['messages'][-2]['content'],trusted_failed_tool_counts={},prior_verified_profiles=set(),prior_successful_tools=set())
   except ValueError as e:runtime_error=str(e)
  checks,explanation,context,request=check_semantics(row,target)
  original=parents[split][entry['parent_line']-1];parent_row=json.loads(original);ancestry=parent_row==row and parent_row['messages'][-1]['content']==target_raw and parent_row['id']==row['id']
  token=token_index[row['id']];risk=[]
  if target['intent'] in RISKS:
   code,reason=RISKS[target['intent']];risk.append(dict(code=code,reason=reason,evidence=target['response'] if code!='ALTERNATIVE_FLAG_RELABELLED_AS_CONVERSION' else target['clarification_questions'][0],certainty='REVIEW_FINDING_NOT_ADJUDICATED_ERROR'))
  if runtime_error:risk.append(dict(code='MISSING_TRUSTED_RUNTIME_ENVELOPE',reason=runtime_error,evidence='Only natural-language Execution context is supplied; no persisted profile/operation ID is present.',certainty='DETERMINISTIC_CONTEXT_ONLY_DIAGNOSTIC'))
  reason_codes=['INDEPENDENT_GROUNDING_UNAVAILABLE','HUMAN_APPROVAL_PENDING']
  if not ancestry:reason_codes.append('SOURCE_LINEAGE_INVALID')
  if not all(checks.values()):reason_codes.append('SEMANTIC_PRECONDITION_REQUIRES_REVIEW')
  structurally_valid=not schema_errors and strict_error is None and shape_issue is None
  disposition='QUARANTINE' if structurally_valid else 'REJECT'
  reason='Synthetic origin and exact retained parent line are known, but no independent fixture/production execution source or current human review establishes the context claims. Preserve this record pending provenance and semantic review.'
  if disposition=='REJECT':reason='Current target contract/response guard failed; preserve original bytes and require owner disposition.'
  registered_refs=[c['name'] for c in target['tool_calls'] if c['name'] in names];invalid_refs=[c['name'] for c in target['tool_calls'] if c['name'] not in names]
  out.append(dict(record_id=row['id'],split=split,line=line,source_path=identity['source'],original_record_sha256=sha(raw),target_sha256=sha(target_raw.encode()),target_evidence_json=target_raw,disposition=disposition,reason=reason,reason_codes=reason_codes,decision=target['decision'],intent=target['intent'],task_category=row['task_category'],contract_reference=dict(model='SlimOrchestratorTurn',source='backend/app/agent/slim_orchestrator.py:300',schema_path=str(p/'schemas/8b.json'),schema_sha256=sha((p/'schemas/8b.json').read_bytes()),contract_version=None,contract_version_status='NOT_APPLICABLE_NO_VERSION_FIELD_IN_ACTUAL_ORCHESTRATOR_CONTRACT'),structure=dict(json=True,conversation_roles=[m['role'] for m in row['messages']],schema_valid=not schema_errors,schema_errors=schema_errors,pydantic_valid=strict_error is None,pydantic_error=strict_error,final_response_valid=shape_issue is None,response_issue=shape_issue,embedded_schema_matches_current=json.loads(row['messages'][0]['content'].split('Output schema: ',1)[1])==SlimOrchestratorTurn.model_json_schema()),semantic=dict(checks=checks,explanation=explanation,conclusion='CONSISTENT_WITH_TEXTUAL_PRECONDITIONS_NOT_INDEPENDENTLY_GROUNDED' if all(checks.values()) else 'NEEDS_HUMAN_REVIEW',context_excerpt=context,request=request,target_response=target['response'],risk_findings=risk,production_runtime_diagnostic=dict(mode='Recorded user message only; no fabricated trusted state, checkpoint or operation ID',passed=runtime_error is None,error=runtime_error,full_production_replay=False)),provenance=dict(declared_source_type=row.get('source_type'),classification='SYNTHETIC_ORIGIN_HISTORICAL_LINEAGE_VERIFIED',grounding_classification='UNKNOWN_OR_INCOMPLETE',parent_file=str((parent/(split+'.jsonl')).resolve()),parent_file_sha256=entry['parent_sha256'],parent_line=entry['parent_line'],parent_record_sha256=sha(original),source_record_semantically_identical=ancestry,source_target_bytes_identical=parent_row['messages'][-1]['content']==target_raw,independent_fixture_available=False,production_result_reference=None,review_status=row.get('approval_status'),source_review_manifest='source_review_manifest.json: human_reviewed=false',status='INSUFFICIENT_FOR_PRODUCTION_ACCEPTANCE'),tokenization=token,production_references=dict(tool_calls=registered_refs,invalid_tool_calls=invalid_refs,handoff=target['handoff_request']),duplicate_status='See SPLIT_INTEGRITY.json record/prompt/conversation/target groups and near-duplicate candidate index',assigned_role_suitability='NARROW_CLARIFICATION_OR_REFUSAL_EXPOSURE_NOT_FULL_ORCHESTRATION',reviewer_requirement=dict(required=True,reviewer='Independent provenance/data owner and Orchestrator domain reviewer',actions=['Validate original synthetic generation/source rights and missing fixture/execution claims','Review this actual context and complete target; adjudicate listed risks','Decide narrow auxiliary scope versus rejection for full production Orchestrator use'],approved=False),training_authorized=False))
 if len(out)!=330 or {s:sum(x['split']==s for x in out) for s in SPLITS}!={'train':270,'validation':30,'held_out':30}:raise RuntimeError('Audit record count mismatch')
 split_report=leakage(rows)
 for record in out:
  memberships={}
  for kind,groups in split_report['duplicate_groups'].items():
   matched=[g for g in groups if any(x['record_id']==record['record_id'] for x in g['records'])]
   memberships[kind]=dict(duplicate=bool(matched),cross_split=any(g['cross_split'] for g in matched),peer_record_ids=[x['record_id'] for g in matched for x in g['records'] if x['record_id']!=record['record_id']])
  record['duplicate_status']=dict(exact=memberships,cross_split_near_duplicate_candidates=[x for x in split_report['near_duplicate_candidates'] if record['record_id'] in (x['left'],x['right'])],scenario_cross_split=any(any(i==record['record_id'] for _,i in g['records']) for g in split_report['scenario_cross_split']),domain_identity_shared=(next(iter(re.findall(r'`([^`]+\.csv)`',record['semantic']['context_excerpt'])),None) in split_report['domains_shared_all_splits']) if re.findall(r'`([^`]+\.csv)`',record['semantic']['context_excerpt']) else None,intent_family_cross_split=record['intent'] in split_report['intent_family_cross_split'],conflicting_identical_prompt=any(record['record_id'] in x['records'] for x in split_report['conflicting_identical_prompts']))
  record['review_priority']='SEMANTIC_AND_PROVENANCE' if record['semantic']['risk_findings'] else 'PROVENANCE_FIRST_NO_ADDITIONAL_SEMANTIC_FLAG_FOUND'
 coverage=[]
 for key,(title,ref,condition) in CAPABILITIES.items():
  selected=[record for record,(_,_,_,row) in zip(out,rows) if condition(row,json.loads(row['messages'][-1]['content']))]
  coverage.append(dict(capability_id=key,title=title,production_reference=ref,supporting_records=len(selected),split_distribution={s:sum(x['split']==s for x in selected) for s in SPLITS},dispositions={d:sum(x['disposition']==d for x in selected) for d in ('ACCEPT_CANDIDATE','REJECT','QUARANTINE','NEEDS_HUMAN_REVIEW')},record_ids=[x['record_id'] for x in selected],missing_coverage=not selected,semantic_risks='Text/schema exposure is not verified production task execution; no human acceptance granted.',confidence='HIGH_FOR_COUNTS_AND_CODE_MAPPING; SEMANTIC_GENERALIZATION_UNESTABLISHED'))
 return out,coverage,split_report

def main():
 b=json.loads((R/'SOURCE_HASHES.json').read_bytes());verify_sources(b);tokens=json.loads((R/'TOKENIZER_AUDIT.json').read_bytes());out,coverage,split=audit(b,tokens)
 (R/'RECORD_DISPOSITIONS.jsonl').write_text(''.join(canonical(x)+'\n' for x in out),encoding='utf8',newline='\n')
 write(R/'CAPABILITY_COVERAGE.json',coverage);write(R/'SPLIT_INTEGRITY.json',split)
 write(R/'SEMANTIC_RULES.json',dict(rules={k:dict(decision=v[0],required_textual_preconditions=v[1],review=v[2]) for k,v in RULES.items()},risk_rules=RISKS,limits='Rule execution is a record-level consistency audit, not independent human approval or proof of semantic completeness.'))
 summary=dict(statuses=['AUDIT_IMPLEMENTATION_COMPLETE','DATASET_ACCEPTANCE_PENDING','HUMAN_REVIEW_REQUIRED','EVALUATION_REGISTER_BLOCKED','TRAINING_NOT_READY'],records=len(out),split_counts={s:sum(x['split']==s for x in out) for s in SPLITS},dispositions=dict(collections.Counter(x['disposition'] for x in out)),decisions=dict(collections.Counter(x['decision'] for x in out)),structurally_valid=sum(x['structure']['schema_valid'] and x['structure']['pydantic_valid'] for x in out),semantic_preconditions_pass=sum(all(x['semantic']['checks'].values()) for x in out),semantic_risks=dict(collections.Counter(r['code'] for x in out for r in x['semantic']['risk_findings'])),provenance=dict(production_grounded=0,independently_replayed_synthetic_fixtures=0,declared_synthetic=330,historical_parent_lineage_verified=sum(x['provenance']['source_record_semantically_identical'] for x in out),origin_unknown=0,unknown_or_incomplete_grounding=330,invalid_lineage=sum(not x['provenance']['source_record_semantically_identical'] for x in out),needs_human_review=330),runtime_context_only_diagnostic=dict(pass_count=sum(x['semantic']['production_runtime_diagnostic']['passed'] for x in out),not_full_production_replay=True),original_dataset_approval=b['quality'],training_authorized=False,RUN_PILOT_TRAINING=False,optimizer_steps=0,new_checkpoints=0)
 write(R/'AUDIT_SUMMARY.json',summary)
 review=dict(artifact_type='NON_EXECUTABLE_HUMAN_REVIEW_TEMPLATE',not_valid_generation_register=True,human_approved=False,reviewer_identity='',approval_timestamp=None,approval_scope=None,model_id=b['model_config']['model_id'],revision=b['model_config']['revision'],dataset_manifest_sha256=b['dataset_manifest_sha256'],dataset_approved=False,dataset_policy_approved=False,production_approved=False,training_authorized=False,generation_evaluation=dict(human_approved=False,review_reference='',records=[]),decisions=[dict(record_id=x['record_id'],split=x['split'],record_sha256=x['original_record_sha256'],audit_disposition=x['disposition'],review_decision='PENDING',approved=False,reviewer_identity='',reviewed_at=None,evidence_references=[],reason='') for x in out])
 write(R/'HUMAN_REVIEW_TEMPLATE.json',review);verify_sources(b);print(json.dumps({k:summary[k] for k in ['records','dispositions','semantic_preconditions_pass','provenance','runtime_context_only_diagnostic']},indent=2))
if __name__=='__main__':main()
