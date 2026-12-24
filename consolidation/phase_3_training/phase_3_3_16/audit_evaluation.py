"""Repository-only register inventory. Never creates an approval or evaluation example."""
import hashlib
import json
import os
from pathlib import Path

R=Path(__file__).resolve().parent
REPO=R.parents[2]

def main():
    excluded={'.git','.venv','node_modules','__pycache__','.test_evidence','.audit','.api_target','.pytest_cache','controlled_backend_tmp'}
    examined=0;candidates=[];errors=[]
    for current,dirs,files in os.walk(REPO,onerror=lambda e:errors.append(str(e))):
        dirs[:]=[d for d in dirs if d not in excluded and not d.startswith(('.pytest','tmp')) and 'independent' not in d and d!='baseline_evidence']
        for name in files:
            if not name.endswith('.json'):continue
            path=Path(current)/name
            try:
                raw=path.read_bytes();value=json.loads(raw);examined+=1
                if name=='approved_evaluation_8b.json' or (isinstance(value,dict) and value.get('human_approved') is True and 'records' in value):
                    candidates.append(dict(path=path.relative_to(REPO).as_posix(),sha256=hashlib.sha256(raw).hexdigest(),model_id=value.get('model_id'),human_approved=value.get('human_approved'),review_reference=value.get('review_reference')))
            except (ValueError,OSError) as exc:errors.append(dict(path=str(path),error=str(exc)))
    report=dict(scope=str(REPO),json_files_examined=examined,candidates=candidates,excluded_directories=sorted(excluded),other_exclusions=['pytest temp roots','inaccessible historical tmp directories','independent extraction copies','baseline_evidence historical copies'],errors=errors,status='BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER' if not candidates else 'CANDIDATES_REQUIRE_INDIVIDUAL_REVIEW',expected_artifact='approved_evaluation_8b.json',schema='baseline_metadata/evaluation_register.schema.json',human_approval_inferred=False)
    (R/'EVALUATION_REGISTER_SEARCH.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(report['status'],'JSON files inspected:',examined,'candidates:',len(candidates),'read/parse issues:',len(errors))

if __name__=='__main__':main()
