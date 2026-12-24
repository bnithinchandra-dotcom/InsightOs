from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal
from datetime import datetime, timezone
from uuid import uuid4


Role = Literal["system", "user", "assistant", "tool"]
CapabilityStatus = Literal["supported", "unsupported", "unverified"]
AgentExecutionStatus = Literal[
    "completed",
    "partial",
    "failed",
    "provider_unavailable",
    "blocked",
    "unsupported",
]


AssistantStreamEventType = Literal[
    "status",
    "progress",
    "tool_started",
    "tool_completed",
    "validation",
    "text_delta",
    "completed",
    "error",
    "cancelled",
]

ASSISTANT_STREAM_EVENT_MAX_BYTES = 16 * 1024
ASSISTANT_STREAM_TOTAL_PAYLOAD_MAX_BYTES = 1 * 1024 * 1024


@dataclass(frozen=True)
class AssistantStreamEvent:
    event_id: str
    conversation_id: int
    workflow_id: str | None
    sequence: int
    event_type: AssistantStreamEventType
    payload: dict[str, Any]
    timestamp: str

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id:
            raise ValueError("Assistant stream event_id must be a non-empty string.")
        if isinstance(self.conversation_id, bool) or not isinstance(self.conversation_id, int):
            raise ValueError("Assistant stream conversation_id must be an integer.")
        if self.conversation_id <= 0:
            raise ValueError("Assistant stream conversation_id must be positive.")
        if self.workflow_id is not None and (
            not isinstance(self.workflow_id, str) or not self.workflow_id
        ):
            raise ValueError("Assistant stream workflow_id must be a non-empty string or None.")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int):
            raise ValueError("Assistant stream sequence must be an integer.")
        if self.sequence < 1:
            raise ValueError("Assistant stream sequence must be positive.")
        if not isinstance(self.event_type, str):
            raise ValueError("Assistant stream event_type must be a string.")
        if self.event_type not in {
            "status",
            "progress",
            "tool_started",
            "tool_completed",
            "validation",
            "completed",
            "error",
            "cancelled",
        }:
            raise ValueError("Assistant stream event_type is unsupported.")
        if not isinstance(self.payload, dict):
            raise ValueError("Assistant stream payload must be an object.")
        unsafe_payload_keys = {
            "content",
            "text",
            "thinking",
            "raw",
            "tool_arguments",
            "tool_result",
            "model_json",
            "draft",
            "analytics",
        }
        if set(self.payload).intersection(unsafe_payload_keys):
            raise ValueError("Assistant stream payload contains an unsafe internal field.")
        safe_payload_keys = {
            "stage",
            "status",
            "code",
            "message",
            "tool",
            "tool_status",
            "validated",
            "completed",
            "duration_ms",
        }
        if not set(self.payload).issubset(safe_payload_keys):
            raise ValueError("Assistant stream payload contains an unknown public field.")
        for key, value in self.payload.items():
            if key == "duration_ms":
                valid = value is None or type(value) in (int, float) and value >= 0
            elif key in {"validated", "completed"}:
                valid = isinstance(value, bool)
            else:
                valid = isinstance(value, str)
            if not valid:
                raise ValueError("Assistant stream payload fields must contain public scalar metadata.")
        if not isinstance(self.timestamp, str) or not self.timestamp:
            raise ValueError("Assistant stream timestamp must be a non-empty string.")
        try:
            import json

            encoded = json.dumps(
                self.as_dict(),
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeError) as error:
            raise ValueError("Assistant stream event payload is not JSON-safe.") from error
        if len(encoded) > ASSISTANT_STREAM_EVENT_MAX_BYTES:
            raise ValueError("Assistant stream event exceeds the bounded event size.")

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "conversation_id": self.conversation_id,
            "workflow_id": self.workflow_id,
            "sequence": self.sequence,
            "event_type": self.event_type,
            "payload": self.payload,
            "timestamp": self.timestamp,
        }


class AssistantStreamEventEmitter:
    TERMINAL_TYPES = frozenset({"completed", "error", "cancelled"})
    SAFE_PAYLOAD_KEYS = frozenset({
        "stage",
        "status",
        "code",
        "message",
        "tool",
        "tool_status",
        "validated",
        "completed",
        "duration_ms",
    })
    UNSAFE_PAYLOAD_KEYS = frozenset({
        "content",
        "text",
        "thinking",
        "raw",
        "tool_arguments",
        "tool_result",
        "model_json",
        "draft",
        "analytics",
    })

    def __init__(
        self,
        *,
        conversation_id: int,
        workflow_id: str | None = None,
    ) -> None:
        if isinstance(conversation_id, bool) or not isinstance(conversation_id, int):
            raise ValueError("Assistant stream conversation_id must be an integer.")
        if conversation_id <= 0:
            raise ValueError("Assistant stream conversation_id must be positive.")
        self.conversation_id = conversation_id
        self.workflow_id = workflow_id
        self.sequence = 0
        self._terminal_emitted = False
        self._total_payload_bytes = 0

    @property
    def terminal_emitted(self) -> bool:
        return self._terminal_emitted

    def emit(
        self,
        event_type: AssistantStreamEventType,
        payload: dict[str, Any] | None = None,
    ) -> AssistantStreamEvent:
        if event_type not in {
            "status",
            "progress",
            "tool_started",
            "tool_completed",
            "validation",
            "completed",
            "error",
            "cancelled",
        }:
            raise ValueError(
                "text_delta is not supported by the safe assistant stream foundation."
            )
        if self._terminal_emitted:
            raise RuntimeError("Only one terminal assistant stream event may be emitted.")
        public_payload = payload.copy() if isinstance(payload, dict) else {} if payload is None else payload
        if not isinstance(public_payload, dict):
            raise ValueError("Assistant stream payload must be an object.")
        if set(public_payload).intersection(self.UNSAFE_PAYLOAD_KEYS):
            raise ValueError("Assistant stream payload contains an unsafe internal field.")
        if not set(public_payload).issubset(self.SAFE_PAYLOAD_KEYS):
            raise ValueError("Assistant stream payload contains an unknown public field.")
        event = AssistantStreamEvent(
            event_id=uuid4().hex,
            conversation_id=self.conversation_id,
            workflow_id=self.workflow_id,
            sequence=self.sequence + 1,
            event_type=event_type,
            payload=public_payload,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        try:
            import json

            payload_bytes = len(
                json.dumps(
                    public_payload,
                    ensure_ascii=False,
                    allow_nan=False,
                    separators=(",", ":"),
                ).encode("utf-8")
            )
        except (TypeError, ValueError, UnicodeError) as error:
            raise ValueError("Assistant stream payload is not JSON-safe.") from error
        if self._total_payload_bytes + payload_bytes > ASSISTANT_STREAM_TOTAL_PAYLOAD_MAX_BYTES:
            raise ValueError("Assistant stream exceeded its bounded total payload size.")
        self._total_payload_bytes += payload_bytes
        self.sequence = event.sequence
        if event_type in self.TERMINAL_TYPES:
            self._terminal_emitted = True
        return event


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ProviderMessage:
    role: Role
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None
    thinking: str | None = None


@dataclass(frozen=True)
class ModelRequest:
    model: str
    messages: tuple[ProviderMessage, ...]
    tools: tuple[dict[str, Any], ...]
    max_output_tokens: int
    response_format: Literal["json"] | dict[str, Any] | None = None
    task_category: str | None = None
    workflow_id: str | None = None
    timeout_seconds: float | None = None
    reasoning_enabled: bool = False
    context_truncated: bool = False
    is_final: bool = False
    context_token_limit: int | None = None
    allow_live_test: bool = False


@dataclass(frozen=True)
class UsageMetadata:
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    reasoning_tokens: int | None = None


@dataclass(frozen=True)
class RequestTelemetry:
    provider: str | None = None
    model: str | None = None
    agent_role: str | None = None
    workflow_id: str | None = None
    task_category: str | None = None
    context_allocation_tokens: int | None = None
    configured_context_tokens: int | None = None
    output_token_limit: int | None = None
    input_tokens: int | None = None
    cached_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    model_selection_duration_ms: float | None = None
    model_load_duration_ms: float | None = None
    queue_wait_duration_ms: float | None = None
    retry_delay_duration_ms: float | None = None
    time_to_first_token_ms: float | None = None
    prompt_eval_duration_ms: float | None = None
    generation_duration_ms: float | None = None
    request_duration_ms: float | None = None
    router_duration_ms: float | None = None
    provider_io_duration_ms: float | None = None
    cancellation_duration_ms: float | None = None
    cleanup_duration_ms: float | None = None
    cleanup_error: str | None = None
    lifecycle_admission_duration_ms: float | None = None
    active_lease_count: int | None = None
    resident_models_before: tuple[str, ...] | None = None
    resident_models_after: tuple[str, ...] | None = None
    prompt_tokens_per_second: float | None = None
    tokens_per_second: float | None = None
    tool_calls: int | None = None
    retries: int | None = None
    finish_reason: str | None = None
    context_truncation: bool = False
    failure_reason: str | None = None
    incomplete: bool = False
    cumulative_input_tokens: int | None = None
    cumulative_output_tokens: int | None = None
    workflow_budget_tokens: int | None = None
    workflow_budget_used_tokens: int | None = None
    unmetered_output_reservation: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "agent_role": self.agent_role,
            "workflow_id": self.workflow_id,
            "task_category": self.task_category,
            "context_allocation_tokens": self.context_allocation_tokens,
            "configured_context_tokens": self.configured_context_tokens,
            "output_token_limit": self.output_token_limit,
            "input_tokens": self.input_tokens,
            "cached_tokens": self.cached_tokens,
            "output_tokens": self.output_tokens,
            "thinking_tokens": self.thinking_tokens,
            "model_selection_duration_ms": self.model_selection_duration_ms,
            "model_load_duration_ms": self.model_load_duration_ms,
            "queue_wait_duration_ms": self.queue_wait_duration_ms,
            "retry_delay_duration_ms": self.retry_delay_duration_ms,
            "time_to_first_token_ms": self.time_to_first_token_ms,
            "prompt_eval_duration_ms": self.prompt_eval_duration_ms,
            "generation_duration_ms": self.generation_duration_ms,
            "request_duration_ms": self.request_duration_ms,
            "router_duration_ms": self.router_duration_ms,
            "provider_io_duration_ms": self.provider_io_duration_ms,
            "cancellation_duration_ms": self.cancellation_duration_ms,
            "cleanup_duration_ms": self.cleanup_duration_ms,
            "cleanup_error": self.cleanup_error,
            "lifecycle_admission_duration_ms": self.lifecycle_admission_duration_ms,
            "active_lease_count": self.active_lease_count,
            "resident_models_before": self.resident_models_before,
            "resident_models_after": self.resident_models_after,
            "prompt_tokens_per_second": self.prompt_tokens_per_second,
            "tokens_per_second": self.tokens_per_second,
            "tool_calls": self.tool_calls,
            "retries": self.retries,
            "finish_reason": self.finish_reason,
            "context_truncation": self.context_truncation,
            "failure_reason": self.failure_reason,
            "incomplete": self.incomplete,
            "cumulative_input_tokens": self.cumulative_input_tokens,
            "cumulative_output_tokens": self.cumulative_output_tokens,
            "workflow_budget_tokens": self.workflow_budget_tokens,
            "workflow_budget_used_tokens": self.workflow_budget_used_tokens,
            "unmetered_output_reservation": self.unmetered_output_reservation,
        }


@dataclass(frozen=True)
class ModelResponse:
    message: ProviderMessage
    finish_reason: str
    usage: UsageMetadata = field(default_factory=UsageMetadata)
    telemetry: RequestTelemetry | None = None


@dataclass(frozen=True)
class ModelIdentity:
    provider: str
    model: str
    digest: str | None = None


@dataclass(frozen=True)
class ProviderCapabilities:
    text_generation: CapabilityStatus
    tool_calling: CapabilityStatus
    structured_output: CapabilityStatus
    streaming: CapabilityStatus
    local_inference: CapabilityStatus

    def as_dict(self) -> dict[str, CapabilityStatus]:
        return {
            "text_generation": self.text_generation,
            "tool_calling": self.tool_calling,
            "structured_output": self.structured_output,
            "streaming": self.streaming,
            "local_inference": self.local_inference,
        }


@dataclass(frozen=True)
class ProviderHealth:
    status: Literal["healthy", "unavailable"]
    runtime_version: str | None = None
    model_identity: ModelIdentity | None = None
    capabilities: ProviderCapabilities | None = None


class ProviderError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        telemetry: RequestTelemetry | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.telemetry = telemetry


class ToolExecutionError(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


@dataclass(frozen=True)
class ToolResult:
    status: Literal["succeeded", "failed"]
    summary: str
    data: dict[str, Any] | list[Any] | None = None
    warnings: tuple[str, ...] = ()
    references: tuple[dict[str, Any], ...] = ()
    limitations: tuple[str, ...] = ()
    error_code: str | None = None
    retryable: bool | None = None
    scheduler_attempts: int | None = None
    scheduler_max_retries: int | None = None
    scheduler_task_id: str | None = None
    scheduler_workflow_id: str | None = None
    retry_identity: str | None = None


@dataclass(frozen=True)
class ToolActivity:
    tool_name: str
    label: str
    status: Literal["succeeded", "failed"]
    summary: str
    references: tuple[dict[str, Any], ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class AgentOutcome:
    status: AgentExecutionStatus
    assistant_text: str
    activities: tuple[ToolActivity, ...]
    structured_results: tuple[dict[str, Any], ...]
    warnings: tuple[str, ...]
    usage: UsageMetadata
    error_code: str | None = None
    telemetry: tuple[RequestTelemetry, ...] = ()
