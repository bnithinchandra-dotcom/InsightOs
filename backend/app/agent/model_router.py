from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, replace
from contextlib import nullcontext
from typing import Callable, Literal

from app.agent.account_budget import account_generation
from app.agent.config import (
    MAX_HISTORY_MESSAGES,
    MAX_OUTPUT_TOKENS,
    MAX_TOOL_CALLS,
    AgentSettings,
    resolve_task_budget,
    task_budget_for_request,
)
from app.agent.contracts import (
    ModelRequest,
    ModelResponse,
    ProviderError,
    RequestTelemetry,
    UsageMetadata,
)
from app.agent.model_registry import REGISTRY
from app.agent.model_lifecycle import ModelLifecycleManager, bounded_provider_io, process_model_lifecycle
from app.agent.providers import ModelProvider, OllamaProvider

logger = logging.getLogger(__name__)


AgentRole = Literal[
    "orchestrator",
    "data_intelligence",
    "analytics_modelling",
    "insights_visualization",
    "everyday_chat",
]

_ROLE_MODEL_ENV = {
    "orchestrator": "INSIGHTOS_LLM_MODEL_ORCHESTRATOR",
    "data_intelligence": "INSIGHTOS_LLM_MODEL_DATA_INTELLIGENCE",
    "analytics_modelling": "INSIGHTOS_LLM_MODEL_ANALYTICS",
    "insights_visualization": "INSIGHTOS_LLM_MODEL_PRESENTATION",
    "everyday_chat": "EVERYDAY_CHAT_MODEL",
}


@dataclass(frozen=True)
class RoutedCompletion:
    role: AgentRole
    model: str
    response: ModelResponse


class WorkflowTokenBudget:
    def __init__(self, total_tokens: int, final_reserve_tokens: int) -> None:
        self.total_tokens = min(max(1, total_tokens), 100_000)
        self.final_reserve_tokens = min(
            max(0, final_reserve_tokens),
            self.total_tokens,
        )
        self.input_tokens = 0
        self.output_tokens = 0
        self.unmetered_output_reservation = 0
        self._lock = threading.Lock()

    @property
    def consumed_tokens(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.unmetered_output_reservation
        )

    def reserve_output(self, requested_tokens: int, *, is_final: bool) -> int:
        with self._lock:
            remaining = self.total_tokens - self.consumed_tokens
            if not is_final:
                remaining -= self.final_reserve_tokens
            if remaining < 1:
                raise ProviderError(
                    "workflow_token_budget_exhausted",
                    "The workflow reached its model-token budget before this generation.",
                )
            return min(requested_tokens, remaining, MAX_OUTPUT_TOKENS)

    def record(self, reserved_tokens: int, usage: UsageMetadata) -> tuple[int, int]:
        with self._lock:
            self.input_tokens += usage.input_tokens or 0
            if usage.output_tokens is None:
                self.unmetered_output_reservation += reserved_tokens
            else:
                self.output_tokens += usage.output_tokens
            return self.input_tokens, self.output_tokens

    def snapshot(self) -> tuple[int, int, int, int]:
        with self._lock:
            return (
                self.input_tokens,
                self.output_tokens,
                self.total_tokens,
                self.consumed_tokens,
            )


class AgentModelRouter:
    _generation_lock = threading.BoundedSemaphore(1)

    @property
    def supports_constrained_output(self) -> bool:
        return self._settings.provider == "ollama"

    def __init__(
        self,
        *,
        settings: AgentSettings,
        provider: ModelProvider,
        model_overrides: dict[AgentRole, str] | None = None,
        workflow_budget: WorkflowTokenBudget | None = None,
        telemetry_callback: Callable[[RequestTelemetry], None] | None = None,
        model_lifecycle: ModelLifecycleManager | None = None,
        manage_model_lifecycle: bool = False,
        account_owner_id: int | None = None,
    ) -> None:
        self._settings = settings
        self._account_owner_id = account_owner_id
        self._provider = provider
        self._model_overrides = model_overrides or {}
        self._workflow_budget = workflow_budget or WorkflowTokenBudget(
            settings.workflow_token_budget,
            settings.workflow_final_reserve_tokens,
        )
        self._telemetry_callback = telemetry_callback
        self._model_lifecycle = model_lifecycle
        if (
            self._model_lifecycle is None
            and manage_model_lifecycle
            and settings.provider == "ollama"
            and all(
                callable(getattr(type(provider), operation, None))
                for operation in ("unload_model", "loaded_models")
            )
        ):
            if isinstance(provider, OllamaProvider):
                self._model_lifecycle = process_model_lifecycle(
                    provider,
                    settings.base_url.rstrip("/"),
                )
            else:
                self._model_lifecycle = ModelLifecycleManager(provider)

    def release_active_model(self) -> None:
        if self._model_lifecycle is not None:
            self._model_lifecycle.release()

    @property
    def model_lifecycle(self) -> ModelLifecycleManager | None:
        return self._model_lifecycle

    def model_for(self, role: AgentRole, *, warn_candidate: bool = True) -> str:
        override = self._model_overrides.get(role)
        if override is None:
            override = os.getenv(_ROLE_MODEL_ENV[role], "").strip() or None
        model = override or self._settings.model
        if not isinstance(model, str) or not model.strip():
            raise ProviderError(
                "provider_not_configured",
                f"No local model is configured for the {role} role.",
            )
        if len(model) > 160:
            raise ProviderError(
                "provider_configuration_invalid",
                f"The configured model identifier for {role} is too long.",
            )
        # Registry gate applies to the Ollama-only local provider.
        if self._settings.provider == "ollama":
            entry = REGISTRY.require_eligible(model, role)
            if warn_candidate and entry.validation_status == "candidate":
                logger.warning(
                    "Dispatching candidate (unvalidated) model %r for role %r. "
                    "Run an approved live validation before enabling in production.",
                    model,
                    role,
                )
        return model

    @property
    def max_output_tokens(self) -> int:
        return self._settings.max_output_tokens

    def complete(
        self,
        role: AgentRole,
        request: ModelRequest,
    ) -> RoutedCompletion:
        from app.agent.workflow_deadline import bound_seconds, remaining_seconds
        remaining_seconds()
        selection_started = time.monotonic()
        model = self.model_for(role)
        model_selection_ms = (time.monotonic() - selection_started) * 1000.0
        category = request.task_category or "lightweight"
        profile = resolve_task_budget(
            category,
            allow_live_test=request.allow_live_test,
        )
        requested_tokens = task_budget_for_request(
            min(request.max_output_tokens, self._settings.max_output_tokens),
            category,
            allow_live_test=request.allow_live_test,
        )
        output_limit = self._workflow_budget.reserve_output(
            requested_tokens,
            is_final=request.is_final,
        )
        context_limit = profile.context_tokens
        if request.context_token_limit is not None and request.context_token_limit > 0:
            context_limit = min(context_limit, request.context_token_limit)
        configured_context = (
            min(self._settings.num_ctx, context_limit)
            if self._settings.num_ctx is not None
            else None
        )
        bounded_request = replace(
            request,
            model=model,
            timeout_seconds=bound_seconds(min(
                self._settings.timeout_seconds,
                profile.timeout_seconds,
            )),
            max_output_tokens=min(output_limit, profile.max_output_tokens, MAX_OUTPUT_TOKENS),
            reasoning_enabled=(
                request.reasoning_enabled
                and self._settings.reasoning_enabled
                and profile.reasoning_allowed
                and request.response_format is None
            ),
            context_token_limit=context_limit,
        )
        message_limit = min(
            self._settings.max_history_messages,
            profile.max_history_messages,
            MAX_HISTORY_MESSAGES,
        ) + 2
        if role == "orchestrator":
            message_limit += min(
                self._settings.max_tool_calls,
                profile.max_tool_calls,
                MAX_TOOL_CALLS,
            ) * 2 + 1
        if len(bounded_request.messages) > message_limit:
            raise ProviderError(
                "agent_context_too_large",
                "The specialist request exceeded the configured message limit.",
            )
        started = time.monotonic()
        acquired = self._generation_lock.acquire(
            timeout=bounded_request.timeout_seconds,
        )
        if not acquired:
            failure = RequestTelemetry(
                provider=self._settings.provider,
                model=model,
                agent_role=role,
                workflow_id=request.workflow_id,
                task_category=category,
                model_selection_duration_ms=model_selection_ms,
                retries=0,
                request_duration_ms=(time.monotonic() - started) * 1000.0,
                queue_wait_duration_ms=(time.monotonic() - started) * 1000.0,
                router_duration_ms=(time.monotonic() - selection_started) * 1000.0,
                failure_reason="provider_queue_timeout",
                incomplete=True,
                context_truncation=request.context_truncated,
            )
            self._emit(failure)
            raise ProviderError(
                "provider_queue_timeout",
                "The model request timed out waiting for an available inference slot.",
                retryable=True,
                telemetry=failure,
            )
        retries = 0
        retry_delay_ms = 0.0
        queue_wait_ms = (time.monotonic() - started) * 1000.0
        try:
            response, retries, retry_delay_ms = self._complete_with_retries(
                bounded_request,
                model,
                deadline=started + bounded_request.timeout_seconds,
            )
        except ProviderError as error:
            elapsed_ms = (time.monotonic() - started) * 1000.0
            self._workflow_budget.record(output_limit, UsageMetadata())
            error_telemetry = error.telemetry or RequestTelemetry()
            (
                cumulative_input,
                cumulative_output,
                total_budget,
                budget_used,
            ) = (
                self._workflow_budget.snapshot()
            )
            failure = RequestTelemetry(
                **{
                    **error_telemetry.as_dict(),
                    "provider": self._settings.provider,
                    "model": model,
                    "agent_role": role,
                    "workflow_id": request.workflow_id,
                    "task_category": category,
                    "context_allocation_tokens": context_limit,
                    "configured_context_tokens": configured_context,
                    "model_selection_duration_ms": model_selection_ms,
                    "output_token_limit": output_limit,
                    "request_duration_ms": elapsed_ms,
                    "router_duration_ms": (time.monotonic() - selection_started) * 1000.0,
                    "retries": error_telemetry.retries or 0,
                    "queue_wait_duration_ms": queue_wait_ms,
                    "retry_delay_duration_ms": (
                        error_telemetry.retry_delay_duration_ms or 0.0
                    ),
                    "failure_reason": error.code,
                    "incomplete": True,
                    "context_truncation": request.context_truncated,
                    "cumulative_input_tokens": cumulative_input,
                    "cumulative_output_tokens": cumulative_output,
                    "workflow_budget_tokens": total_budget,
                    "workflow_budget_used_tokens": budget_used,
                    "unmetered_output_reservation": self._workflow_budget.unmetered_output_reservation,
                }
            )
            self._emit(failure)
            raise ProviderError(
                error.code,
                error.message,
                retryable=error.retryable,
                telemetry=failure,
            ) from None
        except Exception as error:
            self._workflow_budget.record(output_limit, UsageMetadata())
            elapsed_ms = (time.monotonic() - started) * 1000.0
            logger.exception(
                "Unexpected model provider exception (role=%s workflow=%s error=%s)",
                role,
                request.workflow_id,
                type(error).__name__,
            )
            failure = RequestTelemetry(
                provider=self._settings.provider,
                model=model,
                agent_role=role,
                workflow_id=request.workflow_id,
                task_category=category,
                context_allocation_tokens=context_limit,
                configured_context_tokens=configured_context,
                model_selection_duration_ms=model_selection_ms,
                output_token_limit=bounded_request.max_output_tokens,
                request_duration_ms=elapsed_ms,
                router_duration_ms=(time.monotonic() - selection_started) * 1000.0,
                retries=retries,
                queue_wait_duration_ms=queue_wait_ms,
                retry_delay_duration_ms=retry_delay_ms,
                failure_reason="provider_unavailable",
                incomplete=True,
                context_truncation=request.context_truncated,
                cumulative_input_tokens=self._workflow_budget.snapshot()[0],
                cumulative_output_tokens=self._workflow_budget.snapshot()[1],
                workflow_budget_tokens=self._settings.workflow_token_budget,
                workflow_budget_used_tokens=self._workflow_budget.consumed_tokens,
                unmetered_output_reservation=(
                    self._workflow_budget.unmetered_output_reservation
                ),
            )
            self._emit(failure)
            raise ProviderError(
                "provider_unavailable",
                "The model provider raised an unexpected local inference failure.",
                telemetry=failure,
            ) from None
        finally:
            self._generation_lock.release()
        self._workflow_budget.record(output_limit, response.usage)
        (
            cumulative_input,
            cumulative_output,
            total_budget,
            budget_used,
        ) = (
            self._workflow_budget.snapshot()
        )
        provider_telemetry = response.telemetry
        request_telemetry = replace(
            provider_telemetry or RequestTelemetry(),
            provider=self._settings.provider,
            model=model,
            agent_role=role,
            workflow_id=request.workflow_id,
            task_category=category,
            context_allocation_tokens=context_limit,
            configured_context_tokens=configured_context,
            model_selection_duration_ms=model_selection_ms,
            output_token_limit=bounded_request.max_output_tokens,
            input_tokens=response.usage.input_tokens,
            cached_tokens=response.usage.cached_tokens,
            output_tokens=response.usage.output_tokens,
            thinking_tokens=response.usage.reasoning_tokens,
            request_duration_ms=(
                provider_telemetry.request_duration_ms
                if provider_telemetry and provider_telemetry.request_duration_ms is not None
                else (time.monotonic() - started) * 1000.0
            ),
            router_duration_ms=(time.monotonic() - selection_started) * 1000.0,
            queue_wait_duration_ms=queue_wait_ms,
            retry_delay_duration_ms=retry_delay_ms,
            tool_calls=len(response.message.tool_calls),
            retries=retries,
            finish_reason=response.finish_reason,
            context_truncation=request.context_truncated,
            incomplete=response.finish_reason.lower() in {"length", "max_tokens"},
            cumulative_input_tokens=cumulative_input,
            cumulative_output_tokens=cumulative_output,
            workflow_budget_tokens=total_budget,
            workflow_budget_used_tokens=budget_used,
            unmetered_output_reservation=(
                self._workflow_budget.unmetered_output_reservation
            ),
        )
        self._emit(request_telemetry)
        response = replace(response, telemetry=request_telemetry)
        remaining_seconds()
        return RoutedCompletion(role=role, model=model, response=response)

    def _complete_with_retries(
        self,
        request: ModelRequest,
        model: str,
        *,
        deadline: float,
    ) -> tuple[ModelResponse, int, float]:
        retries = 0
        retry_delay_ms = 0.0
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderError(
                    "provider_timeout",
                    "The model request exceeded its total time budget.",
                    telemetry=RequestTelemetry(
                        retries=retries,
                        retry_delay_duration_ms=retry_delay_ms,
                    ),
                )
            cleanup_metrics = {}
            try:
                with (
                    account_generation(self._account_owner_id)
                    if self._account_owner_id is not None else nullcontext()
                ) as meter:
                    with (
                        self._model_lifecycle.generation_lease(
                            model,
                            deadline=deadline,
                            cleanup_metrics=cleanup_metrics,
                            release_after=(
                                (getattr(self._settings, "ollama_keep_alive_seconds", None) or 0) == 0
                            ),
                        )
                        if self._model_lifecycle is not None else nullcontext()
                    ):
                        try:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                raise ProviderError("provider_timeout", "The model attempt expired during activation.")
                            attempt_request = replace(request, timeout_seconds=remaining)
                            with bounded_provider_io(deadline):
                                response = self._provider.complete(attempt_request)
                        except ProviderError as error:
                            if meter is not None and error.telemetry is not None:
                                meter(UsageMetadata(
                                    input_tokens=error.telemetry.input_tokens,
                                    output_tokens=error.telemetry.output_tokens,
                                ))
                            raise
                        if meter is not None:
                            meter(response.usage, unmetered_output=attempt_request.max_output_tokens)
                response = replace(response, telemetry=replace(
                    response.telemetry or RequestTelemetry(), **cleanup_metrics,
                ))
                return response, retries, retry_delay_ms
            except ProviderError as error:
                can_retry = (
                    error.retryable
                    and retries + 1 < self._settings.max_provider_attempts
                    and (
                        self._model_lifecycle is None
                        or self._model_lifecycle.active_model is None
                    )
                )
                telemetry = replace(
                    error.telemetry or RequestTelemetry(),
                    retries=retries,
                    retry_delay_duration_ms=retry_delay_ms,
                    **cleanup_metrics,
                )
                if not can_retry:
                    raise ProviderError(
                        error.code,
                        error.message,
                        retryable=error.retryable,
                        telemetry=telemetry,
                    ) from None
                delay = min(
                    self._settings.retry_initial_delay_seconds * (2**retries),
                    self._settings.retry_max_delay_seconds,
                )
                if delay >= deadline - time.monotonic():
                    raise ProviderError(
                        error.code,
                        error.message,
                        retryable=error.retryable,
                        telemetry=telemetry,
                    ) from None
                retries += 1
                retry_delay_ms += delay * 1000.0
                time.sleep(delay)

    def _emit(self, telemetry: RequestTelemetry) -> None:
        logger.info(
            "Model generation telemetry",
            extra={"model_request_telemetry": telemetry.as_dict()},
        )
        if self._telemetry_callback is not None:
            self._telemetry_callback(telemetry)
