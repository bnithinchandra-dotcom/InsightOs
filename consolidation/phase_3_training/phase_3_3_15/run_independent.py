"""Verify the distributed ZIP with no source checkout. Optional source-read denial."""
import argparse,hashlib,json,os,subprocess,sys,zipfile
from pathlib import Path
def main(archive,destination,output,forbid_source=None):
    if destination.exists():raise RuntimeError('Use a new empty destination')
    destination.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise RuntimeError('Corrupt distribution ZIP')
        for n in z.namelist():
            if not (destination/n).resolve().is_relative_to(destination.resolve()):raise RuntimeError('Unsafe ZIP member')
        z.extractall(destination)
    env=dict(os.environ);env.pop('PYTHONPATH',None);env.update(PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1')
    guard='''
import os,sys,runpy
from pathlib import Path
blocked=Path(os.environ['INSIGHTOS_FORBIDDEN_SOURCE']).resolve() if os.environ.get('INSIGHTOS_FORBIDDEN_SOURCE') else None
dependencies=Path(sys.prefix).resolve()
extraction=Path.cwd().resolve()
def deny_source(event,args):
    if blocked is not None and event=='open' and args and isinstance(args[0],(str,bytes,os.PathLike)):
        p=Path(os.fsdecode(args[0])).resolve()
        if p.is_relative_to(blocked) and not p.is_relative_to(dependencies) and not p.is_relative_to(extraction):raise PermissionError('Original repository source read denied: '+str(p))
sys.addaudithook(deny_source)
sys.path.insert(0,str(Path.cwd()))
if sys.argv[1]=='validate':
    from package_io import ensure_packages
    ensure_packages(Path.cwd())
    runpy.run_path('validate.py',run_name='__main__')
elif sys.argv[1]=='tokenizers':runpy.run_path('verify_actual_tokenizers.py',run_name='__main__')
else:
    import pytest
    raise SystemExit(pytest.main(['-c','pytest.ini','-q']))
'''
    if forbid_source:env['INSIGHTOS_FORBIDDEN_SOURCE']=str(forbid_source.resolve())
    results={}
    for name,flags in [('validate',[]),('normal',[]),('optimized',['-O']),('tokenizers',[])]:
        run=subprocess.run([sys.executable,'-I',*flags,'-c',guard,name if name in ('validate','tokenizers') else 'tests'],cwd=destination,env=env,capture_output=True,text=True)
        results[name]=dict(exit_code=run.returncode,stdout=run.stdout,stderr=run.stderr)
    results.update(archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),extraction_directory=str(destination.resolve()),source_reads_blocked=None if forbid_source is None else str(forbid_source.resolve()),dependency_environment=sys.prefix)
    output.write_text(json.dumps(results,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:(v['exit_code'],v['stdout'].splitlines()[-1] if v['stdout'].splitlines() else v['stderr']) for k,v in results.items() if isinstance(v,dict)},indent=2))
    if any(v['exit_code'] for v in results.values() if isinstance(v,dict)):raise SystemExit(1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('destination',type=Path);p.add_argument('output',type=Path);p.add_argument('--forbid-source',type=Path);a=p.parse_args();main(a.archive,a.destination,a.output,a.forbid_source)
