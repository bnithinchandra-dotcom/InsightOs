"""Pin backend and tests imports to this checkout; never use another editable checkout's fixtures."""
import os,sys,types
from pathlib import Path
R=Path(__file__).resolve().parent;REPO=R.parents[2]
sys.dont_write_bytecode=True
sys.path.insert(0,str(REPO/'backend'));sys.path.insert(0,str(R))
package=types.ModuleType('tests');package.__path__=[str(REPO/'backend/tests')];sys.modules['tests']=package
import pytest
paths=['backend/tests/test_slim_orchestrator.py','backend/tests/test_agent_claim_validation.py','backend/tests/test_agent_engine_tools.py','backend/tests/test_agent_model_router.py']
code=pytest.main(['-p','audit_temp',*[str(REPO/p) for p in paths],'-q','-o','addopts='])
wrong=[]
for name,module in list(sys.modules.items()):
 if name.startswith(('app.','tests.')) and getattr(module,'__file__',None):
  path=Path(module.__file__).resolve()
  if not path.is_relative_to((REPO/'backend').resolve()):wrong.append(str(path))
if wrong:raise RuntimeError('Foreign checkout imported: '+str(wrong))
raise SystemExit(code)
