"""Read-only environment and dataset acceptance probe. Never loads model weights."""
from __future__ import annotations

import argparse
import importlib.metadata as metadata
import json
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
EXPECTED = {
    "torch": "2.8.0", "transformers": "4.57.3", "trl": "1.20.0",
    "peft": "0.18.0", "bitsandbytes": "0.49.2", "unsloth": "2026.12.7",
    "accelerate": "1.12.0", "datasets": "4.4.1", "safetensors": "0.7.0",
}


def inspect(config_path: Path) -> dict:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    errors = []
    packages = {}
    for package, expected in EXPECTED.items():
        try:
            actual = metadata.version(package)
        except metadata.PackageNotFoundError:
            actual = None
        packages[package] = actual
        if actual != expected:
            errors.append(f"package_mismatch:{package}:{actual}:{expected}")
    check = subprocess.run([sys.executable, "-m", "pip", "check"], capture_output=True, text=True)
    if check.returncode:
        errors.append("pip_check_failed")
    hardware = {"cuda_available": False, "devices": []}
    try:
        import torch
        hardware["torch_cuda_version"] = torch.version.cuda
        hardware["cuda_available"] = torch.cuda.is_available()
        if hardware["cuda_available"]:
            for index in range(torch.cuda.device_count()):
                props = torch.cuda.get_device_properties(index)
                hardware["devices"].append({"name": props.name, "total_vram_gb": round(props.total_memory / 2**30, 2), "compute_capability": f"{props.major}.{props.minor}"})
        else:
            errors.append("cuda_unavailable")
    except ImportError:
        errors.append("torch_unavailable")
    if config["precision"] == "bf16" and not any(float(d["compute_capability"]) >= 8 for d in hardware["devices"]):
        errors.append("bf16_gpu_unavailable")
    if config["method"] == "qlora" and not hardware["cuda_available"]:
        errors.append("4bit_cuda_unavailable")
    paths = config["dataset"]
    counts = {}
    for split in ("train", "validation", "held_out"):
        path = BASE / paths[split]
        if not path.is_file():
            errors.append(f"missing_split:{split}")
            continue
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        counts[split] = len(rows)
        if not rows or any(not isinstance(row.get("messages"), list) for row in rows):
            errors.append(f"invalid_split:{split}")
    manifest_name = "8b_turns" if config["model_key"] == "8b" else f'{config["model_key"]}_records'
    manifest = BASE / "DATASET_TRANSFORMATION_MANIFESTS" / f"{manifest_name}.jsonl"
    if not manifest.is_file() or any(json.loads(line).get("training_eligible") is not True for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()):
        errors.append("record_level_acceptance_pending")
    errors.append("tokenizer_template_and_label_mask_unverified")
    errors.append("measured_peak_memory_unavailable")
    return {"config": str(config_path), "model_id": config["model_id"], "revision": config["revision"], "packages": packages, "pip_check": check.stdout + check.stderr, "hardware": hardware, "split_counts": counts, "errors": errors, "training_ready": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = inspect(args.config)
    rendered = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if result["training_ready"] else 2)
