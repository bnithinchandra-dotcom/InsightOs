"""Clean extraction with original repository source reads denied."""
import hashlib,json,os,subprocess,sys,zipfile
from pathlib import Path
R=Path(__file__).resolve().parent

def main(destination):
 archive=R/'InsightOS_Phase_3_3_16_8B_Preflight.zip';digest=hashlib.sha256(archive.read_bytes()).hexdigest()
 if (R/(archive.name+'.sha256')).read_text().split()[0]!=digest:raise RuntimeError('Detached hash mismatch')
 if destination.exists():raise RuntimeError('Use a new extraction directory')
 destination.mkdir(parents=True)
 with zipfile.ZipFile(archive) as z:
  if z.testzip():raise RuntimeError('Corrupt ZIP')
  for name in z.namelist():
   if not (destination/name).resolve().is_relative_to(destination.resolve()):raise RuntimeError('Unsafe path')
  z.extractall(destination)
 for name,h in json.loads((destination/'PAYLOAD_HASHES.json').read_bytes()).items():
  if hashlib.sha256((destination/name).read_bytes()).hexdigest()!=h:raise RuntimeError('Payload mismatch '+name)
 code='''
import os,sys,runpy
from pathlib import Path
source=Path(os.environ['BLOCKED_REPO']).resolve();extraction=Path.cwd().resolve();deps=Path(sys.prefix).resolve()
def deny(event,args):
 if event=='open' and args and isinstance(args[0],(str,bytes,os.PathLike)):
  p=Path(os.fsdecode(args[0])).resolve()
  if p.is_relative_to(source) and not p.is_relative_to(extraction) and not p.is_relative_to(deps):raise PermissionError('Original repository read denied: '+str(p))
sys.addaudithook(deny)
sys.path.insert(0,str(extraction))
if sys.argv[1]=='validate':runpy.run_path('validate.py',run_name='__main__')
else:
 import pytest
 raise SystemExit(pytest.main(['-c','pytest.ini','-q']))
'''
 env=dict(os.environ,BLOCKED_REPO=str(R.parents[2]),PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1');env.pop('PYTHONPATH',None)
 results={}
 for name,flags in [('validate',[]),('normal',[]),('optimized',['-O'])]:
  p=subprocess.run([sys.executable,'-I',*flags,'-c',code,name],cwd=destination,env=env,capture_output=True,text=True)
  results[name]=dict(exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr)
  print(name,p.returncode,p.stdout.splitlines()[-1:] or p.stderr[-1000:],flush=True)
 results.update(archive_sha256=digest,extraction=str(destination.resolve()),original_source_reads_blocked=str(R.parents[2]),python=sys.version)
 (R/'CLEAN_EXTRACTION_RESULTS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf8')
 if any(results[k]['exit_code'] for k in ['validate','normal','optimized']):raise SystemExit(1)
if __name__=='__main__':main(Path(sys.argv[1]).resolve())
