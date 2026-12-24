import json
import pytest
from transformers import BatchEncoding
from tokenizer_compat import input_ids, require_exact_parity
from test_runtime import runtime, ROOT

@pytest.mark.parametrize('value', [[151644,42,151645], BatchEncoding({'input_ids':[151644,42,151645]}), {'input_ids':(151644,42,151645)}])
def test_single(value):
    assert input_ids(value)==[151644,42,151645]
    assert require_exact_parity([151644,42,151645],value)

def test_batch():
    assert input_ids(BatchEncoding({'input_ids':[[1,2],[3]]}),batched=True)==[[1,2],[3]]

@pytest.mark.parametrize('value',[None,'input_ids',{},[True],[1.0],[-1],[],[[1]],{'input_ids':[[1]]},[1,[2]]])
def test_invalid(value):
    with pytest.raises(TypeError):input_ids(value)

@pytest.mark.parametrize('value',[[1,2],[[[1]]],[],[[True]]])
def test_invalid_batch(value):
    with pytest.raises(TypeError):input_ids(value,batched=True)

@pytest.mark.parametrize('other',[[151644,43,151645],[151644,42],[151644,42,151645,0]])
def test_mismatch(other):
    with pytest.raises(ValueError,match='first_difference'):require_exact_parity([151644,42,151645],other)

@pytest.mark.parametrize('key',['8b','4b','0_6b'])
def test_unchanged_source_data(key):
    m=runtime();folder=ROOT/'kaggle_inputs'/key
    cfg,manifest,sets=m.load_package(folder,key,m.digest(folder/'manifest.json'))
    protected=json.loads((ROOT/'V2_PROTECTED_HASHES.json').read_bytes())[key]
    for name,digest in protected.items():assert m.digest(folder/name)==digest
    assert cfg['lora']['rank']==(32 if key=='0_6b' else 16)
    assert cfg['lora']['alpha']==(64 if key=='0_6b' else 32)

def test_unknown_mount(tmp_path):
    m=runtime()
    with pytest.raises(PermissionError):m.resolve_dataset_input('invalid',[],None,tmp_path)
    for key in ['4b','0_6b']:
        with pytest.raises(RuntimeError,match='INPUT_OVERRIDE'):m.resolve_dataset_input(key,[],None,tmp_path)

def test_ambiguous_mount(tmp_path):
    m=runtime()
    for name in ['a','b']:
        p=tmp_path/name;p.mkdir();(p/'manifest.json').write_text('{"model_key":"8b"}')
    with pytest.raises(RuntimeError,match='ambiguity'):m.resolve_dataset_input('8b',[],tmp_path,tmp_path/'out')
