from __future__ import annotations

import json
import logging
import math
import re
import sys
import time
import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Iterator, Protocol

import httpx2
from anyio import CancelScope, fail_after

from app.agent.config import AgentSettings
from app.agent.model_lifecycle import provider_io_deadline, wait_for_owned_worker
from app.agent.contracts import (
    ModelIdentity,
    ModelRequest,
    ModelResponse,
    ProviderCapabilities,
    ProviderHealth,
    ProviderError,
    ProviderMessage,
    RequestTelemetry,
    ToolCall,
    UsageMetadata,
)


MAX_PROVIDER_RESPONSE_BYTES = 1024 * 1024
logger = logging.getLogger(__name__)
_RESOURCE_FAILURE_PATTERN = re.compile(
    r"out of memory|memory allocation|failed to allocate|insufficient memory|not enough memory",
    re.IGNORECASE,
)


def _unique_json_members(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object member")
        result[key] = value
    return result


def _reject_nonstandard_json_constant(value: str) -> Any:
    raise ValueError(f"Non-standard JSON constant: {value}")


@dataclass(frozen=True)
class OllamaStreamChunk:
    content: str = ""
    thinking: str | None = None
    done: bool = False
    done_reason: str | None = None
    usage: UsageMetadata = field(default_factory=UsageMetadata)


class OllamaStreamChunkParser:
    """Parse isolated Ollama NDJSON streams without changing buffered provider behavior."""

    def __init__(
        self,
        *,
        max_chunk_bytes: int = 512 * 1024,
        max_record_bytes: int = 512 * 1024,
        max_input_bytes: int = MAX_PROVIDER_RESPONSE_BYTES,
        max_output_bytes: int = 1024 * 1024,
    ) -> None:
        if min(max_chunk_bytes, max_record_bytes, max_input_bytes, max_output_bytes) <= 0:
            raise ValueError("Ollama stream limits must be positive.")
        self.max_chunk_bytes = max_chunk_bytes
        self.max_record_bytes = max_record_bytes
        self.max_input_bytes = max_input_bytes
        self.max_output_bytes = max_output_bytes
        self._buffer = bytearray()
        self._output_bytes = 0
        self._input_bytes = 0
        self._done_seen = False
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True
        self._buffer.clear()

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def feed(self, chunk: bytes | bytearray | str) -> list[OllamaStreamChunk]:
        return list(self.iter_records(chunk))

    def iter_records(self, chunk: bytes | bytearray | str) -> Iterator[OllamaStreamChunk]:
        if self._cancelled:
            raise ProviderError("provider_request_cancelled", "The Ollama stream was cancelled.")
        if isinstance(chunk, str):
            try:
                raw = chunk.encode("utf-8")
            except UnicodeError:
                raise ProviderError("provider_response_invalid", "The Ollama stream returned invalid UTF-8.") from None
        elif isinstance(chunk, (bytes, bytearray)):
            raw = bytes(chunk)
        else:
            raise ProviderError(
                "provider_response_invalid",
                "The Ollama stream returned an invalid chunk type.",
            )
        if len(raw) > self.max_chunk_bytes:
            raise ProviderError(
                "provider_response_too_large",
                "The Ollama stream returned an oversized network chunk.",
            )
        self._input_bytes += len(raw)
        if self._input_bytes > self.max_input_bytes:
            raise ProviderError(
                "provider_response_too_large",
                "The Ollama stream exceeded the bounded input size.",
            )
        self._buffer.extend(raw)
        start = 0
        while True:
            newline = self._buffer.find(b"\n", start)
            if newline < 0:
                break
            self._check_record_size(newline - start)
            line = bytes(self._buffer[start:newline]).strip()
            start = newline + 1
            if not line:
                continue
            yield from self._parse_line(line)
        del self._buffer[:start]
        self._check_record_size(len(self._buffer))

    def finish(self) -> list[OllamaStreamChunk]:
        if self._cancelled:
            raise ProviderError("provider_request_cancelled", "The Ollama stream was cancelled.")
        final: list[OllamaStreamChunk] = []
        if self._buffer.strip():
            line = bytes(self._buffer).strip()
            self._buffer.clear()
            final = self._parse_line(line)
            if not final:
                raise ProviderError(
                    "provider_response_invalid",
                    "The Ollama stream ended with an invalid final chunk.",
                )
        if not self._done_seen:
            raise ProviderError(
                "provider_response_invalid",
                "The Ollama stream ended without a completion marker.",
            )
        return final

    def _check_record_size(self, size: int) -> None:
        if size > self.max_record_bytes:
            raise ProviderError(
                "provider_response_too_large",
                "The Ollama stream returned an oversized JSON line.",
            )

    def _parse_line(self, line: bytes) -> list[OllamaStreamChunk]:
        if self._done_seen:
            raise ProviderError("provider_response_invalid", "The Ollama stream returned data after completion.")
        try:
            payload = json.loads(
                line.decode("utf-8"),
                object_pairs_hook=_unique_json_members,
                parse_constant=_reject_nonstandard_json_constant,
            )
        except (ValueError, UnicodeError, RecursionError):
            raise ProviderError(
                "provider_response_invalid",
                "The Ollama stream returned malformed JSON.",
            ) from None
        if not isinstance(payload, dict):
            raise ProviderError(
                "provider_response_invalid",
                "The Ollama stream returned an invalid JSON object.",
            )
        usage = _usage(
            payload,
            input_key="prompt_eval_count",
            output_key="eval_count",
            cached_key="prompt_eval_cached",
        )
        telemetry = RequestTelemetry(input_tokens=usage.input_tokens, output_tokens=usage.output_tokens)
        error = payload.get("error")
        if isinstance(error, str) and error:
            raise ProviderError(
                "provider_inference_failed",
                "Ollama reported an inference failure.",
                telemetry=telemetry,
            )

        content = ""
        thinking = None
        message = payload.get("message")
        if message is not None:
            if not isinstance(message, dict):
                raise ProviderError(
                    "provider_response_invalid",
                    "The Ollama stream returned an invalid message.",
                )
            raw_content = message.get("content")
            if raw_content is not None:
                if not isinstance(raw_content, str):
                    raise ProviderError(
                        "provider_response_invalid",
                        "The Ollama stream returned invalid message content.",
                    )
                content = raw_content
            raw_thinking = message.get("thinking")
            if raw_thinking is not None:
                if not isinstance(raw_thinking, str):
                    raise ProviderError(
                        "provider_response_invalid",
                        "The Ollama stream returned invalid thinking content.",
                    )
                thinking = raw_thinking
        try:
            self._output_bytes += len(content.encode("utf-8")) + len((thinking or "").encode("utf-8"))
        except UnicodeError:
            raise ProviderError("provider_response_invalid", "The Ollama stream returned invalid Unicode text.") from None
        if self._output_bytes > self.max_output_bytes:
            raise ProviderError(
                "provider_response_too_large", "The Ollama stream exceeded the bounded output size.", telemetry=telemetry,
            )

        done = payload.get("done")
        if done is not None and not isinstance(done, bool):
            raise ProviderError(
                "provider_response_invalid",
                "The Ollama stream returned an invalid completion marker.",
                telemetry=telemetry,
            )
        done = bool(done)
        if done:
            self._done_seen = True
        done_reason = payload.get("done_reason")
        if done_reason is not None and not isinstance(done_reason, str):
            raise ProviderError(
                "provider_response_invalid",
                "The Ollama stream returned an invalid completion reason.",
                telemetry=telemetry,
            )
        return [
            OllamaStreamChunk(
                content=content,
                thinking=thinking,
                done=done,
                done_reason=done_reason,
                usage=usage,
            )
        ]


class OllamaStreamAsyncReader:
    """Mockable async transport adapter; it is not used by the buffered provider."""

    def __init__(
        self,
        source: AsyncIterator[bytes | bytearray | str],
        *,
        timeout_seconds: float,
        parser: OllamaStreamChunkParser | None = None,
        deadline: float | None = None,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("Ollama stream timeout must be positive.")
        self.source = source
        self.timeout_seconds = timeout_seconds
        self.parser = parser or OllamaStreamChunkParser()
        self.deadline = deadline

    async def __aiter__(self) -> AsyncIterator[OllamaStreamChunk]:
        iterator = self.source.__aiter__()
        loop = asyncio.get_running_loop()
        deadline = self.deadline if self.deadline is not None else loop.time() + self.timeout_seconds
        try:
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise ProviderError(
                        "provider_timeout",
                        "The Ollama stream exceeded its request deadline.",
                    )
                try:
                    raw = await asyncio.wait_for(iterator.__anext__(), timeout=remaining)
                except StopAsyncIteration:
                    break
                except TimeoutError:
                    raise ProviderError(
                        "provider_timeout",
                        "The Ollama stream exceeded its request deadline.",
                    ) from None
                for item in self.parser.iter_records(raw):
                    yield item
            for item in self.parser.finish():
                yield item
        except (GeneratorExit, asyncio.CancelledError, ProviderError):
            self.parser.cancel()
            raise
        finally:
            close = getattr(iterator, "aclose", None)
            if close is not None:
                try:
                    with CancelScope(shield=True):
                        await close()
                except Exception:
                    # Cleanup must not replace the generation, timeout, or cancellation outcome.
                    pass


class ModelProvider(Protocol):
    capabilities: ProviderCapabilities

    def complete(self, request: ModelRequest) -> ModelResponse: ...

    def check_health(self) -> ProviderHealth: ...


class StreamingModelProvider(ModelProvider, Protocol):
    def stream_complete(
        self,
        request: ModelRequest,
    ) -> AsyncIterator[OllamaStreamChunk]: ...


def resolve_streaming_provider(provider: ModelProvider) -> StreamingModelProvider | None:
    """Expose an opt-in streaming implementation without activating it."""
    streaming = getattr(provider, "stream_complete", None)
    if (
        callable(streaming)
        and getattr(provider, "capabilities", None) is not None
        and provider.capabilities.streaming == "supported"
    ):
        return provider
    return None


def _tool_call_id(value: Any, fallback: str) -> str:
    if isinstance(value, str) and value and len(value) <= 128:
        return value
    return fallback


def _parse_tool_calls(raw_calls: Any) -> tuple[ToolCall, ...]:
    if raw_calls is None:
        return ()
    if not isinstance(raw_calls, list) or len(raw_calls) > 32:
        raise ProviderError(
            "provider_response_invalid",
            "The configured model returned an unsupported tool-call response.",
        )
    parsed = []
    for index, raw_call in enumerate(raw_calls):
        if not isinstance(raw_call, dict):
            raise ProviderError(
                "provider_response_invalid",
                "The configured model returned an unsupported tool-call response.",
            )
        function = raw_call.get("function")
        arguments = function.get("arguments") if isinstance(function, dict) else None
        name = function.get("name") if isinstance(function, dict) else None
        if isinstance(arguments, str):
            if len(arguments) > 32 * 1024:
                raise ProviderError(
                    "provider_response_invalid",
                    "The configured model returned an oversized tool request.",
                )
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                raise ProviderError(
                    "provider_response_invalid",
                    "The configured model returned malformed tool arguments.",
                ) from None
        if not isinstance(name, str) or not name or not isinstance(arguments, dict):
            raise ProviderError(
                "provider_response_invalid",
                "The configured model returned an unsupported tool-call response.",
            )
        parsed.append(
            ToolCall(
                id=_tool_call_id(raw_call.get("id"), f"tool-{index + 1}"),
                name=name,
                arguments=arguments,
            )
        )
    return tuple(parsed)


def _finite_nonnegative_number(value: Any) -> float | int | None:
   if isinstance(value, bool) or not isinstance(value, (int, float)):
       return None
   if not math.isfinite(value) or value < 0:
       return None
   return value


def _usage(raw_usage: Any, *, input_key: str, output_key: str, cached_key: str | None = None, reasoning_key: str | None = None) -> UsageMetadata:
    if not isinstance(raw_usage, dict):
        return UsageMetadata()
    input_tokens = raw_usage.get(input_key)
    output_tokens = raw_usage.get(output_key)
    cached_tokens = raw_usage.get(cached_key) if cached_key else None
    reasoning_tokens = raw_usage.get(reasoning_key) if reasoning_key else None
    return UsageMetadata(
        input_tokens=(
            input_tokens
            if isinstance(input_tokens, int) and not isinstance(input_tokens, bool) and input_tokens >= 0
            else None
        ),
        output_tokens=(
            output_tokens
            if isinstance(output_tokens, int) and not isinstance(output_tokens, bool) and output_tokens >= 0
            else None
        ),
        cached_tokens=(
            cached_tokens
            if isinstance(cached_tokens, int) and not isinstance(cached_tokens, bool) and cached_tokens >= 0
            else None
        ),
        reasoning_tokens=(
            reasoning_tokens
            if isinstance(reasoning_tokens, int) and not isinstance(reasoning_tokens, bool) and reasoning_tokens >= 0
            else None
        ),
    )


def _provider_message(raw_message: Any) -> ProviderMessage:
    if not isinstance(raw_message, dict) or raw_message.get("role") != "assistant":
        raise ProviderError(
            "provider_response_invalid",
            "The configured model returned an invalid response.",
        )
    content = raw_message.get("content")
    if content is None:
        content = ""
    if not isinstance(content, str) or len(content) > 64 * 1024:
        raise ProviderError(
            "provider_response_invalid",
            "The configured model returned an invalid response.",
        )
    thinking = raw_message.get("thinking")
    if thinking is not None and (
        not isinstance(thinking, str) or len(thinking) > 64 * 1024
    ):
        raise ProviderError(
            "provider_response_invalid",
            "The configured model returned an invalid response.",
        )
    raw_calls = raw_message.get("tool_calls")
    return ProviderMessage(
        role="assistant",
        content=content,
        tool_calls=_parse_tool_calls(raw_calls),
        thinking=thinking,
    )


def _message_dict(message: ProviderMessage) -> dict[str, Any]:
    result: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.tool_call_id:
        result["tool_call_id"] = message.tool_call_id
    if message.name:
        result["name"] = message.name
    if message.tool_calls:
        result["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": json.dumps(
                        call.arguments,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                },
            }
            for call in message.tool_calls
        ]
    return result


def _ollama_message_dict(message: ProviderMessage) -> dict[str, Any]:
    result: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.thinking:
        result["thinking"] = message.thinking
    if message.tool_calls:
        result["tool_calls"] = [
            {
                "function": {
                    "name": call.name,
                    "arguments": call.arguments,
                },
            }
            for call in message.tool_calls
        ]
    return result


class _HttpProvider:
    capabilities = ProviderCapabilities(
        text_generation="supported",
        tool_calling="supported",
        structured_output="supported",
        streaming="unsupported",
        local_inference="unverified",
    )

    def __init__(self, settings: AgentSettings, *, transport=None):
        self.settings = settings
        self.transport = transport

    def _validate_request_capabilities(self, request: ModelRequest) -> None:
        if request.tools and self.capabilities.tool_calling != "supported":
            raise ProviderError(
                "provider_capability_unsupported",
                "The selected model provider does not support the requested tool-calling feature.",
            )
        if (
            request.response_format is not None
            and self.capabilities.structured_output != "supported"
        ):
            raise ProviderError(
                "provider_capability_unsupported",
                "The selected model provider does not support the requested structured-output feature.",
            )

    def _request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any] | None = None,
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        timeout = timeout_seconds if timeout_seconds is not None else self.settings.timeout_seconds
        deadline = time.monotonic() + timeout
        inherited_deadline = provider_io_deadline.get()
        if inherited_deadline is not None:
            deadline = min(deadline, inherited_deadline)
        # Close the HTTP task in this loop. Closing the loop also avoids waiting
        # for an OS DNS worker that may finish after its await was cancelled.
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(self._request_until(method, url, headers, payload, deadline=deadline))
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            finally:
                loop.close()

    def _post(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            url,
            headers,
            payload,
            timeout_seconds=timeout_seconds,
        )

    def _post_for_request(
        self,
        request: ModelRequest,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> dict[str, Any]:
        return self._post(
            url,
            payload,
            headers,
            timeout_seconds=request.timeout_seconds,
        )

    def _get(self, url: str, headers: dict[str, str]) -> dict[str, Any]:
        return self._request("GET", url, headers)

    async def _request_until(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any] | None = None,
        *,
        deadline: float,
    ) -> dict[str, Any]:
        started = time.monotonic()
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            async with asyncio.timeout(remaining), httpx2.AsyncClient(
                timeout=None, transport=self.transport, follow_redirects=False,
            ) as client:
                request_options: dict[str, Any] = {"headers": headers}
                if payload is not None:
                    request_options["json"] = payload
                async with client.stream(method, url, **request_options) as response:
                    if response.status_code == 429:
                        raise ProviderError(
                            "provider_rate_limited",
                            "The configured model provider is rate limiting requests.",
                            retryable=True,
                        )
                    if response.status_code in {401, 403}:
                        raise ProviderError(
                            "provider_authentication_failed",
                            "The configured model provider rejected its credentials.",
                        )
                    if (
                        response.status_code == 404
                        and self.settings.provider == "ollama"
                        and url.endswith("/api/chat")
                    ):
                        raise ProviderError(
                            "provider_model_unavailable",
                            "The configured Ollama model is unavailable.",
                        )
                    if response.status_code >= 500:
                        error_text = await self._async_error_response_text(response)
                        if (
                            self.settings.provider == "ollama"
                            and _RESOURCE_FAILURE_PATTERN.search(error_text)
                        ):
                            raise ProviderError(
                                "provider_resource_exhausted",
                                "The configured model runtime lacks sufficient memory for this request.",
                            )
                        if (
                            self.settings.provider == "ollama"
                            and url.endswith("/api/chat")
                        ):
                            raise ProviderError(
                                "provider_inference_failed",
                                "Ollama could not generate a response with the configured model.",
                            )
                        raise ProviderError(
                            "provider_unavailable",
                            "The configured model provider is unavailable.",
                            retryable=method.upper() == "GET",
                        )
                    if not response.is_success:
                        raise ProviderError(
                            "provider_request_rejected",
                            "The configured model provider rejected the request.",
                        )
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(body) + len(chunk) > MAX_PROVIDER_RESPONSE_BYTES:
                            raise ProviderError(
                                "provider_response_too_large",
                                "The configured model returned a response that exceeded the safe size limit.",
                            )
                        body.extend(chunk)
        except TimeoutError:
            raise ProviderError(
                "provider_timeout",
                "The configured model request exceeded its wall-clock deadline.",
                telemetry=RequestTelemetry(
                    provider_io_duration_ms=(time.monotonic() - started) * 1000,
                    cancellation_duration_ms=max(0.0, time.monotonic() - deadline) * 1000,
                ),
            ) from None
        except (httpx2.ConnectTimeout, httpx2.PoolTimeout):
            raise ProviderError(
                "provider_unavailable",
                "A connection to the configured model provider could not be established.",
                retryable=True,
            ) from None
        except httpx2.ConnectError:
            raise ProviderError(
                "provider_unavailable",
                "A connection to the configured model provider could not be established.",
                retryable=True,
            ) from None
        except httpx2.TimeoutException:
            raise ProviderError(
                "provider_timeout",
                "The configured model did not respond before the request timed out.",
                retryable=False,
            ) from None
        except httpx2.RequestError:
            raise ProviderError(
                "provider_unavailable",
                "The configured model provider is unavailable.",
                retryable=False,
            ) from None
        try:
            payload_result = json.loads(body)
        except (json.JSONDecodeError, ValueError):
            raise ProviderError(
                "provider_response_invalid",
                "The configured model returned an invalid response.",
            ) from None
        if not isinstance(payload_result, dict):
            raise ProviderError(
                "provider_response_invalid",
                "The configured model returned an invalid response.",
            )
        return payload_result

    async def _async_error_response_text(self, response: Any) -> str:
        body = bytearray()
        async for chunk in response.aiter_bytes():
            remaining = 4096 - len(body)
            if remaining <= 0:
                break
            body.extend(chunk[:remaining])
        try:
            parsed = json.loads(
                body,
                object_pairs_hook=_unique_json_members,
                parse_constant=_reject_nonstandard_json_constant,
            )
        except (json.JSONDecodeError, ValueError):
            return body.decode("utf-8", errors="replace")
        if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
            return parsed["error"]
        return ""

class OllamaProvider(_HttpProvider):
    capabilities = ProviderCapabilities(
        text_generation="supported",
        tool_calling="supported",
        structured_output="supported",
        streaming="unsupported",
        local_inference="supported",
    )

    def _keep_alive_option(self) -> dict[str, int]:
        keep_alive = getattr(self.settings, "ollama_keep_alive_seconds", None)
        if keep_alive is None:
            keep_alive = 300
        return {"keep_alive": keep_alive if keep_alive >= 0 else 0}

    def check_health(self) -> ProviderHealth:
        if not self.settings.model:
            raise ProviderError(
                "provider_not_configured",
                "Configure OLLAMA_MODEL before using the local model provider.",
            )
        model_info = self.installed_model_info().get(self.settings.model)
        if model_info is None:
            return ProviderHealth(status="unavailable")
        version_response = self._get(f"{self.settings.base_url}/api/version", {})
        version = version_response.get("version")
        return ProviderHealth(
            status="healthy",
            runtime_version=version if isinstance(version, str) else None,
            model_identity=ModelIdentity(
                provider="ollama",
                model=self.settings.model,
                digest=(
                    model_info.get("digest")
                    if isinstance(model_info.get("digest"), str)
                    else None
                ),
            ),
            capabilities=self.capabilities,
        )

    def installed_model_info(self) -> dict[str, dict[str, Any]]:
        payload = self._get(f"{self.settings.base_url}/api/tags", {})
        models = payload.get("models")
        if not isinstance(models, list):
            raise ProviderError(
                "provider_response_invalid",
                "Ollama returned an invalid installed-model list.",
            )
        installed: dict[str, dict[str, Any]] = {}
        for item in models:
            if not isinstance(item, dict):
                continue
            for name in (item.get("name"), item.get("model")):
                if isinstance(name, str) and name:
                    installed.setdefault(name, item)
        return installed

    def installed_models(self) -> frozenset[str]:
        return frozenset(self.installed_model_info())

    def loaded_models(self) -> frozenset[str]:
        payload = self._get(f"{self.settings.base_url}/api/ps", {})
        models = payload.get("models")
        if not isinstance(models, list):
            raise ProviderError(
                "provider_response_invalid",
                "Ollama returned an invalid resident-model list.",
            )
        names: set[str] = set()
        for item in models:
            if not isinstance(item, dict):
                raise ProviderError(
                    "provider_response_invalid",
                    "Ollama returned an invalid resident-model entry.",
                )
            name = item.get("name")
            model = item.get("model")
            name_valid = isinstance(name, str) and bool(name.strip())
            model_valid = isinstance(model, str) and bool(model.strip())
            if not name_valid and not model_valid:
                raise ProviderError(
                    "provider_response_invalid",
                    "Ollama returned an invalid resident-model entry.",
                )
            if name is not None and not name_valid:
                raise ProviderError(
                    "provider_response_invalid",
                    "Ollama returned an invalid resident-model entry.",
                )
            if model is not None and not model_valid:
                raise ProviderError(
                    "provider_response_invalid",
                    "Ollama returned an invalid resident-model entry.",
                )
            if name_valid and model_valid and name.strip() != model.strip():
                raise ProviderError(
                    "provider_response_invalid",
                    "Ollama returned inconsistent resident-model entries.",
                )
            candidate = name if name_valid else model
            if (
                not isinstance(candidate, str)
                or not candidate.strip()
                or len(candidate) > 512
            ):
                raise ProviderError(
                    "provider_response_invalid",
                    "Ollama returned an invalid resident-model entry.",
                )
            names.add(candidate.strip())
        return frozenset(names)

    def unload_model(self, model: str) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ProviderError(
                "provider_configuration_invalid",
                "A non-empty model identifier is required for release.",
            )
        payload = self._post(
            f"{self.settings.base_url}/api/generate",
            {
                "model": model,
                "prompt": "",
                "stream": False,
                "keep_alive": 0,
            },
            {},
            timeout_seconds=self.settings.timeout_seconds,
        )
        self._raise_lifecycle_error(payload, "release")
        if payload.get("done") is not True or payload.get("done_reason") != "unload":
            raise ProviderError(
                "provider_model_release_unverified",
                "Ollama did not acknowledge model release.",
            )

    @staticmethod
    def _raise_lifecycle_error(payload: dict[str, Any], action: str) -> None:
        error = payload.get("error")
        if isinstance(error, str) and error:
            raise ProviderError(
                "provider_model_lifecycle_failed",
                f"Ollama could not complete model {action}.",
            )

    async def stream_complete(
        self,
        request: ModelRequest,
    ) -> AsyncIterator[OllamaStreamChunk]:
        self._validate_request_capabilities(request)
        if not isinstance(request.model, str) or not request.model.strip():
            raise ProviderError(
                "provider_not_configured",
                "Configure a model before using the local model provider.",
            )

        configured_num_ctx = getattr(self.settings, "num_ctx", None)
        request_num_ctx = request.context_token_limit
        num_ctx = (
            min(configured_num_ctx, request_num_ctx)
            if isinstance(configured_num_ctx, int)
            and configured_num_ctx > 0
            and isinstance(request_num_ctx, int)
            and request_num_ctx > 0
            else request_num_ctx
            if isinstance(request_num_ctx, int)
            and request_num_ctx > 0
            else configured_num_ctx
        )
        options = {"num_predict": request.max_output_tokens}
        if request.response_format is not None:
            options["temperature"] = 0.0
            options["top_p"] = 1.0
            options["top_k"] = 1
        if isinstance(num_ctx, int) and num_ctx > 0:
            options["num_ctx"] = num_ctx
        thinking_option = (
            {"think": request.reasoning_enabled}
            if request.model.casefold().startswith("qwen3")
            else {}
        )
        payload = {
            "model": request.model,
            "messages": [
                _ollama_message_dict(message) for message in request.messages
            ],
            "tools": list(request.tools),
            "stream": True,
            "options": options,
            **self._keep_alive_option(),
            **thinking_option,
        }
        timeout = (
            request.timeout_seconds
            if isinstance(request.timeout_seconds, (int, float))
            and request.timeout_seconds > 0
            else self.settings.timeout_seconds
        )

        deadline = asyncio.get_running_loop().time() + timeout
        transport = AsyncExitStack()
        try:
            async with asyncio.timeout_at(deadline):
                client = await transport.enter_async_context(httpx2.AsyncClient(
                    timeout=timeout,
                    transport=self.transport,
                    follow_redirects=False,
                ))
                response = await transport.enter_async_context(client.stream(
                    "POST",
                    f"{self.settings.base_url}/api/chat",
                    headers={},
                    json=payload,
                ))
            if response.status_code == 429:
                raise ProviderError(
                    "provider_rate_limited",
                    "The configured model provider is rate limiting requests.",
                    retryable=True,
                )
            if response.status_code in {401, 403}:
                raise ProviderError(
                    "provider_authentication_failed",
                    "The configured model provider rejected its credentials.",
                )
            if response.status_code == 404:
                raise ProviderError(
                    "provider_model_unavailable",
                    "The configured Ollama model is unavailable.",
                )
            if response.status_code >= 500:
                async with asyncio.timeout_at(deadline):
                    error_text = await self._async_error_response_text(response)
                if _RESOURCE_FAILURE_PATTERN.search(error_text):
                    raise ProviderError(
                        "provider_resource_exhausted",
                        "The configured model runtime lacks sufficient memory for this request.",
                    )
                raise ProviderError(
                    "provider_inference_failed",
                    "Ollama could not generate a streamed response.",
                )
            if not response.is_success:
                raise ProviderError(
                    "provider_request_rejected",
                    "The configured model provider rejected the request.",
                )

            async def byte_source():
                async for chunk in response.aiter_bytes():
                    yield chunk

            reader = OllamaStreamAsyncReader(
                byte_source(),
                timeout_seconds=timeout,
                deadline=deadline,
            )
            iterator = reader.__aiter__()
            transport.push_async_callback(iterator.aclose)
            async for chunk in iterator:
                yield chunk
        except (httpx2.ConnectTimeout, httpx2.PoolTimeout):
            raise ProviderError(
                "provider_not_dispatched",
                "A connection to the configured model provider could not be established.",
                retryable=True,
            ) from None
        except httpx2.ConnectError:
            raise ProviderError(
                "provider_not_dispatched",
                "A connection to the configured model provider could not be established.",
                retryable=True,
            ) from None
        except (httpx2.TimeoutException, TimeoutError):
            raise ProviderError(
                "provider_timeout",
                "The configured model did not respond before the request timed out.",
                retryable=False,
            ) from None
        except httpx2.RequestError:
            raise ProviderError(
                "provider_unavailable",
                "The configured model provider is unavailable.",
                retryable=False,
            ) from None
        finally:
            primary_error = sys.exception()

            async def close_transport():
                with fail_after(timeout):
                    await transport.aclose()

            # A second raw Task.cancel() cannot interrupt the owned close task.
            cleanup = asyncio.create_task(close_transport())
            try:
                cancellation = await wait_for_owned_worker(cleanup)
                cleanup.result()
            except Exception as error:
                logger.warning("Ollama stream cleanup failed (%s)", type(error).__name__)
                if primary_error is None:
                    raise ProviderError(
                        "provider_stream_cleanup_failed", "The Ollama stream could not be closed cleanly."
                    ) from None
            else:
                if cancellation is not None and primary_error is None:
                    raise cancellation

    def complete(self, request: ModelRequest) -> ModelResponse:
        self._validate_request_capabilities(request)
        if not isinstance(request.model, str) or not request.model.strip():
            raise ProviderError(
                "provider_not_configured",
                "Configure a model before using the local model provider.",
            )
        thinking_option = (
            {"think": request.reasoning_enabled}
            if request.model.casefold().startswith("qwen3")
            else {}
        )
        configured_num_ctx = getattr(self.settings, "num_ctx", None)
        request_num_ctx = request.context_token_limit
        num_ctx = (
            min(configured_num_ctx, request_num_ctx)
            if isinstance(configured_num_ctx, int)
            and configured_num_ctx > 0
            and isinstance(request_num_ctx, int)
            and request_num_ctx > 0
            else request_num_ctx
            if isinstance(request_num_ctx, int)
            and request_num_ctx > 0
            else configured_num_ctx
        )
        options = {"num_predict": request.max_output_tokens}
        if request.response_format is not None:
            options["temperature"] = 0.0
            options["top_p"] = 1.0
            options["top_k"] = 1
        if isinstance(num_ctx, int) and num_ctx > 0:
            options["num_ctx"] = num_ctx
        keep_alive_option = self._keep_alive_option()
        start = time.perf_counter()
        payload = self._post(
            f"{self.settings.base_url}/api/chat",
            {
                "model": request.model,
                "messages": [
                    _ollama_message_dict(message) for message in request.messages
                ],
                "tools": list(request.tools),
                "stream": False,
                "options": options,
                **thinking_option,
                **keep_alive_option,
                **(
                    {
                        "format": request.response_format
                        if isinstance(request.response_format, dict)
                        else "json"
                    }
                    if request.response_format is not None
                    else {}
                ),
            },
            {},
            timeout_seconds=request.timeout_seconds,
        )
        request_duration_ms = (time.perf_counter() - start) * 1000.0
        if isinstance(payload.get("error"), str) and payload["error"]:
            raise ProviderError(
                "provider_inference_failed",
                "Ollama could not generate a response with the configured model.",
                telemetry=RequestTelemetry(
                    provider="ollama",
                    model=request.model,
                    request_duration_ms=request_duration_ms,
                    finish_reason=str(payload.get("done_reason") or "error"),
                    failure_reason="provider_inference_failed",
                    incomplete=True,
                ),
            )
        message = _provider_message(payload.get("message"))
        if not message.tool_calls and not message.content.strip():
            raise ProviderError(
                "provider_response_invalid",
                "The configured model returned an empty response.",
                telemetry=RequestTelemetry(
                    provider="ollama",
                    model=request.model,
                    request_duration_ms=request_duration_ms,
                    finish_reason=str(payload.get("done_reason") or "empty"),
                    failure_reason="empty_response",
                    incomplete=True,
                ),
            )
        usage = _usage(
            payload,
            input_key="prompt_eval_count",
            output_key="eval_count",
            cached_key="prompt_eval_cached",
        )
        thinking_tokens = (
            payload.get("thinking_tokens")
            if isinstance(payload.get("thinking_tokens"), int)
            and not isinstance(payload.get("thinking_tokens"), bool)
            else None
        )
        if thinking_tokens is not None and thinking_tokens < 0:
            thinking_tokens = None
        prompt_eval_duration_ms = payload.get("prompt_eval_duration")
        generation_duration_ms = payload.get("eval_duration")
        model_load_duration_ms = payload.get("load_duration")
        prompt_eval_duration_ms = (
            prompt_eval_duration_ms / 1_000_000
            if _finite_nonnegative_number(prompt_eval_duration_ms) is not None
            else None
        )
        generation_duration_ms = (
            generation_duration_ms / 1_000_000
            if _finite_nonnegative_number(generation_duration_ms) is not None
            else None
        )
        model_load_duration_ms = (
            model_load_duration_ms / 1_000_000
            if _finite_nonnegative_number(model_load_duration_ms) is not None
            else None
        )
        tokens_per_second = (
            usage.output_tokens / (generation_duration_ms / 1000)
            if usage.output_tokens is not None
            and generation_duration_ms is not None
            and generation_duration_ms > 0
            else None
        )
        return ModelResponse(
            message=message,
            finish_reason=str(payload.get("done_reason") or "stop"),
            usage=usage,
            telemetry=RequestTelemetry(
                provider="ollama",
                model=request.model,
                input_tokens=usage.input_tokens,
                cached_tokens=usage.cached_tokens,
                output_tokens=usage.output_tokens,
                thinking_tokens=thinking_tokens,
                model_load_duration_ms=model_load_duration_ms,
                prompt_eval_duration_ms=prompt_eval_duration_ms,
                generation_duration_ms=generation_duration_ms,
                request_duration_ms=request_duration_ms,
                provider_io_duration_ms=request_duration_ms,
                prompt_tokens_per_second=(
                    usage.input_tokens * 1000 / prompt_eval_duration_ms
                    if usage.input_tokens is not None and prompt_eval_duration_ms else None
                ),
                tokens_per_second=tokens_per_second,
                tool_calls=len(message.tool_calls),
                finish_reason=str(payload.get("done_reason") or "stop"),
                incomplete=str(payload.get("done_reason") or "").lower()
                in {"length", "max_tokens"},
            ),
        )


def create_provider(settings: AgentSettings, *, transport=None) -> ModelProvider:
    if settings.provider == "ollama":
        return OllamaProvider(settings, transport=transport)
    raise ProviderError(
        "provider_not_configured",
        "No model provider is configured. Configure Ollama to use the assistant.",
    )


class EverydayChatProvider(OllamaProvider):
    """Ollama-backed chat provider with streaming enabled for everyday requests."""

    capabilities = ProviderCapabilities(
        text_generation="supported",
        tool_calling="supported",
        structured_output="supported",
        streaming="supported",
        local_inference="supported",
    )
