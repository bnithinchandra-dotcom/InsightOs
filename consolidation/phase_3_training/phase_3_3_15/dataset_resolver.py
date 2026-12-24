def resolve_dataset_input(key, trusted_manifests, explicit, output):
    """Inspect the authoritative mount; never choose a conflicting manifest."""
    if key not in PINNED_IDENTITIES:
        raise PermissionError('Unknown model identity')
    if explicit:
        root=Path(explicit)
    elif key=='8b':
        root=Path('/kaggle/input/datasets/nithinchandrab/insightos2-datasets-8b')
    else:
        raise RuntimeError('BLOCKED: supply independent '+key+' dataset directory via INPUT_OVERRIDE; no Kaggle slug established')
    if not root.is_dir():
        raise FileNotFoundError('Dataset mount missing: '+str(root))
    files=sorted(p for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    candidates=[]
    for p in files:
        if p.name=='manifest.json':
            value=json.loads(p.read_bytes())
            if value.get('splits') is not None or value.get('model_key') is not None:
                candidates.append(p)
    report=dict(model_key=key,root=str(root.resolve()),inventory=[dict(path=str(p.resolve()),bytes=p.stat().st_size) for p in files],candidate_manifests=[str(p.resolve()) for p in candidates])
    write_json(Path(output)/'dataset_inventory.json',report)
    if len(candidates)!=1:
        raise RuntimeError('Dataset ambiguity/missing manifest: '+str(report['candidate_manifests']))
    manifest=candidates[0]
    if digest(manifest) not in trusted_manifests:
        raise PermissionError('Dataset manifest is not a verified package identity; retain original files and report integration blocked: '+str(manifest))
    cfg,metadata,sets=load_package(manifest.parent,key,digest(manifest))
    report.update(manifest=str(manifest.resolve()),manifest_sha256=digest(manifest),original_manifest=metadata,resolved_splits={s:str((manifest.parent/(s+'.jsonl')).resolve()) for s in sets},counts={s:len(rows) for s,rows in sets.items()},quality=json.loads((manifest.parent/'quality.json').read_bytes()),status='INTEGRITY_VERIFIED_NOT_APPROVED')
    write_json(Path(output)/'dataset_inventory.json',report)
    return manifest.parent
