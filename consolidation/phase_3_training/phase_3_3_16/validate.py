"""Validate corrected notebook/support plus unchanged model-specific data package."""
import ast
import hashlib
import json
import zipfile
from pathlib import Path
import runtime
from package_io import ensure_packages

R=Path(__file__).resolve().parent

def validate():
    ensure_packages(R)
    folder=R/'kaggle_inputs'/'8b'
    cfg,manifest,sets=runtime.load_package(folder,'8b',runtime.digest(folder/'manifest.json'))
    protected=json.loads((R/'SOURCE_HASHES.json').read_bytes())['protected_8b']
    for name,h in protected.items():
        if runtime.digest(folder/name)!=h:raise RuntimeError('Protected source changed: '+name)
    if {s:len(rows) for s,rows in sets.items()}!={'train':270,'validation':30,'held_out':30}:raise RuntimeError('Record count changed')
    if (folder/'config.json').read_bytes()!=(R/'baseline_metadata'/'config.json').read_bytes():raise RuntimeError('Configuration changed')
    if (folder/'manifest.json').read_bytes()!=(R/'baseline_metadata'/'manifest.json').read_bytes():raise RuntimeError('Original manifest changed')
    with zipfile.ZipFile(R/'Kaggle_Input_8b.zip') as z:
        if z.testzip():raise RuntimeError('Corrupt ZIP')
        for name in z.namelist():
            if hashlib.sha256(z.read(name)).hexdigest()!=runtime.digest(folder/name):raise RuntimeError('ZIP mismatch')
    nb=json.loads((R/'notebooks'/'InsightOS_Qwen3_8B_Training.ipynb').read_bytes())
    if nb.get('nbformat')!=4 or not isinstance(nb.get('metadata'),dict):raise RuntimeError('Invalid notebook structure')
    cells=[c for c in nb['cells'] if c['cell_type']=='code']
    for c in cells:
        if c['execution_count'] is not None or c['outputs']:raise RuntimeError('New notebook must be unexecuted')
        compile(''.join(c['source']),'notebook','exec')
    if ''.join(cells[0]['source']).rsplit("\nKEY='",1)[0]!=(R/'runtime.py').read_text(encoding='utf8'):raise RuntimeError('Notebook/support mismatch')
    # The authorization cells are inspected only, never executed by this validator.
    if 'RUN_PILOT_TRAINING = False' not in ''.join(cells[8]['source']):raise RuntimeError('Training default changed')
    if 'RUN_TRAINING=False' not in ''.join(cells[-1]['source']) or 'RUN_EXPORT=False' not in ''.join(cells[-1]['source']):raise RuntimeError('Execution/export defaults changed')
    before=(R/'baseline_evidence'/'ORIGINAL_RUNTIME.py').read_text(encoding='utf8')
    original={n.name:ast.get_source_segment(before,n) for n in ast.parse(before).body if isinstance(n,ast.FunctionDef)}
    after=(R/'runtime.py').read_text(encoding='utf8')
    patched={n.name:ast.get_source_segment(after,n) for n in ast.parse(after).body if isinstance(n,ast.FunctionDef)}
    allowed={'feasibility','inspect_training_api','create_trainer'}
    for name,text in original.items():
        if name not in allowed and patched.get(name)!=text:raise RuntimeError('Unrelated function changed: '+name)
    return {'8b':'PASS'}

if __name__=='__main__':print(json.dumps(validate(),indent=2))
