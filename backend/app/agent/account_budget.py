"""Persist and enforce the hardware cooldown at the model-call boundary."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from math import ceil

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.agent.contracts import ProviderError, UsageMetadata
from app.database import SessionLocal
from app.models.user import User
from app.models.workflow import WorkflowExecution


ACCOUNT_MODEL_TOKEN_LIMIT = 24_000
ACCOUNT_MODEL_COOLDOWN = timedelta(hours=5)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def bound_stream_db_waits(session) -> None:
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("SET LOCAL lock_timeout = '5s'"))
        session.execute(text("SET LOCAL statement_timeout = '315s'"))


def _admit_account(user: User | None, now: datetime) -> None:
    if user is None or user.disabled:
        raise ProviderError("authentication_required", "Sign in again to use the AI assistant.")
    if user.model_stream_reservation_id is not None:
        if user.model_stream_reserved_until is not None and user.model_stream_reserved_until > now:
            raise ProviderError("account_model_busy", "An AI generation is already reserved for this account.")
        # The expired debit stays charged. A late reconciler cannot refund it
        # against a newer reservation or cooldown window.
        user.model_stream_reservation_id = None
        user.model_stream_reserved_until = None
    if user.model_cooldown_until is not None:
        remaining = (user.model_cooldown_until - now).total_seconds()
        if remaining > 0:
            minutes = ceil(remaining / 60)
            wait = "one minute" if minutes == 1 else f"{minutes} minutes"
            raise ProviderError(
                "account_model_cooldown",
                f"Your account reached 24,000 model tokens. AI generation will be available in about "
                f"{wait}. Data tools are still available.",
            )
        user.model_tokens_used = 0
        user.model_cooldown_until = None


def _debit(user: User, total: int, now: datetime) -> None:
    user.model_tokens_used = min(ACCOUNT_MODEL_TOKEN_LIMIT, total)
    user.model_cooldown_until = (
        now + ACCOUNT_MODEL_COOLDOWN if user.model_tokens_used == ACCOUNT_MODEL_TOKEN_LIMIT else None
    )


def reserve_stream_generation(owner_id: int, workflow_id: str, *, input_allowance: int, output_limit: int,
                              expires_in: float) -> bool:
    """Atomically reserve a conservative allowance before handing off generation."""
    try:
        with SessionLocal.begin() as session:
            bound_stream_db_waits(session)
            user = session.get(User, owner_id, with_for_update=True)
            workflow = session.get(WorkflowExecution, workflow_id, with_for_update=True)
            if workflow is None or workflow.owner_user_id != owner_id or workflow.status != "running":
                raise ProviderError("stream_test_cancelled", "The streaming workflow is no longer running.")
            scope = dict(workflow.source_scope or {})
            if scope.get("stream_budget") is not None:
                return False
            now = _now()
            _admit_account(user, now)
            previous = user.model_tokens_used
            estimate = input_allowance + output_limit
            scope["stream_budget"] = {
                "status": "reserved", "basis": "estimated_allowance", "input_allowance": input_allowance,
                "output_limit": output_limit, "estimated_tokens": estimate, "previous_tokens": previous,
            }
            workflow.source_scope = scope
            workflow.stream_usage_receipt_id = workflow_id
            workflow.stream_dispatch_state = "reserved"
            workflow.stream_settlement_status = "pending"
            workflow.stream_finalization_status = "pending"
            user.model_stream_reservation_id = workflow_id
            user.model_stream_reserved_until = now + timedelta(seconds=expires_in)
            _debit(user, previous + estimate, now)
            return True
    except SQLAlchemyError:
        raise ProviderError("account_model_budget_unavailable", "AI usage could not be reserved.") from None


def settle_stream_generation(
    owner_id: int,
    workflow_id: str,
    usage: UsageMetadata,
    *,
    dispatched: bool,
    basis_override: str | None = None,
    dispatch_state: str | None = None,
) -> None:
    """Preserve measured components and reconcile at most once per workflow."""
    try:
        with SessionLocal.begin() as session:
            bound_stream_db_waits(session)
            user = session.get(User, owner_id, with_for_update=True)
            workflow = session.get(WorkflowExecution, workflow_id, with_for_update=True)
            if workflow is None or workflow.owner_user_id != owner_id:
                return
            scope = dict(workflow.source_scope or {})
            receipt = dict(scope.get("stream_budget") or {})
            if receipt.get("status") != "reserved":
                return
            measured_input, measured_output = usage.input_tokens, usage.output_tokens
            if not dispatched:
                charge = 0
            else:
                charge = (
                    measured_input if measured_input is not None else receipt["input_allowance"]
                ) + (measured_output if measured_output is not None else receipt["output_limit"])
            owns_reservation = user is not None and user.model_stream_reservation_id == workflow_id
            if owns_reservation:
                _debit(user, receipt["previous_tokens"] + charge, _now())
                user.model_stream_reservation_id = None
                user.model_stream_reserved_until = None
            receipt.update(
                status="settled",
                basis=(
                    basis_override
                    if basis_override in {"no_dispatch", "estimated_allowance", "measured", "partially_measured"}
                    else (
                        "no_dispatch" if not dispatched
                        else "estimated_allowance" if not owns_reservation
                        else "measured" if measured_input is not None and measured_output is not None
                        else "partially_measured" if measured_input is not None or measured_output is not None
                        else "estimated_allowance"
                    )
                ),
                measured_input_tokens=measured_input,
                measured_output_tokens=measured_output,
                accounting_tokens=charge if owns_reservation else receipt["estimated_tokens"],
            )
            scope["stream_budget"] = receipt
            workflow.source_scope = scope
            workflow.stream_usage_receipt_id = workflow_id
            workflow.stream_dispatch_state = dispatch_state or (
                "rejected_before_dispatch" if not dispatched else "dispatched"
            )
            workflow.stream_settlement_status = (
                "zero_dispatch" if not dispatched else
                "measured" if measured_input is not None and measured_output is not None
                else "partial" if measured_input is not None or measured_output is not None
                else "pending_reconciliation"
            )
    except SQLAlchemyError:
        raise ProviderError("account_model_budget_unavailable", "AI usage could not be reconciled.") from None


@contextmanager
def account_generation(owner_user_id: int):
    """Serialize usage for an account across requests and backend processes."""
    try:
        with SessionLocal() as session:
            user = session.get(User, owner_user_id, with_for_update=True)
            _admit_account(user, _now())

            def record(usage: UsageMetadata, *, unmetered_output: int = 0) -> None:
                if usage.input_tokens is None or (
                    usage.output_tokens is None and unmetered_output <= 0
                ):
                    # Missing input usage is not safe to interpret as zero. Fail conservatively
                    # by consuming the remaining allowance and reporting an unknown meter.
                    tokens = ACCOUNT_MODEL_TOKEN_LIMIT
                else:
                    tokens = usage.input_tokens + (
                        usage.output_tokens if usage.output_tokens is not None else unmetered_output
                    )
                user.model_tokens_used = min(ACCOUNT_MODEL_TOKEN_LIMIT, user.model_tokens_used + tokens)
                if user.model_tokens_used == ACCOUNT_MODEL_TOKEN_LIMIT:
                    user.model_cooldown_until = _now() + ACCOUNT_MODEL_COOLDOWN

            try:
                yield record
            finally:
                session.commit()
    except SQLAlchemyError:
        raise ProviderError(
            "account_model_budget_unavailable",
            "AI usage could not be verified. Try again shortly.",
        ) from None
