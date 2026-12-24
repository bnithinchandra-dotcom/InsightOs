"""Independent artifact, payload, split and negative-control verification."""
import json
import sys
from pathlib import Path
from audit import OUT,sha,canonical,structural,verified_fixture,save

def main():
    inventory=[json.loads(l) for l in (OUT/'source_inventory.jsonl').read_bytes().splitlines()]
    preserved=[r for r in inventory if any('/'+name+'/' in r['path'].replace('\\','/') for name in ('8b_corpus_v2','8b_corpus_v3'))]
    for entry in preserved:
        assert sha(Path(entry['path']))==entry['sha256'],'historical mutation'
    results={}
    for model in ('8b','4b','0.6b'):
        folder=OUT/model
        manifest=json.loads((folder/'manifest.json').read_bytes())
        seen=set();groups={};counts={};controls=0
        for name,digest in manifest['files'].items(): assert sha(folder/name)==digest,name
        for split in ('train','validation','held_out'):
            rows=[json.loads(l) for l in (folder/(split+'.jsonl')).read_bytes().splitlines()]
            counts[split]=len(rows)
            for row in rows:
                structural(model,row)
                assert verified_fixture(model,row)
                identity=canonical(row['messages'])
                assert identity not in seen,'duplicate'
                seen.add(identity)
                group=row['source_group']
                assert groups.setdefault(group,split)==split,'group leakage'
                bad=json.loads(json.dumps(row))
                target=json.loads(bad['messages'][-1]['content'])
                if model=='8b': target['tool_calls'][0]['arguments']['project_id']=999
                elif model=='4b': target['finding_ids']=[999]
                else: target['components'][0]['result_reference']='unverified'
                bad['messages'][-1]['content']=json.dumps(target)
                try:
                    structural(model,bad)
                    assert verified_fixture(model,bad)
                except (ValueError,AssertionError,KeyError): controls+=1
                else: raise AssertionError('Corrupted target accepted')
        results[model]=dict(splits=counts,negative_controls_rejected=controls,group_leakage=0)
    save(OUT/'verification_results.json',dict(models=results,preserved_v2_v3_files=len(preserved)))
    print(json.dumps(results))

if __name__=='__main__': main()
