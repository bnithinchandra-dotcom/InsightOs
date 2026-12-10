from __future__ import annotations

import asyncio
import logging
import threading
import time
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from typing import Literal, Protocol

from anyio import CancelScope

from app.agent.contracts import ProviderError

logger = logging.getLogger(__name__)


async def wait_for_owned_worker(worker: asyncio.Task) -> asyncio.CancelledError | None:
    cancellation = None
    # A thread operation cannot be cancelled. Keep ownership until it finishes.
    with CancelScope(shield=True):
        while not worker.done():
            try:
                await asyncio.shield(worker)
            except asyncio.CancelledError as error:
                cancellation = error
    return cancellation


ModelLifecycleState = Literal[
    "inactive",
    "activating",
    "active",
    "releasing",
    "failed",
    "cancelled",
]


class LifecycleProvider(Protocol):
    def unload_model(self, model: str) -> None: ...

    def loaded_models(self) -> frozenset[str]: ...


@dataclass(frozen=True)
class ModelLifecycleSnapshot:
    state: ModelLifecycleState
    active_model: str | None
    loaded_models: frozenset[str]
    activation_duration_ms: float | None
    release_duration_ms: float | None
    last_error: str | None


class ModelLifecycleManager:
    """Serializes on-demand model generations and releases any resulting residency."""

    def __init__(
        self,
        provider: LifecycleProvider,
        *,
        transition_timeout_seconds: float = 120.0,
    ) -> None:
        if transition_timeout_seconds <= 0:
            raise ValueError("transition_timeout_seconds must be positive.")
        self._provider = provider
        self._transition_timeout_seconds = transition_timeout_seconds
        self._condition = threading.Condition(threading.RLock())
        self._state: ModelLifecycleState = "inactive"
        self._active_model: str | None = None
        self._uncertain_model: str | None = None
        self._leases = 0
        self._activation_duration_ms: float | None = None
        self._release_duration_ms: float | None = None
        self._last_error: str | None = None

    @property
    def active_model(self) -> str | None:
        with self._condition:
            return self._uncertain_model or self._active_model

    def snapshot(self) -> ModelLifecycleSnapshot:
        with self._condition:
            loaded = self._provider.loaded_models()
            return ModelLifecycleSnapshot(
                state=self._state,
                active_model=self._active_model,
                loaded_models=loaded,
                activation_duration_ms=self._activation_duration_ms,
                release_duration_ms=self._release_duration_ms,
                last_error=self._last_error,
            )

    def reconcile(self) -> ModelLifecycleSnapshot:
        with self._condition:
            try:
                loaded = self._provider.loaded_models()
            except BaseException as error:
                self._state = "failed" if isinstance(error, Exception) else "cancelled"
                self._last_error = str(error) if isinstance(error, Exception) else None
                raise
            if self._leases:
                return ModelLifecycleSnapshot(
                    state=self._state,
                    active_model=self._active_model,
                    loaded_models=loaded,
                    activation_duration_ms=self._activation_duration_ms,
                    release_duration_ms=self._release_duration_ms,
                    last_error=self._last_error,
                )
            if self._active_model not in loaded:
                self._active_model = None
                if self._state not in {"failed", "cancelled"}:
                    self._state = "inactive"
            elif self._state not in {"activating", "releasing"}:
                self._state = "active"
            return ModelLifecycleSnapshot(
                state=self._state,
                active_model=self._active_model,
                loaded_models=loaded,
                activation_duration_ms=self._activation_duration_ms,
                release_duration_ms=self._release_duration_ms,
                last_error=self._last_error,
            )

    def activate(self, model: str) -> ModelLifecycleSnapshot:
        if not isinstance(model, str) or not model.strip():
            raise ProviderError(
                "provider_configuration_invalid",
                "A non-empty model identifier is required for activation.",
            )
        raise ProviderError(
            "provider_model_preload_disabled",
            "Models are loaded only by an on-demand inference request.",
        )

    @contextmanager
    def generation_lease(
        self,
        model: str,
        *,
        release_after: bool = True,
    ) -> Generator[None, None, None]:
        with self._condition:
            self._activate_locked(model)
            self._leases += 1
        try:
            yield
        except BaseException as error:
            failure_state: ModelLifecycleState = (
                "failed" if isinstance(error, Exception) else "cancelled"
            )
            with self._condition:
                self._state = failure_state
                self._last_error = str(error) if isinstance(error, Exception) else None
                self._leases -= 1
                self._condition.notify_all()
                if release_after:
                    try:
                        self.release(require_acknowledgement=True)
                    except BaseException as cleanup_error:
                        logger.error(
                            "Model release failed after generation error (code=%s)",
                            getattr(cleanup_error, "code", type(cleanup_error).__name__),
                        )
                    else:
                        self._state = failure_state
            raise
        else:
            with self._condition:
                self._leases -= 1
                self._condition.notify_all()
                if release_after:
                    self.release()

    @asynccontextmanager
    async def async_generation_lease(
        self,
        model: str,
        *,
        release_after: bool = True,
    ) -> AsyncGenerator[None, None, None]:
        lease = self.generation_lease(model, release_after=release_after)
        enter = asyncio.create_task(asyncio.to_thread(lease.__enter__))
        try:
            await asyncio.shield(enter)
        except asyncio.CancelledError as error:
            # Entry can still succeed after cancellation. In that case this
            # request owns the lease and must exit it before returning.
            try:
                await wait_for_owned_worker(enter)
                enter.result()
            except Exception:
                logger.exception("Model lease entry failed during stream cancellation")
            else:
                exit_worker = asyncio.create_task(
                    asyncio.to_thread(lease.__exit__, type(error), error, error.__traceback__)
                )
                await wait_for_owned_worker(exit_worker)
                exit_worker.result()
            raise
        try:
            yield
        except BaseException as error:
            exit_worker = asyncio.create_task(
                asyncio.to_thread(
                    lease.__exit__,
                    type(error),
                    error,
                    error.__traceback__,
                )
            )
            cancellation = await wait_for_owned_worker(exit_worker)
            exit_worker.result()
            if cancellation is not None:
                raise cancellation
            raise
        else:
            exit_worker = asyncio.create_task(
                asyncio.to_thread(lease.__exit__, None, None, None)
            )
            cancellation = await wait_for_owned_worker(exit_worker)
            exit_worker.result()
            if cancellation is not None:
                raise cancellation

    def release(self, *, require_acknowledgement: bool = False) -> ModelLifecycleSnapshot:
        with self._condition:
            model = self._uncertain_model or self._active_model
            if model is None:
                self._state = "inactive"
                return self.snapshot()
            deadline = time.monotonic() + self._transition_timeout_seconds
            while self._leases:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ProviderError(
                        "provider_timeout",
                        "Timed out waiting for an active generation before model release.",
                        retryable=True,
                    )
                self._condition.wait(remaining)
            self._state = "releasing"
            started = time.perf_counter()
            try:
                loaded = self._provider.loaded_models()
                if model in loaded or self._uncertain_model is not None or require_acknowledgement:
                    self._provider.unload_model(model)
                    loaded = self._provider.loaded_models()
                    if model in loaded:
                        raise ProviderError(
                            "provider_model_release_unverified",
                            f"Ollama still reports {model!r} as resident after release.",
                        )
            except BaseException as error:
                self._uncertain_model = model
                self._state = (
                    "failed" if isinstance(error, Exception) else "cancelled"
                )
                self._last_error = str(error) if isinstance(error, Exception) else None
                self._release_duration_ms = (time.perf_counter() - started) * 1000
                raise
            self._release_duration_ms = (time.perf_counter() - started) * 1000
            self._active_model = None
            self._uncertain_model = None
            self._state = "inactive"
            self._last_error = None
            return ModelLifecycleSnapshot("inactive", None, loaded, self._activation_duration_ms,
                                          self._release_duration_ms, None)

    def _activate_locked(self, model: str) -> None:
        deadline = time.monotonic() + self._transition_timeout_seconds
        while self._leases:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderError(
                    "provider_timeout",
                    "Timed out waiting for an active generation before model activation.",
                    retryable=True,
                )
            self._condition.wait(remaining)

        if self._uncertain_model is not None:
            try:
                self.release(require_acknowledgement=True)
            except Exception:
                raise ProviderError(
                    "provider_model_release_unverified",
                    "The previous model release could not be verified. Inference is temporarily unavailable.",
                ) from None

        previous = self._active_model
        started = time.perf_counter()
        self._state = "activating"
        try:
            loaded = self._provider.loaded_models()
            if previous is not None and previous != model and previous in loaded:
                self._state = "releasing"
                self._uncertain_model = previous
                self._provider.unload_model(previous)
                if previous in self._provider.loaded_models():
                    raise ProviderError(
                        "provider_model_release_unverified",
                        f"Ollama still reports {previous!r} as resident during model switching.",
                    )
                self._active_model = None
                self._uncertain_model = None
        except BaseException as error:
            self._state = "failed" if isinstance(error, Exception) else "cancelled"
            self._last_error = str(error) if isinstance(error, Exception) else None
            self._activation_duration_ms = (time.perf_counter() - started) * 1000
            try:
                actual = self._provider.loaded_models()
            except Exception:
                self._active_model = None
            else:
                self._active_model = (
                    previous
                    if previous is not None and previous in actual
                    else model
                    if model in actual
                    else None
                )
            raise
        self._active_model = model
        self._state = "active"
        self._last_error = None
        self._activation_duration_ms = (time.perf_counter() - started) * 1000


_PROCESS_LIFECYCLE_LOCK = threading.Lock()
_PROCESS_LIFECYCLE_MANAGERS: dict[str, ModelLifecycleManager] = {}


def process_model_lifecycle(
    provider: LifecycleProvider,
    key: str,
    *,
    transition_timeout_seconds: float = 120.0,
) -> ModelLifecycleManager:
    """Return one lifecycle coordinator per provider endpoint in this process."""
    if not key or not key.strip():
        raise ValueError("A non-empty lifecycle key is required.")
    with _PROCESS_LIFECYCLE_LOCK:
        manager = _PROCESS_LIFECYCLE_MANAGERS.get(key)
        if manager is None:
            manager = ModelLifecycleManager(
                provider,
                transition_timeout_seconds=transition_timeout_seconds,
            )
            _PROCESS_LIFECYCLE_MANAGERS[key] = manager
        return manager
