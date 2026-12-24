"""Sample host memory, CPU, process RSS and Ollama residency without inference."""

import argparse
from datetime import datetime, timezone
import json
import time
from urllib.request import urlopen

import psutil


def sample_process(process):
    with process.oneshot():
        memory = process.memory_info()
        return {
            "pid": process.pid,
            "name": process.name(),
            "rss_bytes": memory.rss,
            "os_peak_rss_bytes": getattr(memory, "peak_wset", None),
            "cpu_percent": process.cpu_percent(),
        }


def resident_models(base_url):
    try:
        with urlopen(f"{base_url.rstrip('/')}/api/ps", timeout=2) as response:
            models = json.loads(response.read(1024 * 1024))["models"]
            return [{key: model.get(key) for key in ("name", "size", "size_vram")} for model in models]
    except (OSError, KeyError, ValueError) as error:
        return {"error": type(error).__name__}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int, action="append", default=[])
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--samples", type=int, default=2)
    parser.add_argument("--interval", type=float, default=1)
    args = parser.parse_args()
    if args.samples < 1 or args.interval <= 0:
        parser.error("samples and interval must be positive")
    processes = {pid: psutil.Process(pid) for pid in args.pid}
    for process in psutil.process_iter(["name"]):
        if (process.info["name"] or "").lower().startswith("ollama"):
            processes[process.pid] = process
    peaks = {}
    tracked = dict(processes)
    psutil.cpu_percent()
    for process in processes.values():
        try:
            process.cpu_percent()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    for _ in range(args.samples):
        time.sleep(args.interval)
        rows = []
        current = dict(processes)
        for process in processes.values():
            try:
                current.update((child.pid, child) for child in process.children(recursive=True))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        for process in current.values():
            try:
                process = tracked.setdefault(process.pid, process)
                row = sample_process(process)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            peaks[process.pid] = max(peaks.get(process.pid, 0), row["rss_bytes"])
            rows.append({**row, "sampled_peak_rss_bytes": peaks[process.pid]})
        memory, swap = psutil.virtual_memory(), psutil.swap_memory()
        print(json.dumps({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "system_cpu_percent": psutil.cpu_percent(),
            "physical_available_bytes": memory.available,
            "physical_total_bytes": memory.total,
            "swap_free_bytes": swap.free,
            "swap_total_bytes": swap.total,
            "processes": rows,
            "resident_models": resident_models(args.ollama_url),
        }), flush=True)


if __name__ == "__main__":
    main()
