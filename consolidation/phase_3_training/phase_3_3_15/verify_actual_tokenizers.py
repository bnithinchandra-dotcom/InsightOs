"""Actual cached tokenizer parity and production-contract audit. Never loads model weights."""
import importlib.util,json,sys,traceback,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R))
import runtime as m

def run(root=R):
 results={}
 for key in ['8b','4b','0_6b']:
  folder=root/'kaggle_inputs'/key;output=root/'actual_tokenizer_evidence'/key;output.mkdir(parents=True,exist_ok=True)
  try:
   cfg,manifest,sets=m.load_package(folder,key,m.digest(folder/'manifest.json'))
   tok,collator,encoded,report=m.tokenize_records(folder,cfg,sets,output,local_only=True)
   # Separate direct tokenizer call for every original record, independent of adapter.
   spec=importlib.util.spec_from_file_location('independent_mask_'+key,folder/'masking.py');mask=importlib.util.module_from_spec(spec);spec.loader.exec_module(mask)
   from tokenizers import Tokenizer
   from jinja2 import Environment
   from collections.abc import Mapping
   low=Tokenizer.from_str(tok.backend_tokenizer.to_str());tpl=Environment(trim_blocks=True,lstrip_blocks=True).from_string(tok.chat_template)
   counts={};contracts=[];types=set();first=None
   for split,rows in sets.items():
    passed=0
    for index,row in enumerate(rows,1):
     custom=mask.encode(row['messages'],tpl,low)
     hf=tok.apply_chat_template(row['messages'],tokenize=True,add_generation_prompt=False,enable_thinking=False)
     types.add(type(hf).__module__+'.'+type(hf).__name__)
     mapping=tok.apply_chat_template(row['messages'],tokenize=True,add_generation_prompt=False,enable_thinking=False,return_dict=True)
     types.add(type(mapping).__module__+'.'+type(mapping).__name__)
     if custom['input_ids']!=mapping['input_ids']:raise ValueError('Actual BatchEncoding mismatch')
     ids=hf['input_ids'] if isinstance(hf,Mapping) else hf
     if custom['input_ids']!=ids:raise ValueError(f'Independent mismatch {split}:{index}')
     passed+=1
     if first is None:first=dict(custom_length=len(custom['input_ids']),hf_length=len(ids),exact=True)
     try:score=m.production_score(folder,key,row,row['messages'][-1]['content'])
     except Exception as e:score=dict(error=str(e))
     contracts.append(dict(split=split,line=index,result=score))
    counts[split]=dict(records=len(rows),exact=passed)
   m.write_json(output/'production_contract.json',contracts)
   m.write_json(output/'record_inventory.json',{split:[dict(line=i,sha256=hashlib.sha256(line).hexdigest()) for i,line in enumerate((folder/(split+'.jsonl')).read_bytes().splitlines(),1)] for split in sets})
   results[key]=dict(status='PASS',independent_parity=counts,first_record=first,return_types=sorted(types),revision=cfg['revision'],quality=json.loads((folder/'quality.json').read_bytes()),report=str(output/'tokenization.json'),training_authorized=False)
  except Exception as e:
   results[key]=dict(status='BLOCKED',error=str(e),traceback=traceback.format_exc())
 m.write_json(root/'ACTUAL_TOKENIZER_RESULTS.json',results)
 print(json.dumps(results,indent=2))
 return results
if __name__=='__main__':run()
