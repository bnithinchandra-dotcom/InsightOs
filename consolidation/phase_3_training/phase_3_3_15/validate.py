"""Independent notebook, archive, dataset and configuration validation."""
import ast,hashlib,json,zipfile
from pathlib import Path
import runtime
R=Path(__file__).resolve().parent

def validate():
 results={}
 baseline=json.loads((R/'V2_PROTECTED_HASHES.json').read_bytes())
 for key,label in [('8b','8B'),('4b','4B'),('0_6b','0_6B')]:
  folder=R/'kaggle_inputs'/key
  cfg,manifest,sets=runtime.load_package(folder,key,runtime.digest(folder/'manifest.json'))
  for name,h in baseline[key].items():
   if runtime.digest(folder/name)!=h:raise RuntimeError('Protected source changed '+name)
  with zipfile.ZipFile(R/f'Kaggle_Input_{key}.zip') as z:
   if z.testzip():raise RuntimeError('Corrupt ZIP')
   for name in z.namelist():
    if hashlib.sha256(z.read(name)).hexdigest()!=runtime.digest(folder/name):raise RuntimeError('ZIP member mismatch')
  nb=json.loads((R/'notebooks'/f'InsightOS_Qwen3_{label}_Training.ipynb').read_bytes())
  if nb['nbformat']!=4:raise RuntimeError('Invalid notebook version')
  import jsonschema
  jsonschema.validate(nb,{'type':'object','required':['nbformat','nbformat_minor','metadata','cells'],'properties':{'nbformat':{'const':4},'nbformat_minor':{'type':'integer','minimum':0},'metadata':{'type':'object'},'cells':{'type':'array','items':{'type':'object','required':['cell_type','metadata','source'],'properties':{'cell_type':{'enum':['code','markdown','raw']},'metadata':{'type':'object'},'source':{'type':'array','items':{'type':'string'}}},'allOf':[{'if':{'properties':{'cell_type':{'const':'code'}}},'then':{'required':['outputs','execution_count'],'properties':{'outputs':{'type':'array'},'execution_count':{'type':['integer','null']}}}}]}}}})
  for c in nb['cells']:
   if c['cell_type']=='code':
    compile(''.join(c['source']),'notebook','exec')
    if c['outputs'] or c['execution_count'] is not None:raise RuntimeError('Executed notebook supplied')
  first=next(c for c in nb['cells'] if c['cell_type']=='code')
  if ''.join(first['source']).rsplit("\nKEY='",1)[0] != (R/'runtime.py').read_text(encoding='utf8'):raise RuntimeError('Notebook runtime mismatch')
  results[key]='PASS'
 return results
if __name__=='__main__':print(json.dumps(validate(),indent=2))
