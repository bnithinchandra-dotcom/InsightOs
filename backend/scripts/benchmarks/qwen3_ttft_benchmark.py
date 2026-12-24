"""Measure cold and warm streamed Ollama inference with synthetic planner inputs."""

import argparse
import asyncio
import json
import sys
import time

import httpx
import psutil

from qwen3_live_benchmark import (
    _memory_admission_error,
    _read_memory,
    _required_free_gb,
)

MODEL = "qwen3:8b"
WORKLOADS = {"short": 0, "typical": 80, "large": 180}
SCHEMA = {
    "type": "object",
    "properties": {"action": {"enum": ["inspect", "stop"]}},
    "required": ["action"],
    "additionalProperties": False,
}
GIB = 1024 ** 3


def request_body(rows, context, keep_alive):
    evidence = "\n".join(
        f"Verified aggregate {index}: count={100 + index}, missing=0, mean={index % 11}."
        for index in range(rows)
    )
    return {
        "model": MODEL,
        "messages": [{"role": "user", "content":
            "Choose inspect or stop. Inspect if verified evidence is missing. "
            "Return the action as JSON.\n" + evidence}],
        "stream": True,
        "think": True,
        "format": SCHEMA,
        "keep_alive": keep_alive,
        "options": {"num_ctx": context, "num_predict": 256, "temperature": 0},
    }


async def capture(client, body, measurements):
    result = {}
    content = []
    started = time.perf_counter()
    async with client.stream("POST", "/api/chat", json=body) as response:
        response.raise_for_status()
        result["headers_ms"] = (time.perf_counter() - started) * 1000
        async for line in response.aiter_lines():
            if not line:
                continue
            elapsed = (time.perf_counter() - started) * 1000
            frame = json.loads(line)
            if frame.get("error"):
                raise RuntimeError("Ollama reported an inference failure.")
            message = frame.get("message") or {}
            visible = message.get("content")
            if message.get("thinking") or visible:
                result.setdefault("ttft_ms", elapsed)
                result["last_generated_ms"] = elapsed
            if visible:
                result.setdefault("first_content_ms", elapsed)
                content.append(visible)
            if frame.get("done"):
                result["wall_ms"] = elapsed
                for key in ("total_duration", "load_duration", "prompt_eval_duration", "eval_duration"):
                    result[key + "_ms"] = frame[key] / 1e6 if key in frame else None
                for key in ("prompt_eval_count", "eval_count", "done_reason"):
                    result[key] = frame.get(key)
                duration = result["eval_duration_ms"]
                count = result["eval_count"]
                result["generation_tokens_per_second"] = count * 1000 / duration if count is not None and duration else None
                try:
                    decision = json.loads("".join(content))
                except ValueError:
                    decision = None
                result["synthetic_schema_valid"] = (
                    isinstance(decision, dict) and set(decision) == {"action"}
                    and decision["action"] in ("inspect", "stop")
                )
                for key in ("ttft_ms", "first_content_ms", "last_generated_ms"):
                    result.setdefault(key, None)
                measurements.update(result)
                return
    raise RuntimeError("Ollama closed the stream before a terminal frame.")


async def monitor(samples):
    psutil.cpu_percent()
    while True:
        memory = await asyncio.to_thread(_read_memory)
        physical = psutil.virtual_memory()
        samples.append((physical.available, physical.used, psutil.cpu_percent()))
        error = _memory_admission_error(memory, 0.5)
        if error:
            raise RuntimeError("Inference stopped by memory guard. " + error)
        await asyncio.sleep(0.5)


async def measure(client, body):
    samples, result = [], {}
    async with asyncio.timeout(240):
        async with asyncio.TaskGroup() as group:
            guard = group.create_task(monitor(samples))
            try:
                await capture(client, body, result)
            finally:
                guard.cancel()
    if samples:
        result["minimum_available_ram_bytes"] = min(row[0] for row in samples)
        result["peak_used_ram_bytes"] = max(row[1] for row in samples)
        result["peak_system_cpu_percent"] = max(row[2] for row in samples)
    return result


async def inventory(client, path):
    response = await client.get(path)
    response.raise_for_status()
    return response.json()["models"]


async def run(args):
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", timeout=10, trust_env=False,
    ) as probe:
        installed = next((row for row in await inventory(probe, "/api/tags")
                          if row["name"] == MODEL), None)
        if installed is None or installed["details"]["quantization_level"] != "Q4_K_M":
            raise RuntimeError("The assigned Q4_K_M model is unavailable.")
        required = _required_free_gb({"size_bytes": installed["size"]}, already_loaded=False)
        error = _memory_admission_error(_read_memory(), required)
        residents = await inventory(probe, "/api/ps")
        print(json.dumps({"model": MODEL, "digest": installed["digest"],
                          "required_free_gib": required, "resident_count": len(residents),
                          "physical_available_gib": psutil.virtual_memory().available / GIB,
                          "memory_admission_error": error}), flush=True)
        if not args.exclusive_run:
            return
        if error or residents:
            raise RuntimeError(error or "Cold benchmark requires an empty Ollama runner.")
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:11434",
            timeout=httpx.Timeout(240, connect=5), trust_env=False,
        ) as client:
            for name, rows in WORKLOADS.items():
                for phase, keep_alive in (("cold", 60), ("warm", 0)):
                    resident = await inventory(probe, "/api/ps")
                    expected = [] if phase == "cold" else [MODEL]
                    if [row["name"] for row in resident] != expected:
                        raise RuntimeError("Ollama residency changed outside the expected sequence.")
                    error = _memory_admission_error(_read_memory(), required if phase == "cold" else 1)
                    if error:
                        raise RuntimeError(error)
                    result = await measure(client, request_body(rows, args.context, keep_alive))
                    after = await inventory(probe, "/api/ps")
                    print(json.dumps({"workload": name, "phase": phase, "num_ctx_requested": args.context,
                                      "runner_after": [{key: row.get(key) for key in
                                                        ("name", "size", "size_vram", "context_length")}
                                                       for row in after],
                                      **result}), flush=True)
                    if not result["synthetic_schema_valid"]:
                        raise RuntimeError("Synthetic planner response failed schema validation.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", type=int, default=8192)
    parser.add_argument("--exclusive-run", action="store_true",
                        help="Run inference only during an exclusive local Ollama test window.")
    args = parser.parse_args()
    if not 8192 <= args.context <= 40960:
        parser.error("Use a context between 8192 and 40960 tokens.")
    try:
        asyncio.run(run(args))
    except (RuntimeError, OSError, TimeoutError, httpx.HTTPError, ExceptionGroup) as error:
        print(f"Benchmark stopped ({type(error).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
