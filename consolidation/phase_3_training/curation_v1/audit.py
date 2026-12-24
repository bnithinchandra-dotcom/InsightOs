"""Read-only discovery and conservative current-contract curation of all message datasets."""
import collections
import hashlib
import json
import re
import statistics
import sys
from pathlib import Path

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
sys.path.insert(0,str(ROOT/'backend'))
from app.agent.slim_orchestrator import SlimOrchestratorTurn
from app.agent.specialist_agents import AnalyticsAssessment,AnalyticsInterpretationAssessment,operation_objective_findings
from app.agent.tools import TOOL_DEFINITIONS
from app.agent.visualization_contract import build_visualization_candidates,validate_generation_plan

TOOLS={t.name:t.arguments_model for t in TOOL_DEFINITIONS}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def canonical(x): return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def save(p,x): p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
def lines(p,x): p.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in x),encoding='utf8')

def nested_records(value):
    if isinstance(value,dict):
        if isinstance(value.get('messages'),list):
            yield value
        else:
            for child in value.values(): yield from nested_records(child)
    elif isinstance(value,list):
        for child in value: yield from nested_records(child)

def model_for(path,row):
    name=str(path).lower().replace('0_6','0.6').replace('0-6','0.6')
    if '0.6' in name or 'visualization' in name or 'presentation' in name: return '0.6b'
    if re.search(r'(?<![0-9])4b',name) or 'reference_eda' in name: return '4b'
    if '8b' in name or 'orchestrat' in name or 'agent-sft' in name: return '8b'
    text=json.dumps(row.get('messages',[])[:1]).lower()
    if 'orchestrat' in text: return '8b'
    if 'analytic' in text: return '4b'
    if 'visual' in text or 'presentation' in text: return '0.6b'
    return 'unassigned'

def structural(model,row):
    messages=row['messages']
    assert messages and messages[0]['role']=='system','system boundary missing'
    assert messages[-1]['role']=='assistant','assistant target missing'
    assert all(isinstance(m.get('content'),str) and m['content'].strip() for m in messages),'empty content'
    for i,m in enumerate(messages):
        if m['role']!='assistant': continue
        target=json.loads(m['content'])
        if model=='8b':
            turn=SlimOrchestratorTurn.model_validate(target)
            for call in turn.tool_calls: TOOLS[call.name].model_validate(call.arguments)
        elif model=='4b':
            cls=AnalyticsInterpretationAssessment if 'finding_ids' in target else AnalyticsAssessment
            cls.model_validate(target)
        elif model=='0.6b':
            prompt=json.loads(messages[i-1]['content'])
            candidates=prompt['visualization_candidates']
            fixture=row.get('fixture',{})
            if row.get('id')=='phase3-regional-units' and fixture.get('type')=='synthetic':
                candidates=build_visualization_candidates([fixture['chart']],{'region':'string','units':'number'},fixture['provenance'])
                projected=[{k:c[k] for k in ('component_id','renderer','result_reference','specification')} for c in candidates]
                assert prompt['visualization_candidates']==projected,'fixture projection mismatch'
            validate_generation_plan(target,candidates)
        else: raise ValueError('model responsibility unresolved')

def verified_fixture(model,row):
    fixture=row.get('fixture',{})
    prompt=json.loads(row['messages'][1]['content'])
    target=json.loads(row['messages'][-1]['content'])
    if model=='8b' and row.get('id')=='phase3-dataset-inventory':
        assert fixture=={'execution_state':'no result yet','type':'synthetic'}
        turn=SlimOrchestratorTurn.model_validate(target)
        assert prompt['selected_project_id']==37 and turn.decision=='continue'
        assert [(c.name,c.arguments) for c in turn.tool_calls]==[('list_datasets',{'project_id':37})]
        assert turn.response=='I will check the available datasets.'
        return 'Synthetic prospective inventory read; exact selected project argument and no completion claim.'
    if model=='4b' and row.get('id')=='phase3-duration-median':
        values=fixture['duration']
        assert values==[2,3,4,19] and statistics.median(values)==3.5
        assert fixture['result']['columns'][0]['statistics']=={'mean':statistics.mean(values),'median':statistics.median(values)}
        findings=operation_objective_findings('run_eda_analysis',fixture['result'],prompt['objective'])
        assert prompt['findings']==[dict(id=0,**findings[0])] and target=={'contract_version':1,'finding_ids':[0]}
        return 'Median recomputed from explicit synthetic values; current projection matches the sole supplied finding.'
    if model=='0.6b' and row.get('id')=='phase3-regional-units':
        chart=fixture['chart']
        assert chart['data']=={'labels':['West','East'],'series':[{'name':'units','values':[12,7]}]}
        assert fixture['provenance']['source_fingerprint']==canonical(chart)
        candidates=build_visualization_candidates([chart],{'region':'string','units':'number'},fixture['provenance'])
        validate_generation_plan(target,candidates)
        assert len(target['components'])==1 and target['components'][0]['component_id']==candidates[0]['component_id']
        return 'Current backend rebuilds ranked-bar candidate and validates source reference, encodings and layout.'
    return None

def main():
    roots=[ROOT/'backend/training',ROOT/'consolidation',ROOT.parent/'Insightos Datasets']
    roots.extend(sorted((ROOT/'_preservation').glob('*/backend/training')))
    inventory=[]; ledger=[]; chosen={}; fingerprints={}; seen_messages=collections.defaultdict(set)
    for base in roots:
        for path in sorted(base.rglob('*')):
            if not path.is_file() or OUT in path.parents or any(x in path.parts for x in ('node_modules','.venv','__pycache__')): continue
            if path.suffix.lower() not in ('.json','.jsonl','.csv','.md','.ipynb'): continue
            inventory.append(dict(path=str(path),sha256=sha(path),bytes=path.stat().st_size))
            if path.suffix.lower() not in ('.json','.jsonl'): continue
            try:
                if path.suffix=='.jsonl': data=[json.loads(l) for l in path.read_text(encoding='utf-8-sig').splitlines() if l.strip()]
                else:
                    raw=json.loads(path.read_text(encoding='utf-8-sig'))
                    data=list(nested_records(raw))
            except (ValueError,UnicodeError):
                ledger.append(dict(source=str(path),disposition='QUARANTINED',reason='Unreadable JSON source',model='unassigned'));continue
            for ordinal,row in enumerate(data,1):
                if not isinstance(row,dict) or not isinstance(row.get('messages'),list): continue
                model=model_for(path,row); digest=canonical(row)
                entry=dict(model=model,source=str(path),ordinal=ordinal,payload_sha256=digest,record_id=row.get('id') or row.get('metadata',{}).get('record_id'),disposition='QUARANTINED')
                fingerprints[digest]=fingerprints.get(digest,0)+1
                seen_messages[model].add(canonical(row['messages']))
                try:
                    structural(model,row)
                    entry['structural']='PASS'
                    try: reason=verified_fixture(model,row)
                    except (ValueError,AssertionError,KeyError,TypeError): reason=None
                    if reason and 'phase_3_training' in path.parts:
                        key=(model,digest)
                        if key not in chosen: chosen[key]=(row,str(path),reason)
                        entry.update(disposition='ACCEPTED',reason=reason)
                    else: entry['reason']='Current structure passes; source equivalence, execution evidence or independent target semantics remain unresolved.'
                except (ValueError,AssertionError,KeyError,TypeError,IndexError) as exc:
                    entry.update(disposition='REJECTED',structural='FAIL',reason=str(exc)[:500] or type(exc).__name__)
                ledger.append(entry)
    lines(OUT/'source_inventory.jsonl',inventory)
    lines(OUT/'dispositions.jsonl',ledger)
    summary={}
    for model in ('8b','4b','0.6b'):
        folder=OUT/model;folder.mkdir(exist_ok=True)
        selected=[(row,source,reason) for (m,d),(row,source,reason) in chosen.items() if m==model]
        # Identical accepted payloads across archives are exported once.
        unique={canonical(r['messages']):(r,s,why) for r,s,why in selected}
        selected=list(unique.values())
        lines(folder/'train.jsonl',[r for r,s,why in selected])
        lines(folder/'validation.jsonl',[]);lines(folder/'held_out.jsonl',[])
        save(folder/'provenance.json',[dict(id=r.get('id'),source=s,payload_sha256=canonical(r),semantic_review=why,source_group=r.get('source_group'),split='train') for r,s,why in selected])
        entries=[e for e in ledger if e['model']==model]
        summary[model]=dict(source_occurrences=len(entries),unique_payloads=len({e['payload_sha256'] for e in entries if 'payload_sha256' in e}),unique_conversations=len(seen_messages[model]),dispositions=dict(collections.Counter(e['disposition'] for e in entries)),accepted_unique=len(selected),splits=dict(train=len(selected),validation=0,held_out=0),corrected=0,cross_split_group_leakage=0,near_duplicate_cross_split_pairs=0)
        save(folder/'manifest.json',dict(model=model,training_authorized=False,status='INSUFFICIENT_COVERAGE',files={f.name:sha(f) for f in folder.iterdir() if f.is_file() and f.name!='manifest.json'},summary=summary[model]))
    save(OUT/'summary.json',summary)
    save(OUT/'duplicate_summary.json',dict(repeated_payloads=sum(v>1 for v in fingerprints.values()),duplicate_source_occurrences=sum(v-1 for v in fingerprints.values()),policy='Export each accepted conversation once. Empty evaluation splits have zero cross-split pairs.'))
    print(json.dumps(summary))

if __name__=='__main__': main()
