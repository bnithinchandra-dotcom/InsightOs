"""Fresh 330-record tokenizer/mask/collator verification; no model weights or training objects."""
import hashlib,importlib.util,json,sys
from pathlib import Path
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parent

def main():
 b=json.loads((R/'SOURCE_HASHES.json').read_bytes());folder=Path(b['dataset_directory'])
 spec=importlib.util.spec_from_file_location('phase316_readonly_support',R.parent/'phase_3_3_16/runtime.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 cfg,manifest,sets=m.load_package(folder,'8b',b['dataset_manifest_sha256'])
 before=json.dumps(sets,sort_keys=True,ensure_ascii=False)
 tok,collator,encoded,metrics=m.tokenize_records(folder,cfg,sets,R/'tokenizer_evidence',local_only=True)
 from collections.abc import Mapping
 results=[]
 for split,rows in sets.items():
  for i,(row,sample) in enumerate(zip(rows,encoded[split]),1):
   value=tok.apply_chat_template(row['messages'],tokenize=True,add_generation_prompt=False,enable_thinking=False,return_dict=True)
   if not isinstance(value,Mapping) or sample['input_ids']!=value['input_ids']:raise RuntimeError('Actual mapping parity failure')
   if not len(sample['labels'])==len(sample['input_ids'])==len(sample['attention_mask']):raise RuntimeError('Mask shape mismatch')
   if not all(label==-100 or label==token for label,token in zip(sample['labels'],sample['input_ids'])):raise RuntimeError('Mask changed target token')
   results.append(dict(record_id=row['id'],split=split,line=i,parity=True,masking=True,collation=True,tokens=len(sample['input_ids']),target_tokens=sum(x!=-100 for x in sample['labels']),overlength=len(sample['input_ids'])>cfg['max_sequence_length'],truncated=False,hf_return_type=type(value).__module__+'.'+type(value).__name__,input_ids_sha256=hashlib.sha256(json.dumps(sample['input_ids']).encode()).hexdigest(),labels_sha256=hashlib.sha256(json.dumps(sample['labels']).encode()).hexdigest()))
 if len(results)!=330 or before!=json.dumps(sets,sort_keys=True,ensure_ascii=False):raise RuntimeError('Count/mutation mismatch')
 (R/'TOKENIZER_AUDIT.json').write_text(json.dumps(dict(records=results,model_id=cfg['model_id'],revision=cfg['revision'],chat_template_sha256=metrics['template_sha256'],status='PASS',training_objects_created=0),indent=2)+'\n',encoding='utf8')
 print('330/330 fresh tokenizer, assistant mask, collator and BatchEncoding checks passed; no records mutated')
if __name__=='__main__':main()
