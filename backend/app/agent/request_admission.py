"""Owned HTTP admission/resume for the PostgreSQL request graph.

PostgreSQL advisory locks are held on a dedicated connection for one conversation
invocation. Process death releases the lock, unlike a time-only processing lease.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import hashlib
import re
import time
from uuid import uuid4

from fastapi import HTTPException
from langgraph.types import Command
from sqlalchemy import func, text

from app.agent.contracts import AgentOutcome, UsageMetadata
from app.agent.langgraph_orchestrator import build_request_orchestration_graph, workflow_checkpoint_config
from app.agent.request_workflow import (
    ExecutionReconciliationRequired,
    RequestWorkflowServices,
    RequestWorkflowState,
    validate_request_state,
)
from app.models import Conversation, ConversationMessage, DatasetFile, WorkflowExecution, WorkflowTask
from app.agent.workflow_deadline import active_deadline


REQUEST_WORKFLOW_DEADLINE_SECONDS = 1200


def _db_now(session):
    value = session.execute(text("SELECT clock_timestamp()")).scalar_one()
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _deadline(session, workflow):
    scope = dict(workflow.source_scope or {})
    encoded = scope.get("workflow_deadline_utc")
    if encoded is None:
        # Old checkpoints retain their original admission time. Never grant a new
        # full budget merely because this release first observes the workflow.
        started = workflow.started_at.replace(tzinfo=timezone.utc) if workflow.started_at.tzinfo is None else workflow.started_at.astimezone(timezone.utc)
        value = started + timedelta(seconds=REQUEST_WORKFLOW_DEADLINE_SECONDS)
        scope["workflow_deadline_utc"] = value.isoformat()
        workflow.source_scope = scope
        session.commit()
        return value
    value = datetime.fromisoformat(encoded)
    if value.tzinfo is None:
        raise ValueError("The persisted workflow deadline has no timezone.")
    return value.astimezone(timezone.utc)


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def record_client_disconnect(sessions, owner_id, conversation_id, request_id):
    """Record transport loss without interrupting a possibly writing worker."""
    key = hashlib.sha256(request_id.encode()).hexdigest()
    with sessions() as session:
        workflows = session.query(WorkflowExecution).filter_by(
            owner_user_id=owner_id, conversation_id=conversation_id).order_by(
            WorkflowExecution.created_at.desc()).all()
        for workflow in workflows:
            scope = dict(workflow.source_scope or {})
            if key not in scope.get("submissions", {}):
                continue
            locked = session.query(WorkflowExecution).filter_by(id=workflow.id).with_for_update().one()
            scope = dict(locked.source_scope or {})
            if key not in scope.get("submissions", {}):
                return
            if not scope.get("client_disconnect"):
                scope["client_disconnect"] = {
                    "requested_at_utc": _db_now(session).isoformat(),
                    "state": "operation_completed_after_disconnect" if locked.status in {
                        "completed", "partial", "failed", "cancelled"} else "cancellation_requested",
                }
                locked.source_scope = scope
                session.commit()
            return


@contextmanager
def invocation_lock(sessions, owner_id, conversation_id):
    engine = sessions.kw["bind"]
    if engine.dialect.name != "postgresql":
        raise HTTPException(503, "Durable request orchestration requires PostgreSQL.")
    identity = int.from_bytes(hashlib.sha256(f"request:{owner_id}:{conversation_id}".encode()).digest()[:8], "big") & ((1 << 63) - 1)
    with engine.connect() as connection:
        acquired = connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": identity}).scalar()
        connection.commit()
        if not acquired:
            raise HTTPException(409, "This conversation already has an active workflow invocation.")
        try:
            yield
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": identity})
            connection.commit()


def _owned(session, conversation_id, owner):
    from app.authorization import require_dataset_access, require_project_access
    conversation = session.query(Conversation).filter_by(id=conversation_id, owner_user_id=owner.id, history_class="normal").with_for_update().one_or_none()
    if conversation is None:
        raise HTTPException(404, "Conversation not found.")
    if conversation.project_id:
        require_project_access(session, conversation.project_id, owner)
    if conversation.dataset_id:
        require_dataset_access(session, conversation.dataset_id, owner)
    return conversation


def _response(session, conversation, workflow, submission):
    from app.agent.api import _chat_turn_response
    user = session.get(ConversationMessage, submission["user_message_id"])
    assistant = session.query(ConversationMessage).filter_by(conversation_id=conversation.id, sequence=submission.get("assistant_sequence"), role="assistant").one_or_none()
    if user is None or assistant is None:
        raise HTTPException(409, "The admitted request is awaiting recovery.")
    return _chat_turn_response(conversation, user, assistant, workflow.id, assistant.metadata_json)


def _services(sessions, workflow_id, owner, saver, disconnected=None):
    from app.agent.api import _workflow_tool_scheduler
    with sessions() as session:
        workflow = session.get(WorkflowExecution, workflow_id)
        scope = workflow.source_scope
        context = {"workflow_id": workflow.id, "conversation_id": workflow.conversation_id,
            "owner_user_id": owner.id, "dataset_id": workflow.dataset_id,
            "file_id": scope.get("file_id"), "project_id": scope.get("project_id"),
            "user_message": workflow.objective, "history_class": "normal",
            "dashboard_context": scope.get("dashboard_context")}
    return RequestWorkflowServices(session_factory=sessions, context=context, owner=owner,
        scheduler=_workflow_tool_scheduler(workflow_id, owner.id, context), checkpointer=saver,
        disconnected=disconnected)


def _finish(sessions, owner, workflow_id, key, services, state, *, force_recovery=False, disconnected=None):
    from app.agent.api import public_outcome_metadata
    kind = None
    if state.get("error_code") == "workflow_deadline_exceeded":
        outcome = AgentOutcome("failed", "The workflow deadline expired.", (), (), (), UsageMetadata(), "workflow_deadline_exceeded")
    elif force_recovery:
        outcome = AgentOutcome("blocked", "The operation has a durable result checkpoint and can be recovered.", (), (), (), UsageMetadata(), "workflow_recovery_required")
        kind = "recovery"
    elif state.get("response_reference"):
        outcome = services.outcome(state["response_reference"])
    elif state.get("approval_reference"):
        outcome = services.outcome(state["approval_reference"])
        kind = "approval"
    elif state.get("stage") == "waiting_for_clarification":
        turn = services.artifact(state["plan_reference"])["turn"]
        questions = turn["clarification_questions"]
        outcome = AgentOutcome("blocked", " ".join(questions), (),
            ({"type": "pending_clarification", "status": "pending", "workflow_id": workflow_id, "questions": questions},), (), UsageMetadata())
        kind = "clarification"
    else:
        # A test-only static boundary or actual execution interrupted before
        # final response persistence. The same submission is finalized on recovery.
        outcome = AgentOutcome("blocked", "The workflow has a durable checkpoint and can be recovered.", (), (), (), UsageMetadata(), "workflow_recovery_required")
        kind = "recovery"
    metadata = public_outcome_metadata(outcome)
    status = state.get("execution_status", "failed")
    if kind:
        status = "blocked" if kind != "recovery" else "running"
        metadata["execution_status"] = "blocked"
    with sessions() as session:
        workflow_scope = session.query(WorkflowExecution).filter_by(id=workflow_id, owner_user_id=owner.id).one_or_none()
        scope = dict(workflow_scope.source_scope or {}) if workflow_scope is not None else {}
    metadata["request_orchestration"] = {"workflow_id": workflow_id, "route": state.get("category"),
        "stage": "waiting_for_" + kind if kind else state["stage"], "durable": True}
    metadata["request_orchestration"]["runtime_timing_ms"] = dict(scope.get("runtime_timing_ms") or {})
    if state.get("runtime_timing_ms"):
        metadata["request_orchestration"]["graph_stage_timing_ms"] = dict(state["runtime_timing_ms"])
    with sessions() as session:
        workflow = session.query(WorkflowExecution).filter_by(id=workflow_id, owner_user_id=owner.id).with_for_update().one()
        deadline = _deadline(session, workflow)
        if _db_now(session) >= deadline:
            outcome = AgentOutcome("failed", "The workflow deadline expired before its response could be persisted.", (), (), (), UsageMetadata(), "workflow_deadline_exceeded")
            metadata = public_outcome_metadata(outcome)
            metadata["request_orchestration"] = {"workflow_id": workflow_id, "route": state.get("category"), "stage": "deadline_expired", "durable": True}
            status = "failed"
            kind = None
        elif (disconnected is not None and disconnected.is_set()) or (
            (workflow.source_scope or {}).get("client_disconnect", {}).get("state") == "cancellation_requested"
        ):
            outcome = AgentOutcome("cancelled", "The client disconnected. Completed operations are retained for recovery.",
                (), (), (), UsageMetadata(), "client_disconnected")
            metadata = public_outcome_metadata(outcome)
            metadata["request_orchestration"] = {"workflow_id": workflow_id, "route": state.get("category"),
                "stage": "client_disconnected", "durable": True}
            status = "cancelled"
            kind = None
        conversation = _owned(session, workflow.conversation_id, owner)
        scope = dict(workflow.source_scope)
        submissions = dict(scope["submissions"])
        submission = dict(submissions[key])
        assistant = session.query(ConversationMessage).filter_by(conversation_id=conversation.id, sequence=submission.get("assistant_sequence"), role="assistant").one_or_none()
        if assistant is None:
            sequence = (session.query(func.max(ConversationMessage.sequence)).filter_by(conversation_id=conversation.id).scalar() or 0) + 1
            assistant = ConversationMessage(conversation_id=conversation.id, sequence=sequence, role="assistant", content=outcome.assistant_text, metadata_json=metadata)
            session.add(assistant)
            submission["assistant_sequence"] = sequence
        else:
            assistant.content = outcome.assistant_text
            assistant.metadata_json = metadata
        submissions[key] = submission
        scope.update({"submissions": submissions, "waiting_for": kind})
        if disconnected is not None and disconnected.is_set():
            completed_engine = session.query(WorkflowTask.id).filter_by(
                workflow_id=workflow_id, agent="deterministic_bi_engine", status="completed").first() is not None
            completed_response = session.query(WorkflowTask.id).filter_by(
                workflow_id=workflow_id, task_key=f"request:response:{state.get('planning_round', 0)}:final",
                status="completed").first() is not None
            scope["client_disconnect"] = {"requested_at_utc": _db_now(session).isoformat(),
                "state": "operation_reconciled",
                "operation_outcome": "completed_after_disconnect" if completed_engine or completed_response
                    else "interrupted_before_completion"}
        workflow.source_scope = scope
        workflow.status = status
        workflow.error_code = outcome.error_code or state.get("error_code")
        workflow.final_response = outcome.assistant_text
        workflow.completed_at = now() if kind is None else None
        conversation.status = "Active"
        conversation.processing_token = None
        conversation.processing_started_at = None
        conversation.updated_at = now()
        session.flush()
        if status in {"completed", "partial"} and _db_now(session) >= deadline:
            expired = AgentOutcome("failed", "The workflow deadline expired before its response could be persisted.", (), (), (), UsageMetadata(), "workflow_deadline_exceeded")
            assistant.content = expired.assistant_text
            assistant.metadata_json = {**public_outcome_metadata(expired),
                "request_orchestration": {"workflow_id": workflow_id, "route": state.get("category"), "stage": "deadline_expired", "durable": True}}
            workflow.status = "failed"
            workflow.error_code = expired.error_code
            workflow.final_response = expired.assistant_text
            workflow.completed_at = now()
            scope["waiting_for"] = None
            workflow.source_scope = scope
            session.flush()
        result = _response(session, conversation, workflow, submission)
        session.commit()
        return result


def _invoke(sessions, owner, workflow_id, key, saver, *, initial=None, continuation=None, disconnected=None):
    invocation_started = time.perf_counter()
    with sessions() as session:
        workflow = session.get(WorkflowExecution, workflow_id)
        deadline = _deadline(session, workflow)
        remaining = (deadline - _db_now(session)).total_seconds()
        sampled_at = time.perf_counter()
    if remaining <= 0:
        return _finish(sessions, owner, workflow_id, key, None,
            {"stage": "failed", "execution_status": "failed", "error_code": "workflow_deadline_exceeded"})
    services = _services(sessions, workflow_id, owner, saver, disconnected)
    graph = build_request_orchestration_graph(services=services, checkpointer=saver)
    config = {**workflow_checkpoint_config(workflow_id), "recursion_limit": 40}
    snapshot = graph.get_state(config)
    if snapshot.values:
        try:
            restored = validate_request_state(snapshot.values)
            services.authorize(restored)
        except (ValueError, TypeError, PermissionError):
            raise HTTPException(409, "The restored checkpoint is invalid or no longer authorized. Reconciliation is required.") from None
        if restored["workflow_id"] != workflow_id:
            raise HTTPException(409, "The checkpoint identity does not match the workflow.")
        if continuation is None and snapshot.next in {("await_clarification",), ("await_approval",)}:
            with sessions() as session:
                workflow = session.get(WorkflowExecution, workflow_id)
                admitted = (workflow.source_scope or {}).get("submissions", {}).get(key, {})
                saved_continuation = admitted.get("continuation")
            if saved_continuation:
                if "decision" in saved_continuation or saved_continuation.get("message_id") not in restored["clarification_message_ids"]:
                    continuation = saved_continuation
    elif initial is None:
        with sessions() as session:
            workflow = session.get(WorkflowExecution, workflow_id)
            if session.query(WorkflowTask.id).filter_by(workflow_id=workflow_id).first() is not None:
                raise HTTPException(409, "Execution records exist without a request checkpoint. Reconciliation is required.")
            scope = workflow.source_scope
            # No task reservation exists, so execution has provably not begun.
            # Reconstruct admission from its immutable owned message/reference.
            initial = RequestWorkflowState(workflow_id=workflow_id, owner_id=owner.id,
                conversation_id=workflow.conversation_id, user_message_id=scope["user_message_id"],
                dataset_id=workflow.dataset_id, file_id=scope.get("file_id")).model_dump(mode="json")
    if snapshot.values and not snapshot.next:
        state = snapshot.values
    else:
        try:
            with active_deadline(remaining - (time.perf_counter() - sampled_at)):
                if continuation is not None:
                    state = graph.invoke(Command(resume=continuation), config)
                elif snapshot.values and any(task.interrupts for task in snapshot.tasks):
                    state = snapshot.values
                else:
                    state = graph.invoke(initial if not snapshot.values else None, config)
        except ExecutionReconciliationRequired as error:
            state = {
                "stage": "blocked",
                "execution_status": "blocked",
                "error_code": "execution_reconciliation_required",
                "error": str(error),
            }
    after = graph.get_state(config)
    invocation_ms = round((time.perf_counter() - invocation_started) * 1000, 3)
    with sessions() as session:
        workflow = session.get(WorkflowExecution, workflow_id)
        scope = dict(workflow.source_scope or {})
        scope["runtime_timing_ms"] = {
            **dict(scope.get("runtime_timing_ms") or {}),
            "request_graph_invocation": invocation_ms,
        }
        workflow.source_scope = scope
        session.commit()
    force_recovery = bool(after.next) and state.get("stage") == "response_ready"
    return _finish(sessions, owner, workflow_id, key, services, state,
        force_recovery=force_recovery, disconnected=disconnected)


def send_durable_message(conversation_id, payload, owner, sessions, saver, disconnected=None):
    from app.agent.api import _fingerprint_json
    content = payload.content.strip()
    if not content:
        raise HTTPException(422, "Message content cannot be blank.")
    request_id = payload.request_id or uuid4().hex
    key = hashlib.sha256(request_id.encode()).hexdigest()
    fingerprint = _fingerprint_json(payload.model_dump(exclude={"request_id"}))
    with invocation_lock(sessions, owner.id, conversation_id):
        with sessions() as session:
            conversation = _owned(session, conversation_id, owner)
            workflows = session.query(WorkflowExecution).filter_by(conversation_id=conversation_id, owner_user_id=owner.id).order_by(WorkflowExecution.created_at.desc()).all()
            for previous in workflows:
                scope = previous.source_scope or {}
                if scope.get("request_graph_version") != 1:
                    continue
                submission = scope.get("submissions", {}).get(key)
                if submission:
                    if submission["fingerprint"] != fingerprint:
                        raise HTTPException(409, "This request ID was already used for a different message.")
                    if submission.get("assistant_sequence") is not None:
                        assistant = session.query(ConversationMessage).filter_by(
                            conversation_id=conversation.id,
                            sequence=submission["assistant_sequence"],
                            role="assistant",
                        ).one_or_none()
                        if assistant is not None:
                            return _response(session, conversation, previous, submission)
                    session.close()
                    return _invoke(sessions, owner, previous.id, key, saver, disconnected=disconnected)
            pending = next((w for w in workflows if (w.source_scope or {}).get("request_graph_version") == 1 and (w.source_scope or {}).get("waiting_for") in {"clarification", "approval"}), None)
            explicit = getattr(payload, "resume_workflow_id", None)
            if explicit and (pending is None or explicit != pending.id):
                raise HTTPException(409, "The requested workflow is not waiting for this conversation.")
            continuation = None
            if pending is not None:
                scope = dict(pending.source_scope)
                if scope["waiting_for"] == "approval":
                    services = _services(sessions, pending.id, owner, saver)
                    graph = build_request_orchestration_graph(services=services, checkpointer=saver)
                    snapshot = graph.get_state(workflow_checkpoint_config(pending.id))
                    state = validate_request_state(snapshot.values)
                    services.authorize(state)
                    approval = services.outcome(state["approval_reference"])
                    plan = next(r["data"] for r in approval.structured_results if r.get("tool") == "cleaning_plan")
                    confirmation = re.fullmatch(r"confirm cleaning plan\s+(\d+)\s+([a-f0-9]{64})[.!?]?", content, re.IGNORECASE)
                    decision = getattr(payload, "approval_decision", None)
                    supplied_fingerprint = getattr(payload, "plan_fingerprint", None)
                    if confirmation:
                        if int(confirmation.group(1)) != plan["id"]:
                            raise HTTPException(409, "The cleaning plan does not match this workflow.")
                        decision, supplied_fingerprint = "approve", confirmation.group(2)
                    if decision not in {"approve", "reject"} or supplied_fingerprint != plan["plan_fingerprint"]:
                        raise HTTPException(409, "Approval requires the exact waiting plan fingerprint and a decision.")
                    continuation = {"decision": decision, "plan_fingerprint": supplied_fingerprint}
                workflow = pending
                initial = None
            else:
                if any(
                    (w.source_scope or {}).get("request_graph_version") == 1
                    and (
                        w.status == "running"
                        or (w.source_scope or {}).get("waiting_for") == "recovery"
                        or not (w.source_scope or {}).get("submissions", {}).get((w.source_scope or {}).get("active_submission"), {}).get("assistant_sequence")
                    )
                    for w in workflows
                ):
                    raise HTTPException(409, "Recover the existing running workflow before submitting another request.")
                workflow_id = hashlib.sha256(f"{owner.id}:{conversation_id}:{request_id}".encode()).hexdigest()[:32]
                files = session.query(DatasetFile.id).filter_by(dataset_id=conversation.dataset_id, status="Ready").limit(2).all() if conversation.dataset_id else []
                file_id = files[0][0] if len(files) == 1 else None
                explicit_file = re.search(r"\bfile\s+(\d+)\b", content, re.IGNORECASE)
                if explicit_file and conversation.dataset_id:
                    requested_file = session.query(DatasetFile.id).filter_by(id=int(explicit_file.group(1)), dataset_id=conversation.dataset_id, status="Ready").one_or_none()
                    if requested_file is None:
                        raise HTTPException(404, "Selected ready file not found in this dataset.")
                    file_id = requested_file[0]
                scope = {"project_id": conversation.project_id, "dataset_id": conversation.dataset_id,
                    "file_id": file_id, "dashboard_context": payload.dashboard_context,
                    "request_graph_version": 1, "submissions": {},
                    "workflow_deadline_utc": (_db_now(session) + timedelta(seconds=REQUEST_WORKFLOW_DEADLINE_SECONDS)).isoformat()}
                workflow = WorkflowExecution(id=workflow_id, owner_user_id=owner.id, conversation_id=conversation_id,
                    dataset_id=conversation.dataset_id, idempotency_key=request_id, objective=content, status="running", source_scope=dict(scope), started_at=now())
                session.add(workflow)
                initial = True
            submissions = dict(scope["submissions"])
            if len(submissions) >= 10:
                raise HTTPException(409, "This workflow reached its continuation limit.")
            sequence = (session.query(func.max(ConversationMessage.sequence)).filter_by(conversation_id=conversation_id).scalar() or 0) + 1
            message = ConversationMessage(conversation_id=conversation_id, sequence=sequence, role="user", content=content)
            session.add(message)
            session.flush()
            if not initial and continuation is None:
                continuation = {"message_id": message.id}
            submissions[key] = {"fingerprint": fingerprint, "user_message_id": message.id,
                                **({"continuation": continuation} if continuation is not None else {})}
            scope = {**scope, "submissions": submissions, "active_submission": key,
                     **({"user_message_id": message.id} if initial else {})}
            workflow.source_scope = scope
            workflow.status = "running"
            conversation.status = "Processing"
            conversation.processing_token = key[:32]
            conversation.processing_started_at = now()
            if conversation.title == "New conversation":
                conversation.title = content[:160]
            if initial:
                initial = RequestWorkflowState(workflow_id=workflow.id, conversation_id=conversation_id,
                    owner_id=owner.id, user_message_id=message.id, dataset_id=conversation.dataset_id, file_id=scope.get("file_id")).model_dump(mode="json")
            workflow_id = workflow.id
            session.commit()
        return _invoke(sessions, owner, workflow_id, key, saver, initial=initial,
            continuation=continuation, disconnected=disconnected)


def recover_durable_workflow(workflow_id, owner, sessions, saver):
    with sessions() as session:
        workflow = session.query(WorkflowExecution).filter_by(id=workflow_id, owner_user_id=owner.id).one_or_none()
        if workflow is None:
            raise HTTPException(404, "Workflow not found.")
        conversation_id = workflow.conversation_id
        _owned(session, conversation_id, owner)
    with invocation_lock(sessions, owner.id, conversation_id):
        with sessions() as session:
            workflow = session.get(WorkflowExecution, workflow_id)
            scope = workflow.source_scope or {}
            if scope.get("request_graph_version") != 1:
                raise HTTPException(409, "This workflow does not use request-level checkpoints.")
            key = scope["active_submission"]
        return _invoke(sessions, owner, workflow_id, key, saver)
