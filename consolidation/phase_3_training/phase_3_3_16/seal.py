"""Final historical-preservation and artifact seal; excludes only itself from hash recursion."""
import hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 baseline=json.loads((R/'SOURCE_HASHES.json').read_bytes())
 for name,item in baseline['files'].items():
  if sha(Path(name))!=item['sha256']:raise RuntimeError('Historical source changed: '+name)
 clean=json.loads((R/'CLEAN_EXTRACTION_RESULTS.json').read_bytes())
 if any(clean[k]['exit_code'] for k in ['validate','normal','optimized']):raise RuntimeError('Clean verification failed')
 archive=R/'InsightOS_Phase_3_3_16_8B_Preflight.zip'
 if sha(archive)!=clean['archive_sha256'] or sha(archive)!=(R/(archive.name+'.sha256')).read_text().split()[0]:raise RuntimeError('Archive changed after verification')
 for name in ['test_results.txt','optimized_test_results.txt']:
  text=(R/name).read_text(encoding='utf8')
  if '335 passed' not in text or 'FAILED ' in text:raise RuntimeError('Local suite incomplete: '+name)
 if '29 passed' not in (R/'backend_test_results.txt').read_text(encoding='utf8'):raise RuntimeError('Backend suite incomplete')
 import validate
 validate.validate()
 paths=[p for p in R.iterdir() if p.is_file() and p.name!='ARTIFACT_HASHES.json']
 for folder in ['notebooks','baseline_metadata','baseline_evidence','api_source','baseline_analysis']:
  paths += [p for p in (R/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
 result=dict(algorithm='sha256',self_excluded=True,historical_sources_verified=len(baseline['files']),protected_8b_files=len(baseline['protected_8b']),training_authorized=False,optimizer_steps=0,new_checkpoints=0,artifacts={p.relative_to(R).as_posix():dict(sha256=sha(p),bytes=p.stat().st_size) for p in sorted(paths)})
 (R/'ARTIFACT_HASHES.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
 print('Sealed',len(result['artifacts']),'artifacts; all',len(baseline['files']),'historical sources unchanged')
if __name__=='__main__':main()
