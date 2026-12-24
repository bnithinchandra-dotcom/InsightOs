"""Deterministic focused 8B package with an immutable dataset ZIP and detached hash."""
import hashlib,json,zipfile
from pathlib import Path
R=Path(__file__).resolve().parent

def main():
 names=['runtime.py','corrections.py','build.py','validate.py','package_io.py','tokenizer_compat.py','runtime_validation.py','conftest.py','workspace_temp.py','pytest.ini','SOURCE_HASHES.json','API_SOURCE_PINS.json','INSTALLED_API_INTROSPECTION.json','CURRENT_RUNTIME_MANIFEST.json','KAGGLE_BASELINE_FEASIBILITY.json','EVALUATION_REGISTER_SEARCH.json','TEST_SCOPE.json','PRESERVATION_BASELINE.json','TRAINING_ARGUMENTS_BASELINE.json','V2_PROTECTED_HASHES.json','environment_manifest.json','environment_manifest.schema.json','wheel_api_evidence.json','evaluation_approval_status.json','evaluation_register.schema.json','Kaggle_Input_8b.zip']
 names += [p.name for p in R.glob('test_*.py')]
 names += [p.relative_to(R).as_posix() for folder in ['notebooks','baseline_metadata','baseline_evidence','api_source'] for p in (R/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
 hashes={n:hashlib.sha256((R/n).read_bytes()).hexdigest() for n in sorted(set(names))}
 target=R/'InsightOS_Phase_3_3_16_8B_Preflight.zip'
 with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
  for name in sorted(hashes):
   item=zipfile.ZipInfo(name,(2020,1,1,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;z.writestr(item,(R/name).read_bytes())
  item=zipfile.ZipInfo('PAYLOAD_HASHES.json',(2020,1,1,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;z.writestr(item,json.dumps(hashes,indent=2)+'\n')
 digest=hashlib.sha256(target.read_bytes()).hexdigest()
 (R/(target.name+'.sha256')).write_text(digest+'  '+target.name+'\n',encoding='utf8')
 print(digest,len(hashes),'payload files')
if __name__=='__main__':main()
