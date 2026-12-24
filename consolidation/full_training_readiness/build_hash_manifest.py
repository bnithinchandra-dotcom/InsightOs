from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
SOURCE = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets"))


def hash_file(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    sources, candidates, configs, evaluations = {}, {}, {}, {}
    source_baselines = {}
    for model, source_dir in (("8b", "8b"), ("4b", "4b"), ("0_6b", "0.6b")):
        if model == "0_6b":
            manifest_path = next((SOURCE / source_dir).glob("dataset_manifest*.json"))
            archive_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            expected_hashes = {split: archive_manifest["split_artifacts"][f"{split}.jsonl"]["sha256"] for split in ("train", "validation", "held_out")}
        else:
            manifest_path = BASE.parents[1] / f"consolidation/remediation_phase_1/{model}_remediation/{model}_remediation_manifest.json"
            expected_hashes = json.loads(manifest_path.read_text(encoding="utf-8"))["source_hashes"]
        for split in ("train", "validation", "held_out"):
            paths = list((SOURCE / source_dir).glob(f"{split}*.jsonl"))
            if len(paths) != 1:
                raise ValueError(f"Missing or ambiguous {source_dir}/{split} source")
            actual = hash_file(paths[0])
            if actual != expected_hashes[split]:
                raise ValueError(f"Source baseline hash mismatch: {model}/{split}")
            sources[f"{model}/{split}"] = {"path": str(paths[0]), "sha256": actual}
            source_baselines[f"{model}/{split}"] = {"baseline_manifest": str(manifest_path), "expected": expected_hashes[split], "actual": actual, "match": True}
            candidates[f"{model}/{split}"] = hash_file(BASE / f"DATASETS/{model}/{split}.jsonl")
        configs[model] = hash_file(BASE / f"TRAINING_CONFIGURATIONS/{model}_qlora_v1.json")
        evaluations[model] = hash_file(BASE / f"EVALUATION_PIPELINES/{model}_suite.json")
    result = {"source_dataset_hashes": sources, "source_baseline_comparisons": source_baselines, "candidate_dataset_hashes": candidates, "training_configuration_hashes": configs, "evaluation_suite_hashes": evaluations}
    (BASE / "FILE_HASH_MANIFEST.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps({key: len(value) for key, value in build().items()}))
