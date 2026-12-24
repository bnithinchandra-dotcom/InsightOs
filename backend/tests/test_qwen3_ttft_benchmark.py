"""Offline verification for the streamed TTFT benchmark."""

import asyncio
import json
from pathlib import Path
import sys

import httpx
import pytest

BENCHMARKS = Path(__file__).resolve().parents[1] / "scripts" / "benchmarks"
sys.path.insert(0, str(BENCHMARKS))
from qwen3_ttft_benchmark import capture, request_body


def test_reasoning_arrival_is_timed_without_exporting_text():
    frames = [
        {"message": {"thinking": "private"}},
        {"message": {"content": '{"action":'}},
        {"message": {"content": '"stop"}'}},
        {"done": True, "eval_count": 3, "eval_duration": 1_000_000_000},
    ]

    async def run():
        transport = httpx.MockTransport(
            lambda _: httpx.Response(200, text="\n".join(map(json.dumps, frames)))
        )
        async with httpx.AsyncClient(base_url="http://localhost", transport=transport) as client:
            result = {}
            await capture(client, request_body(0, 8192, 60), result)
        assert result["headers_ms"] <= result["ttft_ms"] <= result["first_content_ms"]
        assert result["first_content_ms"] <= result["last_generated_ms"] <= result["wall_ms"]
        assert result["synthetic_schema_valid"]
        assert result["generation_tokens_per_second"] == 3
        assert "private" not in json.dumps(result)

    asyncio.run(run())


def test_truncated_stream_never_returns_a_decision():
    async def run():
        transport = httpx.MockTransport(
            lambda _: httpx.Response(200, text='{"message":{"content":"{"}}')
        )
        async with httpx.AsyncClient(base_url="http://localhost", transport=transport) as client:
            result = {}
            with pytest.raises(RuntimeError, match="terminal frame"):
                await capture(client, request_body(0, 8192, 60), result)
            assert result == {}

    asyncio.run(run())
