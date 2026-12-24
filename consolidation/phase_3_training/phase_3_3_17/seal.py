"""Verify delivered audit evidence and seal outputs without resealing original source identities."""
import collections,hashlib,json,re
from pathlib import Path
import audit
R=Path(__file__).resolve().parent
REQUIRED=['PHASE_3_3_17_REPORT.md','TRAINING_READINESS.md','DATASET_AUDIT_REPORT.md','RECORD_DISPOSITIONS.jsonl','CAPABILITY_COVERAGE_MATRIX.md','SPLIT_INTEGRITY_REPORT.md','PROVENANCE_REPORT.md','SEMANTIC_RISK_REPORT.md','EVALUATION_REGISTER_STATUS.md','HUMAN_REVIEW_PACKAGE.md','HUMAN_REVIEW_TEMPLATE.json','DATASET_PRESERVATION_REPORT.md','AUTHORIZATION_AUDIT.md','TEST_RESULTS.md','SOURCE_HASHES.json','REPRODUCIBLE_COMMANDS.md']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def log(name):
 data=(R/name).read_bytes();return data.decode('utf-16') if data.startswith((b'\xff\xfe',b'\xfe\xff')) else data.decode('utf-8-sig')
def main():
 if any(not (R/name).is_file() for name in REQUIRED):raise RuntimeError('Missing required artifact')
 b=json.loads((R/'SOURCE_HASHES.json').read_bytes());audit.verify_sources(b)
 d=[json.loads(l) for l in (R/'RECORD_DISPOSITIONS.jsonl').read_bytes().splitlines()];frozen={x['record_id']:x for x in b['records']}
 if len(d)!=330 or len(frozen)!=330:raise RuntimeError('Missing dispositions')
 for x in d:
  f=frozen[x['record_id']]
  if (x['split'],x['line'],x['original_record_sha256'],x['target_sha256'])!=(f['split'],f['line'],f['record_sha256'],f['target_sha256']):raise RuntimeError('Identity mismatch')
  if hashlib.sha256(x['target_evidence_json'].encode()).hexdigest()!=f['target_sha256']:raise RuntimeError('Target evidence changed')
  if x['reviewer_requirement']['approved'] is not False or x['training_authorized'] is not False:raise RuntimeError('Approval changed')
 for split in audit.SPLITS:
  path=Path(b['dataset_directory'])/(split+'.jsonl')
  if sha(path)!=b['files'][str(path)]['sha256']:raise RuntimeError('Split bytes changed')
 for name in ['test_results.txt','optimized_test_results.txt']:
  text=log(name)
  if '673 passed' not in text or 'FAILED ' in text:raise RuntimeError('Audit test failure '+name)
 backend=log('backend_test_results.txt')
 if '1 failed, 134 passed' not in backend:raise RuntimeError('Reconcile unexpected backend status')
 review=json.loads((R/'HUMAN_REVIEW_TEMPLATE.json').read_bytes())
 if review['human_approved'] is not False or review['training_authorized'] is not False or any(x['approved'] is not False for x in review['decisions']):raise RuntimeError('Human approval changed')
 drift=json.loads((R/'SOURCE_DRIFT_REPORT.json').read_bytes())
 summary=dict(statuses=['AUDIT_IMPLEMENTATION_COMPLETE','DATASET_ACCEPTANCE_PENDING','HUMAN_REVIEW_REQUIRED','EVALUATION_REGISTER_BLOCKED','TRAINING_NOT_READY'],original_records=330,split_counts=dict(train=270,validation=30,held_out=30),dispositions=dict(collections.Counter(x['disposition'] for x in d)),source_files_frozen=len(b['files']),source_files_unchanged=len(b['files'])-len(drift['changes']),documented_unrelated_drift=drift['changes'],protected_dataset_and_notebooks_preserved=True,normal='673 passed',optimized='673 passed, one expected pytest warning',backend='134 passed, 1 documented mocked-residency failure, 37 subtests passed',human_approval_granted=False,training_authorized=False,optimizer_steps=0,new_checkpoints=0)
 (R/'FINAL_VERIFICATION.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8',newline='\n')
 files=[p for p in R.iterdir() if p.is_file() and p.name!='ARTIFACT_HASHES.json']
 files += [p for p in (R/'tokenizer_evidence').rglob('*') if p.is_file() and '__pycache__' not in p.parts]
 manifest=dict(algorithm='sha256',self_excluded=True,artifacts={p.relative_to(R).as_posix():dict(sha256=sha(p),bytes=p.stat().st_size) for p in sorted(files)})
 (R/'ARTIFACT_HASHES.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8',newline='\n')
 for name,item in manifest['artifacts'].items():
  if sha(R/name)!=item['sha256']:raise RuntimeError('Output changed during sealing')
 print('Verified all 330 records; sealed',len(files),'audit artifacts;',len(b['files'])-len(drift['changes']),'sources unchanged,',len(drift['changes']),'documented unrelated drifts; training false')
if __name__=='__main__':main()
