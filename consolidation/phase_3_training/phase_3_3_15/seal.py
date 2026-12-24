"""Seal the delivered engineering artifacts and check immutable parent/source identities."""
import hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent
P=R.parent/'phase_3_3_14'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 source=json.loads((R/'SOURCE_HASHES.json').read_bytes())
 for name,h in source.items():
  if sha(P/name)!=h:raise RuntimeError('Parent source changed: '+name)
 protected=json.loads((R/'V2_PROTECTED_HASHES.json').read_bytes())
 for key,files in protected.items():
  for name,h in files.items():
   if sha(R/'kaggle_inputs'/key/name)!=h:raise RuntimeError('Protected bytes changed: '+key+'/'+name)
 verification=json.loads((R/'FINAL_EXTRACTION_VERIFICATION.json').read_bytes())
 if any(verification[k]['exit_code'] for k in ['validate','normal','optimized','tokenizers']):raise RuntimeError('Independent subprocess failure')
 if sha(R/'InsightOS_Phase_3_3_15_Runtime.zip')!=verification['archive_sha256']:raise RuntimeError('Distribution changed after verification')
 extracted=Path(verification['extraction_directory'])
 actual=json.loads((extracted/'ACTUAL_TOKENIZER_RESULTS.json').read_bytes())
 for key,total in [('8b',330),('4b',300),('0_6b',300)]:
  if actual[key]['status']!='PASS' or sum(v['exact'] for v in actual[key]['independent_parity'].values())!=total:raise RuntimeError('Independent parity failure: '+key)
 paths=[p for p in R.iterdir() if p.is_file() and p.name!='ARTIFACT_HASHES.json']
 for folder in ['notebooks','kaggle_inputs','actual_tokenizer_evidence','baseline_evidence','original_manifests','dataset_evidence']:
  paths += [p for p in (R/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
 hashes={p.relative_to(R).as_posix():{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(paths)}
 (R/'ARTIFACT_HASHES.json').write_text(json.dumps({'algorithm':'sha256','self_excluded':True,'protected_parent_sources_verified':len(source),'members':hashes},indent=2)+'\n',encoding='utf8')
 print('Sealed',len(hashes),'artifacts; original data and source hashes unchanged')
if __name__=='__main__':main()
