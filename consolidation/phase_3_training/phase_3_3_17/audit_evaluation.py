"""Search existing JSON/ZIP artifacts for registers; test metadata never becomes approval."""
import io,json,hashlib,os,zipfile
from pathlib import Path
R=Path(__file__).resolve().parent;ROOT=R.parents[2]

def main():
 candidates=[];issues=[];counts=dict(files=0,archives=0,json=0,archive_json=0)
 def inspect(raw,label,archived=False):
  if not (label.endswith('approved_evaluation_8b.json') or b'"human_approved"' in raw):return
  try:value=json.loads(raw)
  except Exception as e:issues.append(dict(path=label,error=str(e)));return
  if not isinstance(value,dict):return
  if not label.endswith('approved_evaluation_8b.json') and not(value.get('human_approved') is True and 'records' in value):return
  test_only=any(t in label.lower() for t in ['.test_evidence','test_rejected','rejected_register','pytest','test-only']) or str(value.get('review_reference','')).upper().startswith('TEST')
  candidates.append(dict(path=label,sha256=hashlib.sha256(raw).hexdigest(),human_approved=value.get('human_approved'),review_reference=value.get('review_reference'),model_id=value.get('model_id'),dataset_manifest_sha256=value.get('dataset_manifest_sha256'),approval_identity=value.get('reviewer_identity'),approval_timestamp=value.get('approval_timestamp'),classification='TEST_ONLY_NOT_HUMAN_APPROVAL' if test_only else 'NO_INDEPENDENT_HUMAN_APPROVAL_EVIDENCE',current_approval_verified=False,reason='Test rejection/fixture metadata cannot authorize generation.' if test_only else 'A boolean/reference alone does not establish reviewer identity, timestamp, scope and independent sign-off. No linked current human approval evidence was identified.'))
 def archive(data,label,depth=0):
  counts['archives']+=1
  try:
   with zipfile.ZipFile(data) as z:
    for item in z.infolist():
     if item.is_dir():continue
     if item.filename.endswith('.json'):
      counts['archive_json']+=1;inspect(z.read(item),label+'!'+item.filename,True)
     elif item.filename.endswith('.zip'):
      if depth<2:archive(io.BytesIO(z.read(item)),label+'!'+item.filename,depth+1)
      else:issues.append(dict(path=label+'!'+item.filename,error='Nested archive depth limit 2; not accepted as approval'))
  except (OSError,ValueError,zipfile.BadZipFile) as e:issues.append(dict(path=label,error=str(e)))
 for current,dirs,files in os.walk(ROOT,onerror=lambda e:issues.append(dict(path=e.filename,error=str(e)))):
  dirs[:]=[d for d in dirs if d not in {'.git','.venv','node_modules','__pycache__','.api_target'} and not d.startswith('.pytest')]
  for name in files:
   p=Path(current)/name
   try:
    if name.endswith('.json'):
     counts['json']+=1;inspect(p.read_bytes(),str(p.relative_to(ROOT)))
    elif name.endswith('.zip'):archive(p,str(p.relative_to(ROOT)))
    else:continue
    counts['files']+=1
   except OSError as e:issues.append(dict(path=str(p),error=str(e)))
 report=dict(status='BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER',counts=counts,candidates=candidates,issues=issues,scope=str(ROOT),exclusions=['.git','.venv','node_modules','__pycache__','.api_target','.pytest*'],historical_and_test_artifacts_searched=True,genuine_approved_registers=0,required_artifact='approved_evaluation_8b.json',required_schema=str(R.parent/'phase_3_3_16/evaluation_register.schema.json'),approval_reviewer_and_timestamp='Require external review evidence linked by review_reference and exact register hash; existing schema has no reviewer/timestamp fields.',generation_run=False)
 (R/'EVALUATION_REGISTER_AUDIT.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8');print('Searched',counts,'candidates',len(candidates),'issues',len(issues),'genuinely approved: 0')
if __name__=='__main__':main()
