"""Deterministic, source-independent verification distribution."""
from pathlib import Path
from build import zipdir
import zipfile
R=Path(__file__).resolve().parent
FILES=['runtime.py','runtime_validation.py','tokenizer_compat.py','dataset_resolver.py','package_io.py','validate.py','verify_actual_tokenizers.py','workspace_temp.py','conftest.py','pytest.ini','PRESERVATION_BASELINE.json','V2_PROTECTED_HASHES.json','TRAINING_ARGUMENTS_BASELINE.json','environment_manifest.json','environment_manifest.schema.json','dependency_compatibility.json','dependency_decisions.json','wheel_api_evidence.json','evaluation_register.schema.json','evaluation_approval_status.json','inventory.json']
FILES += [p.name for p in R.glob('test_*.py')]
FILES += ['Kaggle_Input_'+key+'.zip' for key in ['8b','4b','0_6b']]
FILES += [p.relative_to(R).as_posix() for folder in ['notebooks','baseline_evidence'] for p in (R/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
def main():
 with zipfile.ZipFile(R/'InsightOS_Phase_3_3_15_Runtime.zip','w',zipfile.ZIP_DEFLATED) as z:
  for name in sorted(set(FILES)):
   info=zipfile.ZipInfo(name,(2020,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,(R/name).read_bytes())
if __name__=='__main__':main()
