from __future__ import annotations

import hashlib
import json
import logging
import re
import asyncio
from threading import Event
from contextlib import ExitStack
from collections.abc import AsyncGenerator, Callable
from dataclasses import replace
from typing import Annotated, Literal
from datetime import datetime, timedelta, timezone
from time import perf_counter
from typing import Any
from uuid import uuid4

from anyio import CancelScope, create_task_group, fail_after
from anyio import to_thread
from anyio.lowlevel import checkpoint
from fastapi import APIRouter, HTTPException, Path, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, ValidationError
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, object_session

from app.agent.config import (
    MAX_HISTORY_MESSAGES,
    MAX_USER_MESSAGE_CHARS,
    get_agent_settings,
    get_everyday_chat_settings,
)
from app.agent.everyday_chat import (
    execute_everyday_chat,
    is_everyday_chat_request,
)
from app.agent.langgraph_orchestrator import (
    build_request_orchestration_graph,
)
from app.agent.slim_orchestrator import tool_operation_identity
from app.agent.checkpointer import get_initialized_postgres_checkpoint_saver
from app.agent.data_cleaning import clean_chat_dataset, cleaning_file_lineage
from app.agent.automatic_dashboard import automatic_chat_dashboard
from app.agent.automatic_dashboard import is_dashboard_generation_request
from app.agent.dashboard_quota import (
    DashboardQuotaExceeded,
    DashboardQuotaUnavailable,
    finish_dashboard_generation,
    reserve_dashboard_generation,
)
from app.agent.contracts import (
    AgentOutcome,
    AssistantStreamEventEmitter,
    CapabilityStatus,
    ModelRequest,
    ProviderMessage,
    ProviderError,
    ToolResult,
    UsageMetadata,
)
from app.agent.providers import OllamaProvider, create_provider
from app.agent.model_lifecycle import process_model_lifecycle, wait_for_owned_worker
from app.agent.account_budget import (
    bound_stream_db_waits,
    reserve_stream_generation,
    settle_stream_generation,
)
from app.agent.model_router import AgentModelRouter
from app.agent.model_registry import REGISTRY
from app.agent.preparation import SpecialistPreparationArtifact
from app.agent.specialist_agents import (
    SpecialistAgentError,
    SpecialistHandoff,
    build_specialist_handoff,
    run_analytics_decision,
    run_data_intelligence,
    run_presentation,
    verified_schema_summary,
)
from app.agent.runtime import (
    execute_agent_request,
    public_outcome_metadata,
    resume_interrupted_specialist_graph,
)
from app.agent.tools import ToolRegistry
from app.auth import AuthenticatedUser, Principal
from app.authorization import (
    require_dataset_access as _require_dataset_access,
    require_project_access as _require_project_access,
)
from app.database import SessionLocal
from app.provenance import canonical_sha256, validate_provenance
from app.models import (
    Dashboard,
    Conversation,
    ConversationMessage,
    Dataset,
    DatasetFile,
    EDAAnalysis,
    PreprocessingExecution,
    Project,
    WorkflowExecution,
    WorkflowTask,
    WorkflowTaskDependency,
)
from app.workflow_execution import (
    MAX_ANALYTICS_SPECIALIST_INPUT_BYTES,
    MAX_WORKFLOW_TASKS,
    WorkflowPlanError,
    WorkflowTaskExecutionError,
    persist_trace_plan,
    persist_workflow_task,
    recover_persisted_workflow,
    run_persisted_workflow,
)


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/chat", tags=["chat"])
PROCESSING_LEASE_SECONDS = 2_460
MAX_MESSAGES_PER_CONVERSATION = 25
MAX_PERSISTED_MESSAGE_BYTES = 256 * 1024
MAX_RECOVERY_AGE_SECONDS = PROCESSING_LEASE_SECONDS
MAX_ANALYTICS_PLAN_OPERATIONS = 5
MAX_ANALYTICS_PLAN_DEPTH = 4
MAX_ANALYTICS_PLAN_BYTES = 32 * 1024

_FIRST_TURN_REPLIES = {
    **dict.fromkeys(("hi", "hello", "hey", "hi there", "hello there"), "Hi! How can I help?"),
    **{greeting: f"{greeting.capitalize()}! How can I help?"
       for greeting in ("good morning", "good afternoon", "good evening")},
    "how are you": "I'm ready to help. What would you like to work on?",
    "hola": "¡Hola! ¿En qué puedo ayudarte?",
    "buenos días": "¡Buenos días! ¿En qué puedo ayudarte?",
    "namaste": "Namaste! How can I help?",
    "नमस्ते": "नमस्ते! मैं आपकी कैसे मदद कर सकता हूँ?",
}

_DATASET_READY_GREETING = re.compile(
    r"hello[,.!?]?\s+insightos[,.!?]?\s+"
    r"i(?:['’]m| am)\s+ready\s+to\s+analyze\s+my\s+student\s+dataset\s+today",
    re.IGNORECASE,
)


def _first_turn_reply(content: str) -> str | None:
    # Match the full message. Punctuation and spacing can vary, but added words
    # may be a data request or a question that belongs with the normal assistant.
    if len(content) > 96:
        return None
    text = " ".join(content.casefold().split()).strip("¡¿").rstrip("!?.").rstrip()
    if _DATASET_READY_GREETING.fullmatch(text):
        return "Hi! How can I help?"
    if len(content) > 64:
        return None
    return _FIRST_TURN_REPLIES.get(text)


def _fingerprint_json(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _persisted_specialist_result(
    *,
    stage: str,
    operation: str,
    source_fingerprint: str,
    dataset_id: int | None,
    file_id: int | None,
    dependency_task_ids: list[str],
    output: Any,
    model_name: str,
    parameters: dict[str, Any],
    verified_schema: dict[str, Any] | None = None,
    actual_operations: list[dict[str, Any]] | None = None,
    warnings: list[str] | None = None,
    artifact_references: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _handoff, envelope, reference = build_specialist_handoff(
        stage=stage,
        operation=operation,
        source_fingerprint=source_fingerprint,
        dataset_id=dataset_id,
        file_id=file_id,
        dependency_task_ids=dependency_task_ids,
        output=output,
        model_name=model_name,
        parameters=parameters,
        verified_schema=verified_schema,
        actual_operations=actual_operations,
        warnings=warnings,
        artifact_references=artifact_references,
    )
    return {
        "status": "succeeded",
        "summary": f"{stage} completed with a validated handoff.",
        "data": envelope,
        "warnings": [],
        "references": [reference],
        "limitations": [],
        "error_code": None,
        "label": stage,
    }


def _mark_workflow_failure(
    workflow_id: str,
    owner_user_id: int,
    error_code: str,
) -> None:
    try:
        with SessionLocal() as session:
            workflow = (
                session.query(WorkflowExecution)
                .filter(
                    WorkflowExecution.id == workflow_id,
                    WorkflowExecution.owner_user_id == owner_user_id,
                )
                .one_or_none()
            )
            if workflow is not None:
                workflow.status = "failed"
                workflow.error_code = error_code
                workflow.completed_at = _utcnow()
                session.commit()
    except SQLAlchemyError as error:
        logger.error(
            "Workflow failure state could not be saved for %s (%s)",
            workflow_id,
            type(error).__name__,
        )


def _dataset_state_identity(
    session: SessionLocal,
    dataset_id: int,
    owner_user_id: int,
) -> dict[str, Any] | None:
    dataset = (
        session.query(Dataset.id, Dataset.updated_at)
        .join(Project, Dataset.project_id == Project.id)
        .filter(
            Dataset.id == dataset_id,
            Project.user_id == owner_user_id,
        )
        .one_or_none()
    )
    if dataset is None:
        return None
    files = (
        session.query(
            DatasetFile.id,
            DatasetFile.checksum,
            DatasetFile.status,
            DatasetFile.normalization_status,
            DatasetFile.quality_analysis_key,
            DatasetFile.updated_at,
        )
        .filter(DatasetFile.dataset_id == dataset_id)
        .order_by(DatasetFile.id)
        .all()
    )
    return {
        "dataset_updated_at": (
            dataset.updated_at.isoformat() if dataset.updated_at is not None else None
        ),
        "files": [
            {
                "id": row.id,
                "checksum": row.checksum,
                "status": row.status,
                "normalization_status": row.normalization_status,
                "quality_analysis_key": row.quality_analysis_key,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
            for row in files
        ],
    }


def _tool_source_state_identity(
    session: SessionLocal,
    arguments: dict[str, Any],
    fallback_dataset_id: Any,
    owner_user_id: int,
) -> dict[str, Any] | None:
    sources = arguments.get("sources")
    if isinstance(sources, list):
        source_dataset_ids = [
            source.get("dataset_id")
            for source in sources
            if isinstance(source, dict)
            and isinstance(source.get("dataset_id"), int)
            and not isinstance(source.get("dataset_id"), bool)
            and source["dataset_id"] > 0
        ]
        if len(source_dataset_ids) != len(sources) or not source_dataset_ids:
            return None
        dataset_ids = set(source_dataset_ids)
        states = {}
        for dataset_id in sorted(dataset_ids):
            state = _dataset_state_identity(session, dataset_id, owner_user_id)
            if state is None:
                return None
            states[str(dataset_id)] = state
        return {"datasets": states}
    if (
        isinstance(fallback_dataset_id, int)
        and not isinstance(fallback_dataset_id, bool)
        and fallback_dataset_id > 0
    ):
        return _dataset_state_identity(session, fallback_dataset_id, owner_user_id)
    return None


def _workflow_task_input_is_current(
    session: SessionLocal,
    workflow: WorkflowExecution,
    task: WorkflowTask,
) -> bool:
    if task.dataset_id is None or not task.source_fingerprint:
        return False
    references = task.input_references
    if not isinstance(references, list):
        return False
    argument_refs = [
        item
        for item in references
        if isinstance(item, dict) and item.get("type") == "tool_arguments"
    ]
    identity_refs = [
        item
        for item in references
        if isinstance(item, dict) and item.get("type") == "input_identity"
    ]
    context_refs = [
        item
        for item in references
        if isinstance(item, dict) and item.get("type") == "input_context"
    ]
    if len(argument_refs) != 1 or len(identity_refs) != 1 or len(context_refs) != 1:
        return False
    argument_ref = argument_refs[0]
    context_ref = context_refs[0]
    arguments = argument_ref.get("arguments")
    pinned_context = context_ref.get("context")
    workflow_scope = (
        workflow.source_scope if isinstance(workflow.source_scope, dict) else {}
    )
    if (
        argument_ref.get("tool") != task.task_type
        or not isinstance(arguments, dict)
        or not isinstance(pinned_context, dict)
        or workflow_scope.get("project_id") is not None
        and pinned_context.get("project_id") != workflow_scope.get("project_id")
        or workflow_scope.get("dataset_id") is not None
        and pinned_context.get("dataset_id") != workflow_scope.get("dataset_id")
    ):
        return False
    source_identity = _tool_source_state_identity(
        session,
        arguments,
        task.dataset_id,
        workflow.owner_user_id,
    )
    if source_identity is None:
        return False
    encoded_source = json.dumps(
        source_identity,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    source_fingerprint = hashlib.sha256(encoded_source.encode("utf-8")).hexdigest()
    if source_fingerprint != task.source_fingerprint:
        return False
    dependency_tasks = (
        session.query(WorkflowTask)
        .join(
            WorkflowTaskDependency,
            WorkflowTaskDependency.depends_on_task_id == WorkflowTask.id,
        )
        .filter(WorkflowTaskDependency.task_id == task.id)
        .all()
    )
    dependency_refs = [
        item
        for item in references
        if isinstance(item, dict) and item.get("type") == "dependency_outputs"
    ]
    dependency_order_refs = [
        item
        for item in references
        if isinstance(item, dict) and item.get("type") == "dependency_order"
    ]
    if dependency_tasks:
        if dependency_order_refs:
            expected_dependency_keys = sorted(
                dependency.task_key for dependency in dependency_tasks
            )
            if (
                len(dependency_order_refs) != 1
                or dependency_refs
                or dependency_order_refs[0].get("task_ids")
                != expected_dependency_keys
                or any(dependency.status != "completed" for dependency in dependency_tasks)
            ):
                return False
        elif (
            not dependency_refs
            and task.status in {"pending", "running", "failed"}
            and task.task_type
            in {
                "generate_evidence_report",
                "generate_eda_evidence_report",
            }
        ):
            pass
        else:
            if len(dependency_refs) != 1 or any(
                dependency.status != "completed"
                or not isinstance(dependency.result_summary, dict)
                for dependency in dependency_tasks
            ):
                return False
            current_fingerprints = [
                {
                    "task_id": dependency.task_key,
                    "sha256": _fingerprint_json(dependency.result_summary),
                }
                for dependency in sorted(
                    dependency_tasks,
                    key=lambda item: item.task_key,
                )
            ]
            if dependency_refs[0].get("fingerprints") != current_fingerprints:
                return False
    elif dependency_refs or dependency_order_refs:
        return False
    identity = json.dumps(
        {
            "tool": task.task_type,
            "arguments": arguments,
            "project_id": pinned_context.get("project_id"),
            "dataset_id": pinned_context.get("dataset_id"),
            "source_identity": source_identity,
        },
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest() == identity_refs[0].get(
        "sha256"
    )


def get_verified_analytics_workflow_result(
    session: SessionLocal,
    owner: Principal,
    workflow_id: str,
    task_key: str,
) -> dict[str, Any]:
    workflow = (
        session.query(WorkflowExecution)
        .filter(
            WorkflowExecution.id == workflow_id,
            WorkflowExecution.owner_user_id == owner.id,
        )
        .one_or_none()
    )
    if workflow is None:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    if workflow.conversation_id is not None:
        conversation = session.get(Conversation, workflow.conversation_id)
        if conversation is None or conversation.owner_user_id != owner.id or conversation.history_class != "normal":
            raise HTTPException(status_code=404, detail="Workflow not found.")
        if conversation.project_id is not None:
            _require_project_access(session, conversation.project_id, owner)
        if conversation.dataset_id is not None:
            _require_dataset_access(session, conversation.dataset_id, owner)
    if workflow.dataset_id is not None:
        _require_dataset_access(session, workflow.dataset_id, owner)

    task = (
        session.query(WorkflowTask)
        .filter(
            WorkflowTask.workflow_id == workflow.id,
            WorkflowTask.task_key == task_key,
        )
        .one_or_none()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Workflow task not found.")
    if task.task_type not in {
        "generate_evidence_report",
        "generate_eda_evidence_report",
    }:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "analytics_output_unsupported",
                "message": "This workflow operation does not produce a dashboard report.",
            },
        )
    if (
        task.status != "completed"
        or not isinstance(task.result_summary, dict)
        or task.result_summary.get("status") != "succeeded"
        or not isinstance(task.result_summary.get("data"), dict)
    ):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "analytics_output_unavailable",
                "message": "Only completed successful report operations can be delivered.",
            },
        )
    if not _workflow_task_input_is_current(session, workflow, task):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "analytics_output_stale",
                "message": "The report source or workflow inputs are no longer current.",
            },
        )

    argument_refs = [
        item
        for item in task.input_references
        if isinstance(item, dict)
        and item.get("type") == "tool_arguments"
        and item.get("tool") == task.task_type
        and isinstance(item.get("arguments"), dict)
    ]
    if len(argument_refs) != 1:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "analytics_output_invalid",
                "message": "The persisted report inputs are missing or ambiguous.",
            },
        )
    arguments = argument_refs[0]["arguments"]
    report = task.result_summary["data"]
    try:
        provenance = validate_provenance(report.get("provenance"))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "analytics_provenance_invalid",
                "message": "The persisted report provenance could not be verified.",
            },
        ) from None
    if (
        provenance["status"] not in {"completed", "partial"}
        or not isinstance(report.get("summary"), dict)
        or not isinstance(report.get("findings"), list)
        or not isinstance(report.get("charts"), list)
        or not isinstance(report.get("warnings"), list)
        or any(not isinstance(item, str) for item in report["warnings"])
    ):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "analytics_output_invalid",
                "message": "The persisted report does not satisfy its output contract.",
            },
        )

    if task.task_type == "generate_evidence_report":
        from app.main import (
            MultiDatasetReportRequest,
            _load_multi_dataset_sources,
        )

        try:
            request = MultiDatasetReportRequest.model_validate(arguments)
        except ValidationError:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "analytics_output_invalid",
                    "message": "The persisted analytics request failed validation.",
                },
            ) from None
        with ExitStack() as cleanup:
            sources = _load_multi_dataset_sources(
                session,
                request.sources,
                owner,
                cleanup,
            )
        expected_sources = [
            {
                "dataset_id": source.dataset_id,
                "file_id": source.file_id,
                "table_index": source.table_index,
                "source_fingerprint": source.checksum,
                "normalized_artifact_sha256": source.artifact_sha256,
                "alias": source.alias,
            }
            for source in sources
        ]
        inputs = provenance["inputs"]
        actual_sources = sorted(
            json.dumps(
                [
                    item.get("dataset_id"),
                    item.get("file_id"),
                    item.get("table_index"),
                    item.get("sha256"),
                ],
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            for item in inputs
            if isinstance(item, dict)
        )
        expected_provenance_sources = sorted(
            json.dumps(
                [
                    source["dataset_id"],
                    source["file_id"],
                    source["table_index"],
                    source["source_fingerprint"],
                ],
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            for source in expected_sources
        )
        if (
            actual_sources != expected_provenance_sources
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "analytics_output_stale",
                    "message": "A normalized source no longer matches the saved report.",
                },
            )
        saved_source_references = report.get("source_references")
        if saved_source_references != expected_sources:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "analytics_output_stale",
                    "message": "A normalized source no longer matches the saved report.",
                },
            )
        expected_output_sha256 = canonical_sha256(
            {
                "summary": report["summary"],
                "findings": report["findings"],
                "charts": report["charts"],
            }
        )
        operation = "multi_dataset_analytics_report"
        parameters = request.model_dump(mode="json")
    else:
        from app.main import (
            MultiDatasetSourceRequest,
            _load_multi_dataset_sources,
        )

        source_identity = (
            report.get("analysis", {}).get("source")
            if isinstance(report.get("analysis"), dict)
            else None
        )
        if not isinstance(source_identity, dict):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "analytics_output_invalid",
                    "message": "The EDA report has no source identity.",
                },
            )
        try:
            dataset_id = int(arguments["dataset_id"])
            file_id = int(arguments["file_id"])
            table_index = int(source_identity["table_index"])
            source_request = MultiDatasetSourceRequest(
                alias="source",
                dataset_id=dataset_id,
                file_id=file_id,
                table_index=table_index,
            )
        except (KeyError, TypeError, ValueError, ValidationError):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "analytics_output_invalid",
                    "message": "The persisted EDA report source failed validation.",
                },
            ) from None
        with ExitStack() as cleanup:
            sources = _load_multi_dataset_sources(
                session,
                [source_request],
                owner,
                cleanup,
            )
        source = sources[0]
        inputs = provenance["inputs"]
        if (
            len(inputs) != 1
            or inputs[0].get("dataset_id") != dataset_id
            or inputs[0].get("file_id") != file_id
            or inputs[0].get("table_index") != table_index
            or inputs[0].get("source_sha256") != source.artifact_sha256
            or source_identity.get("artifact_sha256") != source.artifact_sha256
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "analytics_output_stale",
                    "message": "The normalized EDA source no longer matches the saved report.",
                },
            )
        expected_output_sha256 = canonical_sha256(
            {
                "summary": report["summary"],
                "findings": report["findings"],
                "charts": report["charts"],
            }
        )
        operation = "eda_evidence_report"
        parameters = arguments
        expected_sources = [
            {
                "dataset_id": source.dataset_id,
                "file_id": source.file_id,
                "table_index": source.table_index,
                "source_fingerprint": source.checksum,
                "normalized_artifact_sha256": source.artifact_sha256,
                "alias": source.alias,
            }
        ]

    outputs = provenance["outputs"]
    if (
        provenance["operation_type"] != operation
        or len(outputs) != 1
        or outputs[0].get("sha256") != expected_output_sha256
    ):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "analytics_output_integrity_failed",
                "message": "The stored report output does not match its provenance digest.",
            },
        )

    dependency_keys = [
        dependency.task_key
        for dependency in (
            session.query(WorkflowTask)
            .join(
                WorkflowTaskDependency,
                WorkflowTaskDependency.depends_on_task_id == WorkflowTask.id,
            )
            .filter(WorkflowTaskDependency.task_id == task.id)
            .all()
        )
    ]
    source_references = sorted(
        expected_sources,
        key=lambda item: (
            item["dataset_id"],
            item["file_id"],
            item["table_index"],
            item["alias"],
        ),
    )
    contract = AnalyticsWorkflowResultContract.model_validate(
        {
            "contract_version": 1,
            "request_id": workflow.id,
            "execution_id": workflow.id,
            "workflow_id": workflow.id,
            "task_id": task.task_key,
            "operation": task.task_type,
            "workflow_status": workflow.status,
            "task_status": task.status,
            "dependency_task_ids": dependency_keys,
            "source_references": source_references,
            "parameters": parameters,
            "result_sha256": canonical_sha256(report),
            "result": report,
            "evidence": [
                *provenance["inputs"],
                *provenance["outputs"],
            ],
            "warnings": report["warnings"],
            "provenance": provenance,
            "completed_at": (
                task.completed_at.isoformat() if task.completed_at else None
            ),
        }
    )
    return contract.model_dump(mode="json")


def _workflow_tool_scheduler(
    workflow_id: str,
    owner_user_id: int,
    context: dict[str, Any],
) -> Callable[..., tuple[str, ToolResult, str, str | None]]:
    def schedule(
        tool_name: str,
        arguments: dict[str, Any],
        execute: Callable[[], tuple[str, ToolResult, str]],
        *,
        idempotent: bool,
        max_retries: int = 0,
        depends_on: list[str] | None = None,
        agent: str = "registered_tool",
        task_key: str | None = None,
    ) -> tuple[str, ToolResult, str, str | None]:
        if task_key is not None and (
            not isinstance(task_key, str)
            or not task_key
            or len(task_key) > 80
        ):
            return (
                "",
                ToolResult(
                    status="failed",
                    summary="The scheduled task identifier is invalid.",
                    error_code="workflow_task_key_invalid",
                ),
                tool_name,
                None,
            )
        try:
            arguments_identity = json.dumps(
                arguments,
                ensure_ascii=False,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
        except (TypeError, ValueError, OverflowError):
            return (
                "",
                ToolResult(
                    status="failed",
                    summary="The tool inputs could not be safely identified.",
                    error_code="workflow_input_invalid",
                ),
                tool_name,
                None,
            )
        # Analytics recovery needs the runtime-generated preparation artifact, which
        # has its own 32 KiB bound before the validated handoff is attached.
        input_limit = (
            MAX_ANALYTICS_SPECIALIST_INPUT_BYTES
            if tool_name == "specialist_analytics_modelling" and agent == "analytics_modelling"
            else 4096
        )
        if len(arguments_identity.encode("utf-8")) > input_limit:
            return (
                "",
                ToolResult(
                    status="failed",
                    summary="The tool inputs exceed the safe recovery storage limit.",
                    error_code="workflow_input_too_large",
                ),
                tool_name,
                None,
            )
        retry_identity: str | None = None

        def with_scheduler_metadata(
            result: ToolResult,
            task: WorkflowTask | None = None,
        ) -> ToolResult:
            summary = task.result_summary if task is not None else None
            attempts = (
                task.retry_count + 1
                if task is not None
                and task.status in {"completed", "failed"}
                and isinstance(summary, dict)
                else None
            )
            retryable = result.retryable
            if retryable is None and isinstance(summary, dict):
                stored_retryable = summary.get("retryable")
                if isinstance(stored_retryable, bool):
                    retryable = stored_retryable
            return replace(
                result,
                retryable=retryable,
                scheduler_attempts=attempts,
                scheduler_max_retries=(
                    task.max_retries if task is not None else None
                ),
                scheduler_task_id=task.task_key if task is not None else None,
                scheduler_workflow_id=workflow_id,
                retry_identity=retry_identity,
            )

        dataset_id = arguments.get("dataset_id", context.get("dataset_id"))
        if dataset_id is None and isinstance(arguments.get("sources"), list):
            first_source = next(
                (
                    source
                    for source in arguments["sources"]
                    if isinstance(source, dict)
                ),
                None,
            )
            if first_source is not None:
                dataset_id = first_source.get("dataset_id")
        file_id = arguments.get("file_id")
        try:
            with SessionLocal() as session:
                workflow = (
                    session.query(WorkflowExecution)
                    .filter(
                        WorkflowExecution.id == workflow_id,
                        WorkflowExecution.owner_user_id == owner_user_id,
                    )
                    .with_for_update()
                    .one_or_none()
                )
                if workflow is None:
                    raise LookupError("Workflow not found.")
                source_identity = _tool_source_state_identity(
                    session,
                    arguments,
                    dataset_id,
                    owner_user_id,
                )
                if (
                    isinstance(source_identity, dict)
                    and isinstance(source_identity.get("source_fingerprint"), str)
                ):
                    context["source_fingerprint"] = source_identity[
                        "source_fingerprint"
                    ]
                retry_identity = tool_operation_identity(
                    tool_name,
                    arguments,
                    context,
                )
                identity = json.dumps(
                    {
                        "tool": tool_name,
                        "arguments": json.loads(arguments_identity),
                        "project_id": context.get("project_id"),
                        "dataset_id": context.get("dataset_id"),
                        "source_identity": source_identity,
                    },
                    ensure_ascii=False,
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                input_digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
                source_digest = (
                    hashlib.sha256(
                        json.dumps(
                            source_identity,
                            ensure_ascii=False,
                            allow_nan=False,
                            sort_keys=True,
                            separators=(",", ":"),
                        ).encode("utf-8")
                    ).hexdigest()
                    if source_identity is not None
                    else None
                )
                task_key = task_key or f"tool:{input_digest[:48]}"
                dependencies = depends_on or []
                plan_item = {
                    "task_id": task_key,
                    "agent": agent,
                    "operation": tool_name,
                    "depends_on": dependencies,
                    "status": "pending",
                    "dataset_id": dataset_id,
                    "file_id": file_id,
                    "source_fingerprint": source_digest,
                    "input_references": [
                        {"type": "input_identity", "sha256": input_digest},
                        {
                            "type": "tool_arguments",
                            "tool": tool_name,
                            "arguments": json.loads(arguments_identity),
                        },
                        {
                            "type": "input_context",
                            "context": {
                                "project_id": context.get("project_id"),
                                "dataset_id": context.get("dataset_id"),
                            },
                        },
                    ],
                    "output_references": [],
                    "idempotent": idempotent,
                    "max_retries": max_retries if idempotent else 0,
                }
                task = persist_workflow_task(session, workflow, plan_item)
                if (
                    task.status == "failed"
                    and task.idempotent
                    and task.retry_count < task.max_retries
                    and isinstance(task.result_summary, dict)
                    and task.result_summary.get("retryable") is True
                ):
                    task.status = "pending"
                    task.retry_count += 1
                    task.result_summary = None
                    task.output_references = []
                    task.error_code = None
                    task.completed_at = None
                session.commit()
                task_id = task.id
        except (SQLAlchemyError, WorkflowPlanError, LookupError) as error:
            logger.error(
                "Workflow task could not be persisted for %s (%s)",
                workflow_id,
                type(error).__name__,
            )
            _mark_workflow_failure(
                workflow_id,
                owner_user_id,
                "workflow_task_persistence_failed",
            )
            return (
                "",
                ToolResult(
                    status="failed",
                    summary="The tool operation could not be safely scheduled.",
                    error_code="workflow_task_persistence_failed",
                ),
                tool_name,
                None,
            )

        last_execution: list[tuple[str, ToolResult, str]] = []

        def handler(_task: WorkflowTask) -> dict[str, Any]:
            raw_output, result, label = execute()
            last_execution[:] = [(raw_output, result, label)]
            if result.status != "succeeded":
                raise WorkflowTaskExecutionError(
                    result.error_code or "task_execution_failed",
                    result.summary,
                    retryable=result.retryable,
                )
            return {
                "status": result.status,
                "summary": result.summary,
                "data": result.data,
                "warnings": list(result.warnings),
                "references": list(result.references),
                "limitations": list(result.limitations),
                "error_code": result.error_code,
                "retryable": result.retryable,
                "label": label,
            }

        def attach_analytics_task_reference(
            result: ToolResult,
            task: WorkflowTask,
        ) -> tuple[str | None, ToolResult]:
            if (
                result.status != "succeeded"
                or task.task_type
                not in {
                    "generate_evidence_report",
                    "generate_eda_evidence_report",
                }
            ):
                return None, result
            result = ToolResult(
                status=result.status,
                summary=result.summary,
                data=result.data,
                warnings=result.warnings,
                references=result.references
                + (
                    {
                        "type": "analytics_workflow_result",
                        "workflow_id": workflow_id,
                        "task_id": task.task_key,
                    },
                ),
                limitations=result.limitations,
                error_code=result.error_code,
            )
            raw_output = json.dumps(
                {
                    "status": result.status,
                    "summary": result.summary,
                    "data": result.data,
                    "warnings": list(result.warnings),
                    "references": list(result.references),
                    "limitations": list(result.limitations),
                    "error_code": result.error_code,
                },
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
            return raw_output, result

        try:
            with SessionLocal() as session:
                run_persisted_workflow(
                    session,
                    workflow_id,
                    {tool_name: handler},
                )
            with SessionLocal() as session:
                task = session.get(WorkflowTask, task_id)
                if (
                    task is None
                    or task.workflow_id != workflow_id
                ):
                    return (
                        "",
                        with_scheduler_metadata(
                            ToolResult(
                                status="failed",
                                summary="The scheduled tool operation did not complete.",
                                error_code=(
                                    task.error_code
                                    if task
                                    else "workflow_task_missing"
                                ),
                            ),
                            task,
                        ),
                        tool_name,
                        None,
                    )
                if task.status != "completed":
                    if last_execution and last_execution[-1][1].status == "failed":
                        raw_output, result, label = last_execution[-1]
                        return (
                            raw_output,
                            with_scheduler_metadata(result, task),
                            label,
                            task.task_key,
                        )
                    return (
                        "",
                        with_scheduler_metadata(
                            ToolResult(
                                status="failed",
                                summary="The scheduled tool operation did not complete.",
                                error_code=task.error_code or "workflow_task_failed",
                            ),
                            task,
                        ),
                        tool_name,
                        task.task_key,
                    )
                if last_execution:
                    raw_output, result, label = last_execution[-1]
                    task_reference_output, result = attach_analytics_task_reference(
                        result,
                        task,
                    )
                    if task_reference_output is not None:
                        raw_output = task_reference_output
                    return (
                        raw_output,
                        with_scheduler_metadata(result, task),
                        label,
                        task.task_key,
                    )
                if not isinstance(task.result_summary, dict):
                    return (
                        "",
                        with_scheduler_metadata(
                            ToolResult(
                                status="failed",
                                summary="The completed tool output could not be recovered.",
                                error_code="workflow_result_unavailable",
                            ),
                            task,
                        ),
                        tool_name,
                        task.task_key,
                    )
                stored = task.result_summary
                result = ToolResult(
                    status="succeeded",
                    summary=stored["summary"],
                    data=stored.get("data"),
                    warnings=tuple(stored.get("warnings", [])),
                    references=tuple(stored.get("references", [])),
                    limitations=tuple(stored.get("limitations", [])),
                    error_code=stored.get("error_code"),
                    retryable=(
                        stored.get("retryable")
                        if isinstance(stored.get("retryable"), bool)
                        else None
                    ),
                )
                task_reference_output, result = attach_analytics_task_reference(
                    result,
                    task,
                )
                raw_output = json.dumps(
                    {
                        "status": result.status,
                        "summary": result.summary,
                        "data": result.data,
                        "warnings": list(result.warnings),
                        "references": list(result.references),
                        "limitations": list(result.limitations),
                        "error_code": result.error_code,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                if task_reference_output is not None:
                    raw_output = task_reference_output
                return (
                    raw_output,
                    with_scheduler_metadata(result, task),
                    stored.get("label", tool_name),
                    task.task_key,
                )
        except (SQLAlchemyError, WorkflowPlanError, LookupError) as error:
            logger.error(
                "Workflow task execution failed for %s (%s)",
                workflow_id,
                type(error).__name__,
            )
            _mark_workflow_failure(
                workflow_id,
                owner_user_id,
                "workflow_task_execution_failed",
            )
            return (
                "",
                with_scheduler_metadata(
                    ToolResult(
                        status="failed",
                        summary="The scheduled tool operation could not be completed.",
                        error_code="workflow_task_execution_failed",
                    )
                ),
                tool_name,
                None,
            )

    return schedule


def _specialist_recovery_handlers(
    session: SessionLocal,
    workflow: WorkflowExecution,
    registry: ToolRegistry,
    context: dict[str, Any],
) -> dict[str, Callable[[WorkflowTask], dict[str, Any]]]:
    try:
        settings = get_agent_settings()
        if settings.provider == "none":
            return {}
        router = AgentModelRouter(
            settings=settings,
            provider=create_provider(settings),
            manage_model_lifecycle=True,
            account_owner_id=workflow.owner_user_id,
        )
    except ProviderError:
        return {}
    workflow_id = workflow.id
    conversation_id = workflow.conversation_id
    objective = workflow.objective
    stage_roles = {
        "specialist_data_intelligence": "data_intelligence",
        "specialist_analytics_modelling": "analytics_modelling",
        "specialist_insights_visualization": "insights_visualization",
    }

    def execute(task: WorkflowTask) -> dict[str, Any]:
        role = stage_roles[task.task_type]
        argument_refs = [
            item
            for item in task.input_references
            if isinstance(item, dict)
            and item.get("type") == "tool_arguments"
            and item.get("tool") == task.task_type
        ]
        if len(argument_refs) != 1 or not isinstance(
            argument_refs[0].get("arguments"), dict
        ):
            raise WorkflowTaskExecutionError(
                "specialist_input_invalid",
                "Stored specialist task inputs are missing or ambiguous.",
            )
        task_arguments = argument_refs[0]["arguments"]
        operation = task_arguments.get("requested_operation")
        requested_arguments = task_arguments.get("requested_arguments")
        source_fingerprint = task_arguments.get("source_fingerprint")
        if (
            not isinstance(operation, str)
            or not isinstance(requested_arguments, dict)
            or not isinstance(source_fingerprint, str)
        ):
            raise WorkflowTaskExecutionError(
                "specialist_input_invalid",
                "Stored specialist task inputs failed validation.",
            )
        dependencies = sorted(
            (
                session.get(WorkflowTask, edge.depends_on_task_id)
                for edge in task.dependencies
            ),
            key=lambda dependency: dependency.sequence if dependency else 0,
        )
        if any(dependency is None for dependency in dependencies):
            raise WorkflowTaskExecutionError(
                "specialist_dependency_invalid",
                "A specialist dependency is no longer available.",
            )
        dependency_tasks = [item for item in dependencies if item is not None]
        dependency_task_ids = [item.task_key for item in dependency_tasks]

        def dependency_handoff(expected_role: str) -> tuple[WorkflowTask, SpecialistHandoff]:
            matches = [
                item for item in dependency_tasks if item.agent == expected_role
            ]
            if len(matches) != 1:
                raise WorkflowTaskExecutionError(
                    "specialist_dependency_invalid",
                    "The required specialist handoff is missing or ambiguous.",
                )
            dependency = matches[0]
            result = dependency.result_summary
            data = result.get("data") if isinstance(result, dict) else None
            try:
                handoff = SpecialistHandoff.model_validate(
                    data.get("handoff") if isinstance(data, dict) else None
                )
            except (ValidationError, TypeError, ValueError):
                raise WorkflowTaskExecutionError(
                    "specialist_handoff_invalid",
                    "A specialist dependency handoff failed validation.",
                ) from None
            dependency_arguments = [
                item
                for item in dependency.input_references
                if isinstance(item, dict)
                and item.get("type") == "tool_arguments"
                and item.get("tool") == dependency.task_type
            ]
            expected_dependencies = [
                item.task_key for item in dependency_tasks
                if any(
                    edge.depends_on_task_id == item.id
                    for edge in dependency.dependencies
                )
            ]
            expected_parameters = (
                dependency_arguments[0]
                .get("arguments", {})
                .get("requested_arguments")
                if len(dependency_arguments) == 1
                and isinstance(dependency_arguments[0].get("arguments"), dict)
                else None
            )
            if (
                not handoff.verified
                or handoff.stage != expected_role
                or handoff.dataset_id != dependency.dataset_id
                or handoff.file_id != dependency.file_id
                or handoff.parameters != expected_parameters
                or handoff.dependency_task_ids != expected_dependencies
                or handoff.artifact_references
                != handoff.output.get("evidence_references")
                or expected_role == "data_intelligence"
                and not isinstance(handoff.verified_schema, dict)
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_handoff_invalid",
                    "A specialist dependency handoff is not verified.",
                )
            return dependency, handoff

        inspection_result = None
        inspection: dict[str, Any] = {}
        verified_schema = None
        actual_operations: list[dict[str, Any]] = []
        handoff_warnings: list[str] = []
        artifact_references: list[dict[str, Any]] | None = None
        if role in {"data_intelligence", "analytics_modelling"}:
            if not registry.is_engine_operation(operation):
                raise WorkflowTaskExecutionError(
                    "specialist_operation_invalid",
                    "The persisted specialist operation is not an allowed engine operation.",
                )
            inspection_result = registry.prepare_engine_inspection(
                operation,
                requested_arguments,
                context=context,
            )
            if inspection_result.status != "succeeded" or not isinstance(
                inspection_result.data, dict
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_source_unavailable",
                    "The selected-file source could not be revalidated.",
                )
            inspection = inspection_result.data
            if inspection.get("source_fingerprint") != source_fingerprint:
                raise WorkflowTaskExecutionError(
                    "specialist_source_changed",
                    "The selected-file source version changed before recovery.",
                )

        if role == "data_intelligence":
            if dependency_tasks:
                raise WorkflowTaskExecutionError(
                    "specialist_dependency_invalid",
                    "Data Intelligence cannot depend on a later workflow stage.",
                )
            material = {
                "objective": objective,
                "operation": operation,
                "arguments": requested_arguments,
                "inspection": inspection,
                "evidence_references": list(inspection_result.references),
            }
            if _fingerprint_json(material) != task_arguments.get(
                "stage_input_fingerprint"
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_source_changed",
                    "The Data Intelligence inputs no longer match their persisted fingerprint.",
                )
            try:
                verified_schema = verified_schema_summary(inspection)
            except SpecialistAgentError as error:
                raise WorkflowTaskExecutionError(error.code, error.message) from None
            session.commit()
            try:
                output, model_name = run_data_intelligence(
                    router,
                    objective=objective,
                    workflow_id=workflow_id,
                    conversation_id=conversation_id,
                    inspection=inspection,
                    operation=operation,
                    evidence_references=list(inspection_result.references),
                )
            except SpecialistAgentError as error:
                raise WorkflowTaskExecutionError(error.code, error.message) from None
        elif role == "analytics_modelling":
            data_task, data_handoff = dependency_handoff("data_intelligence")
            if (
                dependency_task_ids != [data_task.task_key]
                or data_handoff.source_fingerprint != source_fingerprint
                or data_handoff.dependency_task_ids
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_handoff_stale",
                    "The Data Intelligence handoff belongs to a different source version.",
                )
            data_output = data_handoff.output
            try:
                preparation = SpecialistPreparationArtifact.model_validate(
                    task_arguments.get("preparation")
                )
            except (TypeError, ValueError, ValidationError):
                raise WorkflowTaskExecutionError(
                    "specialist_preparation_invalid",
                    "The persisted specialist preparation artifact failed validation.",
                ) from None
            if (
                preparation.workflow_id != workflow_id
                or preparation.dataset_id != requested_arguments.get("dataset_id")
                or preparation.file_id != requested_arguments.get("file_id")
                or preparation.source_fingerprint != source_fingerprint
                or preparation.handoff_context.operation != operation
                or preparation.handoff_context.previous_stage != data_output
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_preparation_stale",
                    "The specialist preparation artifact does not match the current handoff.",
                )
            material = {
                "objective": objective,
                "operation": operation,
                "arguments": requested_arguments,
                "inspection": inspection,
                "data_intelligence": data_output,
                "preparation": preparation.model_dump(mode="json"),
            }
            if _fingerprint_json(material) != task_arguments.get(
                "stage_input_fingerprint"
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_source_changed",
                    "The Analytics inputs no longer match their persisted fingerprint.",
                )
            session.commit()
            try:
                output, model_name = run_analytics_decision(
                    router,
                    objective=objective,
                    workflow_id=workflow_id,
                    conversation_id=conversation_id,
                    inspection=inspection,
                    data_intelligence=data_output,
                    tool_name=operation,
                    arguments=requested_arguments,
                    preparation=preparation,
                )
            except SpecialistAgentError as error:
                raise WorkflowTaskExecutionError(error.code, error.message) from None
        else:
            data_task, data_handoff = dependency_handoff("data_intelligence")
            analytics_task, analytics_handoff = dependency_handoff(
                "analytics_modelling"
            )
            engine_tasks = [
                item
                for item in dependency_tasks
                if item.task_type == operation and item.agent == "registered_tool"
            ]
            if len(engine_tasks) != 1:
                raise WorkflowTaskExecutionError(
                    "specialist_dependency_invalid",
                    "The verified deterministic engine result is missing or ambiguous.",
                )
            engine_task = engine_tasks[0]
            stored_engine = engine_task.result_summary
            if (
                not isinstance(stored_engine, dict)
                or stored_engine.get("status") != "succeeded"
                or not isinstance(stored_engine.get("data"), dict)
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_dependency_invalid",
                    "The deterministic engine result is not successful.",
                )
            engine_data = {
                **stored_engine["data"],
                "agent1_model_result": data_handoff.output,
                "agent2_model_result": analytics_handoff.output,
                "agent_execution_models": {
                    "data_intelligence": (
                        data_task.result_summary.get("data", {}).get("model")
                        if isinstance(data_task.result_summary, dict)
                        else None
                    ),
                    "analytics_modelling": (
                        analytics_task.result_summary.get("data", {}).get("model")
                        if isinstance(analytics_task.result_summary, dict)
                        else None
                    ),
                },
            }
            engine_result = {
                "tool": operation,
                "status": stored_engine.get("status"),
                "summary": stored_engine.get("summary"),
                "data": engine_data,
                "warnings": stored_engine.get("warnings", []),
                "references": stored_engine.get("references", []),
                "limitations": stored_engine.get("limitations", []),
                "error_code": stored_engine.get("error_code"),
                "workflow_id": workflow_id,
            }
            if (
                dependency_task_ids
                != [
                    data_task.task_key,
                    analytics_task.task_key,
                    engine_task.task_key,
                ]
                or data_handoff.dependency_task_ids
                or analytics_handoff.dependency_task_ids
                != [data_task.task_key]
                or data_handoff.source_fingerprint != source_fingerprint
                or analytics_handoff.source_fingerprint != source_fingerprint
                or requested_arguments.get("dataset_id") != engine_data.get("dataset_id")
                or requested_arguments.get("file_id") != engine_data.get("file_id")
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_handoff_stale",
                    "The presentation inputs do not match the recorded source and artifact.",
                )
            actual_operations = [
                {
                    "operation": operation,
                    "status": engine_result["status"],
                    "execution_fingerprint": _fingerprint_json(engine_result),
                }
            ]
            handoff_warnings = [
                item for item in engine_result["warnings"] if isinstance(item, str)
            ]
            artifact_references = [
                item
                for item in engine_result["references"]
                if isinstance(item, dict)
            ]
            material = {
                "objective": objective,
                "data_intelligence": data_handoff.output,
                "engine_result": engine_result,
            }
            if _fingerprint_json(material) != task_arguments.get(
                "stage_input_fingerprint"
            ):
                raise WorkflowTaskExecutionError(
                    "specialist_handoff_stale",
                    "The presentation inputs no longer match their persisted fingerprint.",
                )
            session.commit()
            try:
                output, model_name = run_presentation(
                    router,
                    objective=objective,
                    workflow_id=workflow_id,
                    conversation_id=conversation_id,
                    data_intelligence=data_handoff.output,
                    engine_result=engine_result,
                    allowed_references=[
                        item
                        for item in engine_result["references"]
                        if isinstance(item, dict)
                    ],
                )
            except SpecialistAgentError as error:
                raise WorkflowTaskExecutionError(error.code, error.message) from None

        if output is None:
            raise WorkflowTaskExecutionError(
                "specialist_output_invalid",
                "The specialist returned no validated output.",
            )
        return _persisted_specialist_result(
            stage=role,
            operation=operation,
            source_fingerprint=source_fingerprint,
            dataset_id=task.dataset_id,
            file_id=task.file_id,
            dependency_task_ids=dependency_task_ids,
            output=output,
            model_name=model_name,
            parameters=requested_arguments,
            verified_schema=verified_schema,
            actual_operations=actual_operations,
            warnings=handoff_warnings,
            artifact_references=artifact_references,
        )

    handlers: dict[str, Callable[[WorkflowTask], dict[str, Any]]] = {}
    for task in workflow.tasks:
        if task.task_type in stage_roles and task.agent == stage_roles[task.task_type]:
            handlers[task.task_type] = execute
    return handlers


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ConversationCreateRequest(StrictRequest):
    title: StrictStr | None = Field(default=None, max_length=160)
    project_id: StrictInt | None = Field(default=None, gt=0)
    dataset_id: StrictInt | None = Field(default=None, gt=0)
    file_id: StrictInt | None = Field(default=None, gt=0)


class ConversationSourceRequest(StrictRequest):
    file_id: StrictInt = Field(gt=0)
    expected_version: StrictInt | None = Field(default=None, gt=0)


class ConversationSourceResponse(BaseModel):
    conversation_id: int
    project_id: int | None
    dataset_id: int | None
    selected_file_id: int | None
    selected_file_version: int
    status: Literal["selected", "unselected", "unavailable", "unauthorized"]


class DashboardRevisionRequest(StrictRequest):
    dashboard_id: StrictStr = Field(pattern=r"^[a-f0-9]{32}$")
    expected_revision: StrictInt = Field(ge=1)


class UserMessageRequest(StrictRequest):
    content: StrictStr = Field(min_length=1, max_length=MAX_USER_MESSAGE_CHARS)
    file_id: StrictInt | None = Field(default=None, gt=0)
    source_version: StrictInt | None = Field(default=None, gt=0)
    dashboard_context: StrictStr | None = Field(default=None, min_length=1, max_length=4000)
    dashboard_revision: DashboardRevisionRequest | None = None
    request_id: StrictStr | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    resume_workflow_id: StrictStr | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    approval_decision: Literal["approve", "reject"] | None = None
    plan_fingerprint: StrictStr | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class AnalyticsJourneyRequest(StrictRequest):
    operation: StrictStr = Field(min_length=1, max_length=96)
    parameters: dict[str, Any]


class AnalyticsResultReference(StrictRequest):
    operation_id: StrictStr = Field(
        min_length=1,
        max_length=48,
        pattern=r"^[A-Za-z][A-Za-z0-9_-]*$",
    )
    output: StrictStr = Field(min_length=1, max_length=64)


class AnalyticsPlanOperation(StrictRequest):
    operation_id: StrictStr = Field(
        min_length=1,
        max_length=48,
        pattern=r"^[A-Za-z][A-Za-z0-9_-]*$",
    )
    operation: StrictStr = Field(min_length=1, max_length=96)
    parameters: dict[str, Any]
    depends_on: list[StrictStr] = Field(default_factory=list, max_length=4)
    result_references: list[AnalyticsResultReference] = Field(
        default_factory=list,
        max_length=8,
    )


class AnalyticsPlanRequest(StrictRequest):
    operations: list[AnalyticsPlanOperation] = Field(
        min_length=1,
        max_length=MAX_ANALYTICS_PLAN_OPERATIONS,
    )


class ConversationSummaryResponse(BaseModel):
    id: int
    title: str
    status: str
    project_id: int | None
    dataset_id: int | None
    selected_file_id: int | None
    selected_file_version: int
    created_at: str
    updated_at: str


class ConversationMessageResponse(BaseModel):
    id: int
    sequence: int
    role: str
    content: str
    metadata: dict[str, Any] | None
    created_at: str


class ConversationDetailResponse(ConversationSummaryResponse):
    total_messages: int
    limit: int
    offset: int
    messages: list[ConversationMessageResponse]


class AnalyticsWorkflowResultContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal[1]
    request_id: StrictStr
    execution_id: StrictStr
    workflow_id: StrictStr
    task_id: StrictStr
    operation: Literal["generate_evidence_report", "generate_eda_evidence_report"]
    workflow_status: Literal[
        "queued", "running", "completed", "partial", "failed", "blocked", "cancelled"
    ]
    task_status: Literal[
        "pending", "running", "completed", "partial", "failed", "blocked",
        "cancelled", "skipped", "unsupported"
    ]
    dependency_task_ids: list[StrictStr]
    source_references: list[dict[str, Any]]
    parameters: dict[str, Any]
    result_sha256: StrictStr
    result: dict[str, Any]
    evidence: list[dict[str, Any]]
    warnings: list[StrictStr]
    provenance: dict[str, Any]
    completed_at: StrictStr | None


class AnalyticsPlanOperationResultContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    operation_id: StrictStr
    operation: Literal[
        "generate_evidence_report",
        "generate_eda_evidence_report",
    ]
    status: Literal[
        "pending",
        "running",
        "completed",
        "partial",
        "failed",
        "blocked",
        "cancelled",
        "unsupported",
        "stale",
        "unavailable",
    ]
    depends_on: list[StrictStr]
    result_reference: dict[str, Any] | None
    result: dict[str, Any] | None
    source_references: list[dict[str, Any]]
    provenance: dict[str, Any] | None
    warnings: list[StrictStr]
    error_code: StrictStr | None
    reason: StrictStr | None


class AnalyticsPlanLimitsContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    maximum_operations: StrictInt
    maximum_dependency_depth: StrictInt
    supports_result_handoffs: bool


class AnalyticsPlanResultContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal[1]
    plan_id: StrictStr
    workflow_id: StrictStr
    status: Literal[
        "running",
        "completed",
        "partial",
        "failed",
        "blocked",
        "cancelled",
    ]
    limits: AnalyticsPlanLimitsContract
    operations: list[AnalyticsPlanOperationResultContract]
    error_code: StrictStr | None
    completed_at: StrictStr | None


class ChatTurnResponse(BaseModel):
    conversation: ConversationSummaryResponse
    user_message: ConversationMessageResponse
    assistant_message: ConversationMessageResponse
    execution_status: str
    workflow_id: str
    tool_activities: list[dict[str, Any]]
    structured_results: list[dict[str, Any]]
    warnings: list[str]
    error_code: str | None


class ProviderStatusResponse(BaseModel):
    provider: str
    status: Literal[
        "not_configured",
        "invalid_configuration",
        "unavailable",
        "failed",
        "healthy",
    ]
    model: str | None
    message: str
    capabilities: dict[str, CapabilityStatus]
    provider_capabilities: dict[str, CapabilityStatus]
    model_identity: dict[str, str | None] | None = None
    limits: dict[str, int | None]
    runtime_version: str | None = None
    configured_models: dict[str, str] = Field(default_factory=dict)
    model_statuses: dict[str, dict[str, str | bool | None]] = Field(default_factory=dict)


def _conversation_summary(conversation: Conversation) -> dict[str, Any]:
    return {
        "id": conversation.id,
        "title": conversation.title,
        "status": conversation.status,
        "project_id": conversation.project_id,
        "dataset_id": conversation.dataset_id,
        "selected_file_id": conversation.selected_file_id,
        "selected_file_version": conversation.selected_file_version,
        "created_at": conversation.created_at.isoformat(),
        "updated_at": conversation.updated_at.isoformat(),
    }


def _pending_clarification_for_workflow(
    workflow: WorkflowExecution,
) -> dict[str, Any] | None:
    source_scope = workflow.source_scope
    pending = source_scope.get("pending_clarification") if isinstance(source_scope, dict) else None
    if (
        not isinstance(pending, dict)
        or pending.get("state") != "pending"
        or not isinstance(pending.get("questions"), list)
        or not pending["questions"]
        or len(pending["questions"]) > 8
        or any(
            not isinstance(question, str) or not question.strip()
            for question in pending["questions"]
        )
    ):
        return None
    return {
        "workflow_id": workflow.id,
        "questions": [question[:2_000] for question in pending["questions"]],
    }


def _pending_clarification_from_results(
    results: Any,
    *,
    workflow_id: str,
) -> dict[str, Any] | None:
    if not isinstance(results, (list, tuple)):
        return None
    for result in results:
        if (
            not isinstance(result, dict)
            or result.get("type") != "pending_clarification"
            or result.get("status") != "pending"
            or result.get("workflow_id") != workflow_id
        ):
            continue
        questions = result.get("questions")
        if (
            not isinstance(questions, list)
            or not questions
            or len(questions) > 8
            or any(
                not isinstance(question, str) or not question.strip()
                for question in questions
            )
        ):
            return None
        return {"workflow_id": workflow_id, "questions": [q[:2_000] for q in questions]}
    return None


def _message_response(message: ConversationMessage) -> dict[str, Any]:
    return {
        "id": message.id,
        "sequence": message.sequence,
        "role": message.role,
        "content": message.content,
        "metadata": message.metadata_json,
        "created_at": message.created_at.isoformat(),
    }


def _chat_turn_response(
    conversation: Conversation,
    user_message: ConversationMessage,
    assistant_message: ConversationMessage,
    workflow_id: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    return {
        "conversation": _conversation_summary(conversation),
        "user_message": _message_response(user_message),
        "assistant_message": _message_response(assistant_message),
        "workflow_id": workflow_id,
        **{key: metadata[key] for key in (
            "execution_status", "tool_activities", "structured_results", "warnings", "error_code"
        )},
    }


def _record_first_greeting(
    session: Session, conversation: Conversation, content: str, reply: str, now: datetime,
    *, request_workflow_id: str | None = None, request_id: str | None = None,
    request_fingerprint: str | None = None,
) -> dict[str, Any]:
    metadata = public_outcome_metadata(AgentOutcome(
        status="completed", assistant_text=reply, activities=(), structured_results=(),
        warnings=(), usage=UsageMetadata(input_tokens=0, output_tokens=0),
    ))
    user_message = ConversationMessage(
        conversation_id=conversation.id, sequence=1, role="user", content=content,
    )
    assistant_message = ConversationMessage(
        conversation_id=conversation.id, sequence=2, role="assistant",
        content=reply, metadata_json=metadata,
    )
    workflow_id = request_workflow_id or uuid4().hex
    session.add_all([user_message, assistant_message])
    session.flush()
    session.add_all([
        user_message, assistant_message,
        WorkflowExecution(
            id=workflow_id, owner_user_id=conversation.owner_user_id,
            conversation_id=conversation.id, dataset_id=conversation.dataset_id,
            idempotency_key=request_id or workflow_id, objective=content, status="completed",
            source_scope={"project_id": conversation.project_id, "dataset_id": conversation.dataset_id,
                          "request_fingerprint": request_fingerprint, "user_message_id": user_message.id,
                          "assistant_sequence": 2},
            final_response=reply, final_artifact_references=[], started_at=now, completed_at=now,
        ),
    ])
    if conversation.title == "New conversation":
        conversation.title = content
    conversation.status = "Active"
    conversation.processing_started_at = None
    conversation.processing_token = None
    conversation.updated_at = now
    session.flush()
    result = _chat_turn_response(conversation, user_message, assistant_message, workflow_id, metadata)
    session.commit()
    return result


def _safe_title(value: str | None) -> str:
    if value is None or not value.strip():
        return "New conversation"
    return value.strip()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ndjson_event(event) -> bytes:
    return (
        json.dumps(
            event.as_dict(),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


async def _acquire_stream_generation_lock(lock, timeout: float) -> bool:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        # No worker can acquire after cancellation. A successful try and the
        # caller's ownership assignment have no intervening suspension point.
        if lock.acquire(blocking=False):
            return True
        remaining = deadline - loop.time()
        if remaining <= 0:
            return False
        await asyncio.sleep(min(0.02, remaining))
        if loop.time() >= deadline:
            return False


class _IsolatedStreamResponse(StreamingResponse):
    send_timeout = 15.0

    def __init__(self, events: AsyncGenerator[bytes, None], disconnected: Event, on_close, is_terminal, **kwargs):
        super().__init__(events, **kwargs)
        self._events = events
        self._disconnected = disconnected
        self._on_close = on_close
        self._is_terminal = is_terminal

    async def __call__(self, scope, receive, send) -> None:
        async def bounded_send(message):
            if self._disconnected.is_set():
                raise OSError("Stream delivery ended")
            try:
                with fail_after(self.send_timeout):
                    await send(message)
            except (OSError, TimeoutError):
                self._disconnected.set()
                raise OSError("Stream delivery ended") from None

        try:
            # Also listen during silent provider waits, including on ASGI
            # servers that report disconnects from send().
            async with create_task_group() as tasks:
                async def send_events() -> None:
                    try:
                        await bounded_send({
                            "type": "http.response.start", "status": self.status_code, "headers": self.raw_headers,
                        })
                        async for body in self._events:
                            try:
                                with CancelScope(shield=self._is_terminal()):
                                    await bounded_send({"type": "http.response.body", "body": body, "more_body": True})
                            except asyncio.CancelledError as error:
                                if self._disconnected.is_set():
                                    raise
                                # Cancel a suspended generator as well as its progress send.
                                with CancelScope(shield=True):
                                    try:
                                        terminal = await self._events.athrow(error)
                                    except StopAsyncIteration:
                                        pass
                                    else:
                                        await bounded_send({
                                            "type": "http.response.body", "body": terminal, "more_body": True,
                                        })
                                break
                        await bounded_send({"type": "http.response.body", "body": b"", "more_body": False})
                    except OSError:
                        pass  # ASGI send reports a closed client transport.
                    finally:
                        with CancelScope(shield=True):
                            try:
                                await self._events.aclose()
                            finally:
                                tasks.cancel_scope.cancel()

                tasks.start_soon(send_events)
                await self.listen_for_disconnect(receive)
                self._disconnected.set()
                tasks.cancel_scope.cancel()
        finally:
            # A disconnect can interrupt ASGI send while the generator is
            # suspended at a yield, or before iteration starts.
            with CancelScope(shield=True):
                try:
                    await self._events.aclose()
                finally:
                    cleanup = asyncio.create_task(self._on_close())
                    await wait_for_owned_worker(cleanup)
                    try:
                        cleanup.result()
                    except Exception as error:
                        logger.warning(
                            "Stream disconnect cleanup failed (%s)",
                            type(error).__name__,
                        )


async def _stream_db(operation, *args, on_cancel=None, **kwargs):
    """Keep ownership of a short synchronous transaction through cancellation."""
    worker = asyncio.create_task(asyncio.to_thread(operation, *args, **kwargs))
    try:
        return await asyncio.shield(worker)
    except asyncio.CancelledError:
        if on_cancel is not None:
            on_cancel()
        try:
            await wait_for_owned_worker(worker)
            worker.result()
        except Exception as error:
            logger.warning("Stream database work failed during cancellation (%s)", type(error).__name__)
        raise


def _clear_stream_processing(record: Conversation) -> None:
    record.status = "Active"
    record.processing_started_at = None
    record.processing_token = None
    record.updated_at = _utcnow()


@router.post("/stream-test/conversations/{conversation_id}")
async def stream_test_conversation(
    conversation_id: Annotated[int, Path(gt=0)], payload: UserMessageRequest, *, owner: AuthenticatedUser,
):
    """Stream diagnostics for dedicated test conversations."""
    content = payload.content.strip()
    if not content or payload.dashboard_context is not None:
        raise HTTPException(status_code=422, detail="Send a non-empty plain message to the streaming test.")

    processing_token = str(uuid4())
    workflow_id = uuid4().hex
    started = perf_counter()
    disconnected = Event()
    persistence_cancelled = Event()
    committed = False
    terminal_recorded = False
    unfinished_outcome = ("cancelled", "stream_test_cancelled")
    dispatched = False
    reservation_possible = False
    accounted = False
    usage = UsageMetadata()
    settlement_basis: str | None = None

    def next_sequence(session):
        return (session.query(func.max(ConversationMessage.sequence)).filter_by(
            conversation_id=conversation_id,
        ).scalar() or 0) + 1

    def admit() -> None:
        with SessionLocal.begin() as session:
            bound_stream_db_waits(session)
            record = session.query(Conversation).filter(
                Conversation.id == conversation_id, Conversation.owner_user_id == owner.id,
                or_(
                    Conversation.history_class == "stream_test",
                    Conversation.is_stream_test.is_(True),
                ),
            ).with_for_update().one_or_none()
            if record is None:
                raise HTTPException(status_code=404, detail="Streaming test conversation not found.")
            if record.project_id is not None:
                _require_project_access(session, record.project_id, owner)
            if record.dataset_id is not None:
                _require_dataset_access(session, record.dataset_id, owner)
            now = _utcnow()
            if record.status == "Processing" and record.processing_started_at > now - timedelta(seconds=PROCESSING_LEASE_SECONDS):
                raise HTTPException(status_code=409, detail="A response is already being generated for this conversation.")
            session.add_all([
                ConversationMessage(conversation_id=conversation_id, sequence=next_sequence(session), role="user", content=content),
                WorkflowExecution(
                    id=workflow_id, owner_user_id=owner.id, conversation_id=conversation_id, dataset_id=record.dataset_id,
                    idempotency_key=processing_token, objective=content, status="running", current_step=0, started_at=now,
                    source_scope={"stream_test": True, "project_id": record.project_id, "dataset_id": record.dataset_id},
                    stream_usage_receipt_id=workflow_id,
                    stream_dispatch_state="reserved",
                    stream_settlement_status="pending",
                    stream_finalization_status="pending",
                    stream_finalization_attempt_count=0,
                ),
            ])
            record.status = "Processing"
            record.processing_started_at = record.updated_at = now
            record.processing_token = processing_token

    def clear_lease(record):
        if (
            record is not None and record.owner_user_id == owner.id
            and record.history_class == "stream_test" and record.processing_token == processing_token
        ):
            _clear_stream_processing(record)

    def locked_records(session):
        # Stream finalization and stream recovery lock conversation first.
        record = session.get(Conversation, conversation_id, with_for_update=True)
        workflow = session.get(WorkflowExecution, workflow_id, with_for_update=True)
        if workflow is not None and (workflow.owner_user_id != owner.id or workflow.conversation_id != conversation_id):
            workflow = None
        return record, workflow

    def finish_unpersisted(status, code):
        nonlocal terminal_recorded
        try:
            with SessionLocal.begin() as session:
                bound_stream_db_waits(session)
                record, workflow = locked_records(session)
                if workflow is not None and workflow.status == "running":
                    workflow.status = status
                    workflow.error_code = code
                    workflow.completed_at = _utcnow()
                    workflow.stream_finalization_status = "completed"
                    workflow.stream_finalization_attempt_count = (workflow.stream_finalization_attempt_count or 0) + 1
                    workflow.stream_finalization_completed_at = _utcnow()
                clear_lease(record)
            terminal_recorded = True
        except SQLAlchemyError:
            logger.error("Isolated stream terminal status could not be saved")

    def persist_reply(final_text):
        nonlocal committed, terminal_recorded
        with SessionLocal() as session:
            bound_stream_db_waits(session)
            record, workflow = locked_records(session)
            if (
                record is None or record.owner_user_id != owner.id or record.history_class != "stream_test"
                or record.processing_token != processing_token or workflow is None or workflow.status != "running"
            ):
                return False
            if disconnected.is_set() or persistence_cancelled.is_set():
                return False
            session.add(ConversationMessage(
                conversation_id=conversation_id, sequence=next_sequence(session), role="assistant", content=final_text,
                metadata_json={
                    "execution_status": "completed", "stream_test": True,
                    "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens},
                },
            ))
            workflow.status = "completed"
            workflow.completed_at = _utcnow()
            workflow.final_response = final_text[:MAX_USER_MESSAGE_CHARS * 4]
            workflow.stream_finalization_status = "completed"
            workflow.stream_finalization_attempt_count = (workflow.stream_finalization_attempt_count or 0) + 1
            workflow.stream_finalization_completed_at = _utcnow()
            clear_lease(record)
            session.flush()
            # Cancellation can stop a prepared transaction. The synchronous
            # commit itself is the authoritative point of no return.
            if disconnected.is_set() or persistence_cancelled.is_set():
                session.rollback()
                return False
            session.commit()
            committed = terminal_recorded = True
            return True

    async def finish(status, code):
        nonlocal unfinished_outcome
        unfinished_outcome = (status, code)
        if not terminal_recorded:
            await _stream_db(finish_unpersisted, status, code)

    async def settle():
        nonlocal accounted
        if reservation_possible and not accounted:
            await _stream_db(
                settle_stream_generation,
                owner.id,
                workflow_id,
                usage,
                dispatched=dispatched,
                basis_override=settlement_basis,
                dispatch_state=(
                    "rejected_before_dispatch" if not dispatched
                    else "dispatch_unknown" if settlement_basis == "estimated_allowance"
                    else "dispatched"
                ),
            )
            accounted = True

    async def on_close():
        # A failed settlement leaves the durable reservation debited.
        try:
            await settle()
        except ProviderError as error:
            logger.warning("Stream usage settlement deferred (%s)", error.code)
        if not terminal_recorded:
            await finish(*unfinished_outcome)

    try:
        await _stream_db(admit)
    except asyncio.CancelledError:
        with CancelScope(shield=True):
            await finish(*unfinished_outcome)
        raise
    except SQLAlchemyError as error:
        logger.warning("Stream admission failed (%s)", type(error).__name__)
        raise HTTPException(status_code=500, detail="The streaming test request could not be started.") from None

    emitter = AssistantStreamEventEmitter(conversation_id=conversation_id, workflow_id=workflow_id)

    async def generate():
        nonlocal dispatched, reservation_possible, usage, settlement_basis

        def event(event_type, **values):
            return _ndjson_event(emitter.emit(event_type, values))

        try:
            try:
                yield event("status", stage="request_accepted", status="accepted")
                settings = get_agent_settings()
                if settings.provider != "ollama" or not settings.model:
                    raise ProviderError("provider_not_configured", "Configure Ollama for the streaming test.")
                provider = create_provider(settings)
                if not isinstance(provider, OllamaProvider):
                    raise ProviderError("provider_not_configured", "Configure Ollama for the streaming test.")

                yield event("progress", stage="waiting_for_inference")
                lock = AgentModelRouter._generation_lock
                queue_started = perf_counter()
                if not await _acquire_stream_generation_lock(lock, settings.timeout_seconds):
                    raise ProviderError("provider_queue_timeout", "The inference slot is unavailable.")
                final_parts = []
                done = False
                first_chunk = True
                try:
                    yield event("progress", stage="model_execution_started",
                                duration_ms=round((perf_counter() - queue_started) * 1000, 3))
                    lifecycle = process_model_lifecycle(provider, settings.base_url.rstrip("/"))
                    model_request = ModelRequest(
                        model=settings.model, messages=(ProviderMessage(role="user", content=content),),
                        tools=(), max_output_tokens=min(settings.max_output_tokens, 4096), task_category="conversation",
                        workflow_id=workflow_id, timeout_seconds=settings.timeout_seconds, reasoning_enabled=False,
                    )
                    async with lifecycle.async_generation_lease(
                        settings.model,
                        release_after=(settings.ollama_keep_alive_seconds == 0),
                    ):
                        reservation_possible = True
                        reserved = await _stream_db(
                            reserve_stream_generation, owner.id, workflow_id,
                            input_allowance=len(content.encode("utf-8")) + 64,
                            output_limit=model_request.max_output_tokens,
                            expires_in=max(PROCESSING_LEASE_SECONDS, settings.timeout_seconds * 4 + 60),
                        )
                        if not reserved:
                            raise ProviderError("stream_test_cancelled", "The generation has already been reserved.")
                        await checkpoint()
                        if disconnected.is_set():
                            raise asyncio.CancelledError
                        stream = provider.stream_complete(model_request)
                        dispatched = True
                        try:
                            async for chunk in stream:
                                usage = UsageMetadata(
                                    input_tokens=chunk.usage.input_tokens if chunk.usage.input_tokens is not None else usage.input_tokens,
                                    output_tokens=chunk.usage.output_tokens if chunk.usage.output_tokens is not None else usage.output_tokens,
                                )
                                if first_chunk:
                                    first_chunk = False
                                    yield event("progress", stage="first_provider_chunk",
                                                duration_ms=round((perf_counter() - started) * 1000, 3))
                                if chunk.content:
                                    final_parts.append(chunk.content)
                                if chunk.done:
                                    if chunk.done_reason in {"length", "max_tokens"}:
                                        raise ProviderError("response_truncated", "The generation reached its output limit.")
                                    done = True
                        except ProviderError as error:
                            if error.code in {
                                "provider_not_dispatched",
                                "provider_model_unavailable",
                                "provider_authentication_failed",
                                "provider_rate_limited",
                                "provider_request_rejected",
                                "provider_not_configured",
                            }:
                                dispatched = False
                                settlement_basis = "no_dispatch"
                            elif error.code == "provider_response_invalid":
                                if error.telemetry is not None:
                                    reported = error.telemetry
                                    usage = UsageMetadata(
                                        input_tokens=reported.input_tokens if reported.input_tokens is not None else usage.input_tokens,
                                        output_tokens=reported.output_tokens if reported.output_tokens is not None else usage.output_tokens,
                                    )
                                settlement_basis = (
                                    "partially_measured"
                                    if usage.input_tokens is not None or usage.output_tokens is not None
                                    else "estimated_allowance"
                                )
                            elif error.telemetry is not None:
                                reported = error.telemetry
                                usage = UsageMetadata(
                                    input_tokens=reported.input_tokens if reported.input_tokens is not None else usage.input_tokens,
                                    output_tokens=reported.output_tokens if reported.output_tokens is not None else usage.output_tokens,
                                )
                            raise
                        finally:
                            with CancelScope(shield=True):
                                await stream.aclose()
                finally:
                    lock.release()

                await settle()
                final_text = "".join(final_parts).strip()
                if not done or not final_text:
                    raise ProviderError("provider_response_invalid", "The provider did not return a complete non-empty reply.")
                yield event("progress", stage="provider_complete")
                if len(final_text.encode("utf-8")) > MAX_PERSISTED_MESSAGE_BYTES:
                    raise ProviderError("provider_response_too_large", "The reply exceeded the persistence limit.")
                yield event("progress", stage="output_checks_passed")
                await checkpoint()
                try:
                    saved = await _stream_db(persist_reply, final_text, on_cancel=persistence_cancelled.set)
                except SQLAlchemyError:
                    await finish("failed", "persistence_failed")
                    yield event("error", code="persistence_failed", message="The test reply could not be saved.")
                    return
                if not saved:
                    if disconnected.is_set() or persistence_cancelled.is_set():
                        raise asyncio.CancelledError
                    await finish("cancelled", "response_superseded")
                    yield event("cancelled", status="superseded")
                    return
                yield event("completed", status="persisted")
            except ProviderError as error:
                await reconcile_after_failure()
                await finish("failed", error.code)
                yield event("error", code=error.code, message="The isolated streaming test could not complete.")
            except Exception:
                await reconcile_after_failure()
                await finish("failed", "stream_test_failed")
                yield event("error", code="stream_test_failed", message="The isolated streaming test failed.")
        except asyncio.CancelledError:
            if disconnected.is_set():
                raise

            async def record_cancellation():
                if not committed:
                    await finish("cancelled", "stream_test_cancelled")
                await reconcile_after_failure()

            cleanup = asyncio.create_task(record_cancellation())
            await wait_for_owned_worker(cleanup)
            cleanup.result()
            if not disconnected.is_set() and not emitter.terminal_emitted:
                if committed:
                    yield event("completed", status="persisted")
                else:
                    yield event("cancelled", status="generation_cancelled")

    async def reconcile_after_failure():
        try:
            await settle()
        except ProviderError as error:
            logger.warning("Stream usage settlement deferred (%s)", error.code)

    return _IsolatedStreamResponse(
        generate(), disconnected, on_close, lambda: emitter.terminal_emitted,
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


def _provider_status() -> dict[str, Any]:
    capabilities: dict[str, CapabilityStatus] = {
        "text_generation": "unsupported",
        "structured_output": "unsupported",
        "tool_calling": "unsupported",
        "streaming": "unsupported",
        "local_inference": "unsupported",
    }
    try:
        settings = get_agent_settings()
    except ProviderError:
        return {
            "provider": "invalid",
            "status": "invalid_configuration",
            "model": None,
            "message": "The model provider configuration is invalid.",
            "capabilities": capabilities,
            "provider_capabilities": capabilities,
            "model_identity": None,
            "limits": {"max_output_tokens": None, "context_window_tokens": None},
            "runtime_version": None,
        }
    if settings.provider == "none":
        try:
            everyday = get_everyday_chat_settings()
        except ProviderError:
            everyday = None
        if everyday is not None and everyday.enabled and everyday.provider == "ollama":
            try:
                everyday_settings = replace(
                    settings,
                    provider="ollama",
                    base_url=everyday.base_url,
                    model=everyday.model,
                    timeout_seconds=everyday.timeout_seconds,
                    max_output_tokens=everyday.max_output_tokens,
                    num_ctx=everyday.context_tokens,
                    ollama_keep_alive_seconds=everyday.keep_alive_seconds,
                )
                everyday_provider = create_provider(everyday_settings)
            except ProviderError:
                everyday_provider = None
            if everyday_provider is not None:
                return {
                    "provider": "ollama",
                    "status": "healthy",
                    "model": everyday.model,
                    "message": "Everyday Chat is configured for the local Ollama runtime.",
                    "capabilities": {
                        "text_generation": "verified",
                        "structured_output": "unverified",
                        "tool_calling": "unsupported",
                        "streaming": "unsupported",
                        "local_inference": "verified",
                    },
                    "provider_capabilities": {
                        "text_generation": "verified",
                        "structured_output": "unverified",
                        "tool_calling": "unsupported",
                        "streaming": "unsupported",
                        "local_inference": "verified",
                    },
                    "model_identity": None,
                    "limits": {
                        "max_output_tokens": everyday.max_output_tokens,
                        "context_window_tokens": everyday.context_tokens,
                    },
                    "runtime_version": None,
                    "configured_models": {
                        "everyday_chat": everyday.model,
                        "orchestrator": "qwen3:8b",
                        "data_intelligence": "qwen3:4b-instruct",
                        "analytics_modelling": "qwen3:4b-instruct",
                        "insights_visualization": "qwen3:0.6b",
                    },
                }
        return {
            "provider": "none",
            "status": "not_configured",
            "model": None,
            "message": "Configure Ollama to use the assistant. Deterministic data APIs remain available.",
            "capabilities": capabilities,
            "provider_capabilities": capabilities,
            "model_identity": None,
            "limits": {
                "max_output_tokens": settings.max_output_tokens,
                "context_window_tokens": None,
            },
            "runtime_version": None,
        }
    missing = not settings.model
    if missing:
        return {
            "provider": settings.provider,
            "status": "not_configured",
            "model": settings.model,
            "message": "The selected model provider needs additional server-side configuration.",
            "capabilities": capabilities,
            "provider_capabilities": capabilities,
            "model_identity": None,
            "limits": {
                "max_output_tokens": settings.max_output_tokens,
                "context_window_tokens": None,
            },
            "runtime_version": None,
        }
    capabilities = {
        "text_generation": "unverified",
        "structured_output": "unverified",
        "tool_calling": "unverified",
        "streaming": "unsupported",
        "local_inference": "unverified",
    }
    limits = {
        "max_output_tokens": settings.max_output_tokens,
        "context_window_tokens": None,
    }
    try:
        provider = create_provider(settings)
        health = provider.check_health()
    except ProviderError as error:
        unavailable_codes = {
            "provider_timeout",
            "provider_unavailable",
            "provider_rate_limited",
        }
        is_unavailable = error.code in unavailable_codes
        return {
            "provider": settings.provider,
            "status": "unavailable" if is_unavailable else "failed",
            "model": settings.model,
            "message": (
                "The configured model runtime is unavailable."
                if is_unavailable
                else "The configured model runtime could not verify its status."
            ),
            "capabilities": capabilities,
            "provider_capabilities": capabilities,
            "model_identity": None,
            "limits": limits,
            "runtime_version": None,
        }
    model_router = AgentModelRouter(settings=settings, provider=provider)
    configured_models = {}
    for role in ("orchestrator", "data_intelligence", "analytics_modelling", "insights_visualization"):
        try:
            configured_models[role] = model_router.model_for(role, warn_candidate=False)
        except ProviderError:
            continue
    installed_models = None
    loaded_models = None
    if isinstance(provider, OllamaProvider):
        try:
            installed_models = provider.installed_models()
        except ProviderError as error:
            logger.warning("Ollama installed-model inventory failed (%s)", error.code)
        try:
            loaded_models = provider.loaded_models()
        except ProviderError as error:
            logger.warning("Ollama resident-model inventory failed (%s)", error.code)
    model_statuses: dict[str, dict[str, str | bool | None]] = {}
    for role in ("orchestrator", "data_intelligence", "analytics_modelling", "insights_visualization"):
        model = configured_models.get(role)
        if model is None:
            model_statuses[role] = {
                "model": None,
                "validation_status": None,
                "availability": "not_configured",
                "resident": None,
            }
            continue
        registry_entry = REGISTRY.get(model) if settings.provider == "ollama" else None
        model_statuses[role] = {
            "model": model,
            "validation_status": (
                registry_entry.validation_status
                if registry_entry is not None
                else "unverified"
            ),
            "availability": (
                "provider_managed"
                if settings.provider != "ollama"
                else "unknown"
                if installed_models is None
                else "installed"
                if model in installed_models
                else "missing"
            ),
            "resident": (
                model in loaded_models if loaded_models is not None else None
            ),
        }
    status_value = health.status
    return {
        "provider": settings.provider,
        "status": status_value,
        "model": settings.model,
        "message": (
            "The provider runtime and configured model are reachable. "
            "Generation behavior remains unverified until model evaluation."
            if status_value == "healthy"
            else "The provider is reachable, but the configured model is not available."
        ),
        "capabilities": capabilities,
        "provider_capabilities": (
            health.capabilities.as_dict()
            if health.capabilities is not None
            else {
                "text_generation": "unverified",
                "structured_output": "unverified",
                "tool_calling": "unverified",
                "streaming": "unsupported",
                "local_inference": "unverified",
            }
        ),
        "model_identity": (
            {
                "provider": health.model_identity.provider,
                "model": health.model_identity.model,
                "digest": health.model_identity.digest,
            }
            if health.model_identity is not None
            else None
        ),
        "limits": limits,
        "runtime_version": health.runtime_version,
        "configured_models": configured_models,
        "model_statuses": model_statuses,
    }


@router.get("/provider-status", response_model=ProviderStatusResponse)
def get_chat_provider_status(*, owner: AuthenticatedUser):
    return _provider_status()


@router.post(
    "/conversations",
    status_code=status.HTTP_201_CREATED,
    response_model=ConversationSummaryResponse,
)
def create_conversation(payload: ConversationCreateRequest, *, owner: AuthenticatedUser):
    return _create_conversation(payload, owner, is_stream_test=False)


@router.post("/stream-test/conversations", status_code=201, response_model=ConversationSummaryResponse)
def create_stream_test_conversation(payload: ConversationCreateRequest, *, owner: AuthenticatedUser):
    return _create_conversation(payload, owner, is_stream_test=True)


def _create_conversation(payload: ConversationCreateRequest, owner: Principal, *, is_stream_test: bool):
    with SessionLocal() as session:
        try:
            project = (
                _require_project_access(session, payload.project_id, owner)
                if payload.project_id is not None
                else None
            )

            dataset = (
                _require_dataset_access(session, payload.dataset_id, owner)
                if payload.dataset_id is not None
                else None
            )
            project_id = payload.project_id
            if dataset is not None:
                if project_id is not None and dataset.project_id != project_id:
                    raise HTTPException(
                        status_code=422,
                        detail="Dataset does not belong to the selected project.",
                    )
                project_id = dataset.project_id

            conversation = Conversation(
                owner_user_id=owner.id,
                is_stream_test=is_stream_test,
                history_class="stream_test" if is_stream_test else "normal",
                title=_safe_title(payload.title),
                project_id=project_id,
                dataset_id=payload.dataset_id,
            )
            if payload.file_id is not None:
                if payload.dataset_id is None:
                    raise HTTPException(status_code=422, detail="A dataset is required when selecting a source file.")
                source, status = _source_file(session, conversation, payload.file_id)
                if source is None:
                    raise HTTPException(
                        status_code=409 if status == "unavailable" else 404,
                        detail="Selected file was not found or is unavailable for the dataset.",
                    )
                conversation.selected_file_id = source.id
                conversation.selected_file_version = 2
            session.add(conversation)
            session.commit()
            session.refresh(conversation)
            return _conversation_summary(conversation)
        except HTTPException:
            raise
        except SQLAlchemyError as error:
            session.rollback()
            logger.error("Conversation creation failed (%s)", type(error).__name__)
            raise HTTPException(
                status_code=500,
                detail="Conversation could not be created.",
            ) from None


@router.get("/conversations", response_model=list[ConversationSummaryResponse])
def list_conversations(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    *, owner: AuthenticatedUser,
):
    with SessionLocal() as session:
        try:
            conversations = (
                session.query(Conversation)
                .filter(
                    Conversation.owner_user_id == owner.id,
                    Conversation.history_class == "normal",
                    Conversation.project_id.is_(None)
                    | Conversation.project.has(Project.user_id == owner.id),
                    Conversation.dataset_id.is_(None)
                    | Conversation.dataset.has(Dataset.project.has(Project.user_id == owner.id)),
                )
                .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
                .offset(offset)
                .limit(limit)
                .all()
            )
            return [_conversation_summary(item) for item in conversations]
        except SQLAlchemyError as error:
            logger.error("Conversation listing failed (%s)", type(error).__name__)
            raise HTTPException(
                status_code=500,
                detail="Conversations could not be retrieved.",
            ) from None


def _source_file(session, conversation, file_id):
    source = session.get(DatasetFile, file_id)
    if source is None:
        return None, "missing"
    if conversation.dataset_id is None or source.dataset_id != conversation.dataset_id:
        return None, "unauthorized"
    if source.status != "Ready" or source.normalization_status != "Ready":
        return None, "unavailable"
    lineage = cleaning_file_lineage(session, source.dataset_id, [source])
    if source.id in lineage and lineage[source.id] is None:
        return None, "unavailable"
    return source, "selected"


def _conversation_source(session, conversation):
    file_id = conversation.selected_file_id
    if file_id is None:
        source = None
        status = "unavailable" if conversation.selected_file_version > 1 else "unselected"
    else:
        source, status = _source_file(session, conversation, file_id)
        if status == "missing":
            status = "unavailable"
    return {
        "conversation_id": conversation.id,
        "project_id": conversation.project_id,
        "dataset_id": conversation.dataset_id,
        "selected_file_id": source.id if source is not None else None,
        "selected_file_version": conversation.selected_file_version,
        "status": status,
    }


def _resolve_conversation_file(session, conversation, payload, *, allow_unprepared_legacy_file=False):
    selected_id = conversation.selected_file_id
    if payload.source_version is not None and (
        payload.source_version != conversation.selected_file_version
        or payload.file_id != selected_id
    ):
        raise HTTPException(409, "The source selection changed. Reload the current selection.")
    if selected_id is not None and payload.file_id not in (None, selected_id):
        raise HTTPException(409, "Update the conversation source before using a different file.")
    if selected_id is None and conversation.selected_file_version > 1:
        raise HTTPException(409, "The selected source is unavailable. Select another ready file.")
    file_id = selected_id if selected_id is not None else payload.file_id
    if file_id is not None:
        source, status = _source_file(session, conversation, file_id)
        if status == "unauthorized" or (status == "missing" and file_id != selected_id):
            raise HTTPException(404, "Source file not found in this conversation dataset.")
        if source is None:
            raise HTTPException(409, "The requested source is unavailable for this conversation dataset.")
        return source.id
    if conversation.dataset_id is not None and payload.source_version is None:
        # Older clients can still use the only ready file in a conversation
        # that has never had an explicit selection.
        query = session.query(DatasetFile.id).filter_by(dataset_id=conversation.dataset_id, status="Ready")
        if not allow_unprepared_legacy_file:
            query = query.filter_by(normalization_status="Ready")
        files = query.limit(2).all()
        if len(files) == 1:
            return files[0].id
    return None


def _source_conversation(session, conversation_id, owner, *, for_update=False):
    query = session.query(Conversation).filter_by(
        id=conversation_id, owner_user_id=owner.id, history_class="normal",
    )
    conversation = (query.with_for_update() if for_update else query).one_or_none()
    if conversation is None:
        raise HTTPException(404, "Conversation not found.")
    if conversation.project_id is not None:
        _require_project_access(session, conversation.project_id, owner)
    if conversation.dataset_id is not None:
        dataset = _require_dataset_access(session, conversation.dataset_id, owner)
        if conversation.project_id is not None and dataset.project_id != conversation.project_id:
            raise HTTPException(404, "Conversation dataset not found in this project.")
    return conversation


@router.get("/conversations/{conversation_id}/source", response_model=ConversationSourceResponse)
def get_conversation_source(
    conversation_id: Annotated[int, Path(gt=0)],
    *, owner: AuthenticatedUser,
):
    with SessionLocal() as session:
        conversation = _source_conversation(session, conversation_id, owner)
        return _conversation_source(session, conversation)


@router.put("/conversations/{conversation_id}/source", response_model=ConversationSourceResponse)
def update_conversation_source(
    conversation_id: Annotated[int, Path(gt=0)],
    payload: ConversationSourceRequest,
    *, owner: AuthenticatedUser,
):
    with SessionLocal() as session:
        conversation = _source_conversation(session, conversation_id, owner, for_update=True)
        if conversation.dataset_id is None:
            raise HTTPException(422, "This conversation is not linked to a dataset.")
        if payload.expected_version is not None and payload.expected_version != conversation.selected_file_version:
            raise HTTPException(409, "The source selection changed. Reload the current selection.")
        source, status = _source_file(session, conversation, payload.file_id)
        if status in {"missing", "unauthorized"}:
            raise HTTPException(404, "Source file not found in this conversation dataset.")
        if source is None:
            raise HTTPException(409, "The requested source is unavailable for analysis.")
        if conversation.selected_file_id != source.id:
            conversation.selected_file_id = source.id
            conversation.selected_file_version += 1
        result = _conversation_source(session, conversation)
        session.commit()
        return result


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
)
def get_conversation(
    conversation_id: Annotated[int, Path(gt=0)],
    limit: int = Query(default=MAX_MESSAGES_PER_CONVERSATION, ge=1, le=MAX_MESSAGES_PER_CONVERSATION),
    offset: int = Query(default=0, ge=0),
    *, owner: AuthenticatedUser,
):
    with SessionLocal() as session:
        try:
            conversation = _source_conversation(session, conversation_id, owner)
            source = _conversation_source(session, conversation)
            query = session.query(ConversationMessage).filter(
                ConversationMessage.conversation_id == conversation_id
            )
            total = query.count()
            messages = (
                query.order_by(ConversationMessage.sequence.asc())
                .offset(offset)
                .limit(limit)
                .all()
            )
            return {
                **_conversation_summary(conversation),
                "selected_file_id": source["selected_file_id"],
                "total_messages": total,
                "limit": limit,
                "offset": offset,
                "messages": [_message_response(message) for message in messages],
            }
        except HTTPException:
            raise
        except SQLAlchemyError as error:
            logger.error(
                "Conversation retrieval failed for %s (%s)",
                conversation_id,
                type(error).__name__,
            )
            raise HTTPException(
                status_code=500,
                detail="Conversation could not be retrieved.",
            ) from None


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ChatTurnResponse,
)
async def send_conversation_message(
    conversation_id: Annotated[int, Path(gt=0)],
    payload: UserMessageRequest,
    request: Request,
    response: Response,
    *, owner: AuthenticatedUser,
):
    bind = getattr(SessionLocal, "kw", {}).get("bind")
    if payload.dashboard_revision is not None and (bind is None or bind.dialect.name != "postgresql"):
        raise HTTPException(409, "Dashboard revisions require durable PostgreSQL request orchestration.")
    if bind is not None and bind.dialect.name == "postgresql":
        from app.agent.request_admission import send_durable_message, record_client_disconnect
        saver = get_initialized_postgres_checkpoint_saver()
        if saver is None:
            raise HTTPException(503, "PostgreSQL request checkpointing is not initialized.")
        if payload.request_id is None:
            payload = payload.model_copy(update={"request_id": uuid4().hex})
        disconnected = Event()

        async def watch_disconnect():
            while not disconnected.is_set():
                message = await request.receive()
                if message["type"] == "http.disconnect":
                    disconnected.set()
                    try:
                        await to_thread.run_sync(record_client_disconnect, SessionLocal, owner.id,
                            conversation_id, payload.request_id)
                    except SQLAlchemyError as error:
                        logger.error("Client disconnect record failed (%s)", type(error).__name__)
                    return

        result = None
        failure = None
        async with create_task_group() as tasks:
            tasks.start_soon(watch_disconnect)
            try:
                result = await to_thread.run_sync(send_durable_message, conversation_id, payload,
                    owner, SessionLocal, saver, disconnected)
            except Exception as error:
                failure = error
            finally:
                tasks.cancel_scope.cancel()
        if failure is not None:
            raise failure
        return result
    return await to_thread.run_sync(_send_conversation_message_sync,
        conversation_id, payload, request, response, owner)


def _send_conversation_message_sync(conversation_id, payload, request, response, owner):
    bind = getattr(SessionLocal, "kw", {}).get("bind")
    if bind is not None and bind.dialect.name == "postgresql":
        raise RuntimeError("The durable request route must use disconnect ownership.")
    if payload.resume_workflow_id is not None or payload.approval_decision is not None or payload.plan_fingerprint is not None:
        raise HTTPException(503, "Durable request continuation requires the supported PostgreSQL configuration.")
    started = perf_counter()
    previous_stage = started
    timings = []
    execution_timings: dict[str, float] = {}
    authentication_ms = getattr(request.state, "authentication_ms", None)
    if authentication_ms is not None:
        timings.append(f"auth;dur={authentication_ms:.2f}")

    def mark(stage: str) -> None:
        nonlocal previous_stage
        now = perf_counter()
        timings.append(f"{stage};dur={(now - previous_stage) * 1000:.2f}")
        previous_stage = now

    def finish() -> None:
        timings.extend(f"{stage};dur={duration:.2f}" for stage, duration in execution_timings.items())
        timings.append(f"app;dur={(perf_counter() - started) * 1000:.2f}")
        response.headers["Server-Timing"] = ", ".join(timings)

    content = payload.content.strip()
    if not content:
        raise HTTPException(
            status_code=422,
            detail="Message content cannot be blank.",
        )
    try:
        everyday_settings = get_everyday_chat_settings()
    except ProviderError as error:
        raise HTTPException(status_code=503, detail=error.message) from None
    greeting = _first_turn_reply(content) if payload.dashboard_context is None else None
    mark("classify")

    user_message: ConversationMessage
    history: list[dict[str, Any]]
    context: dict[str, Any]
    processing_token = str(uuid4())
    with SessionLocal() as session:
        try:
            conversation = (
                session.query(Conversation)
                .filter(
                    Conversation.id == conversation_id, Conversation.owner_user_id == owner.id,
                    Conversation.history_class == "normal",
                )
                .with_for_update()
                .one_or_none()
            )
            if conversation is None or conversation.owner_user_id != owner.id:
                raise HTTPException(status_code=404, detail="Conversation not found.")
            if conversation.project_id is not None:
                _require_project_access(session, conversation.project_id, owner)
            if conversation.dataset_id is not None:
                _require_dataset_access(session, conversation.dataset_id, owner)
            fingerprint_fields = {"content": content, "dashboard_context": payload.dashboard_context}
            if payload.file_id is not None or payload.source_version is not None:
                fingerprint_fields.update(file_id=payload.file_id, source_version=payload.source_version)
            request_fingerprint = _fingerprint_json(fingerprint_fields)
            submission_workflow_id = (
                hashlib.sha256(f"{owner.id}:{conversation_id}:{payload.request_id}".encode()).hexdigest()[:32]
                if payload.request_id is not None else None
            )
            if submission_workflow_id is not None:
                prior = session.get(WorkflowExecution, submission_workflow_id)
                if prior is not None:
                    scope = prior.source_scope or {}
                    if (
                        prior.owner_user_id != owner.id
                        or prior.conversation_id != conversation_id
                        or scope.get("request_fingerprint") != request_fingerprint
                    ):
                        raise HTTPException(status_code=409, detail="This request ID was already used for a different message.")
                    prior_user = session.query(ConversationMessage).filter_by(
                        conversation_id=conversation_id, id=scope.get("user_message_id"), role="user",
                    ).one_or_none()
                    prior_assistant = session.query(ConversationMessage).filter_by(
                        conversation_id=conversation_id, sequence=scope.get("assistant_sequence"), role="assistant",
                    ).one_or_none()
                    if prior_user is None or prior_assistant is None:
                        raise HTTPException(status_code=409, detail="This request is already admitted. Refresh history before retrying.")
                    finish()
                    return _chat_turn_response(conversation, prior_user, prior_assistant, prior.id, prior_assistant.metadata_json)
            now = _utcnow()
            if (
                conversation.status == "Processing"
                and conversation.processing_started_at is not None
                and conversation.processing_started_at
                > now - timedelta(seconds=PROCESSING_LEASE_SECONDS)
            ):
                raise HTTPException(
                    status_code=409,
                    detail="A response is already being generated for this conversation.",
                )

            query = session.query(ConversationMessage).filter(
                ConversationMessage.conversation_id == conversation_id
            )
            next_sequence = (
                query.with_entities(func.max(ConversationMessage.sequence)).scalar() or 0
            ) + 1
            if greeting is not None and next_sequence == 1 and not everyday_settings.enabled:
                mark("prepare")
                result = _record_first_greeting(
                    session, conversation, content, greeting, now,
                    request_workflow_id=submission_workflow_id, request_id=payload.request_id,
                    request_fingerprint=request_fingerprint,
                )
                mark("persist")
                finish()
                return result

            history_rows = (
                query.order_by(ConversationMessage.sequence.desc())
                .limit(MAX_HISTORY_MESSAGES)
                .all()
            )
            history_rows.reverse()
            history = [
                {
                    "role": item.role,
                    "content": item.content,
                    "metadata": item.metadata_json,
                }
                for item in history_rows
            ]
            scoped_file_id = _resolve_conversation_file(
                session, conversation, payload, allow_unprepared_legacy_file=True,
            )
            if conversation.dataset_id is not None and scoped_file_id is None and payload.source_version is not None:
                raise HTTPException(409, "Select a ready source file before starting this operation.")
            pending_workflows = (
                session.query(WorkflowExecution)
                .filter(
                    WorkflowExecution.conversation_id == conversation.id,
                    WorkflowExecution.owner_user_id == owner.id,
                )
                .order_by(
                    WorkflowExecution.created_at.desc(),
                    WorkflowExecution.id.desc(),
                )
                .limit(MAX_MESSAGES_PER_CONVERSATION)
                .all()
            )
            pending_clarification = next(
                (
                    pending_state
                    for workflow_item in pending_workflows
                    if (
                        pending_state := _pending_clarification_for_workflow(
                            workflow_item
                        )
                    )
                    is not None
                ),
                None,
            )
            user_message = ConversationMessage(
                conversation_id=conversation_id,
                sequence=next_sequence,
                role="user",
                content=content,
            )
            session.add(user_message)
            session.flush()
            workflow_id = submission_workflow_id or uuid4().hex
            workflow = WorkflowExecution(
                id=workflow_id,
                owner_user_id=owner.id,
                conversation_id=conversation.id,
                dataset_id=conversation.dataset_id,
                idempotency_key=payload.request_id or processing_token,
                objective=content,
                status="running",
                current_step=0,
                source_scope={
                    "project_id": conversation.project_id,
                    "dataset_id": conversation.dataset_id,
                    "request_fingerprint": request_fingerprint,
                    "user_message_id": user_message.id,
                    **(
                        {
                            "continuation_of_workflow_id": (
                                pending_clarification["workflow_id"]
                            )
                        }
                        if pending_clarification is not None
                        else {}
                    ),
                },
                started_at=now,
            )
            session.add(workflow)
            session.flush()
            if conversation.title == "New conversation":
                conversation.title = content[:157].rstrip() + ("..." if len(content) > 157 else "")
            conversation.status = "Processing"
            conversation.processing_started_at = now
            conversation.processing_token = processing_token
            conversation.updated_at = now
            context = {
                "project_id": conversation.project_id,
                "dataset_id": conversation.dataset_id,
                "file_id": scoped_file_id,
                "conversation_id": conversation.id,
                "history_class": conversation.history_class,
                "workflow_id": workflow_id,
                "owner_user_id": owner.id,
                "orchestration_contract_version": 1,
                "pending_clarification": pending_clarification,
                **({"dashboard_context": payload.dashboard_context} if payload.dashboard_context else {}),
            }
            session.commit()
            session.refresh(user_message)
        except HTTPException:
            raise
        except SQLAlchemyError as error:
            session.rollback()
            logger.error(
                "Conversation message could not be recorded for %s (%s)",
                conversation_id,
                type(error).__name__,
            )
            if payload.request_id is not None and isinstance(error, IntegrityError):
                raise HTTPException(status_code=409, detail="This request could not be admitted. Refresh history before retrying.") from None
            raise HTTPException(
                status_code=500,
                detail="Message could not be saved.",
            ) from None

    mark("prepare")

    scheduler = _workflow_tool_scheduler(
        context["workflow_id"],
        context["owner_user_id"],
        context,
    )

    def timed_scheduler(*args, **kwargs):
        tool_started = perf_counter()
        try:
            return scheduler(*args, **kwargs)
        finally:
            execution_timings["tools"] = execution_timings.get("tools", 0) + (
                perf_counter() - tool_started
            ) * 1000

    dashboard_generation_id = None
    try:
        checkpointer = get_initialized_postgres_checkpoint_saver()

        def execute_everyday_route(_state):
            return execute_everyday_chat(
                user_message=content,
                history=history,
                workflow_id=context["workflow_id"],
                account_owner_id=owner.id,
                everyday_settings=everyday_settings,
            )

        def execute_data_route(_state):
            nonlocal dashboard_generation_id
            cleaning = (
                clean_chat_dataset(
                    content, context["dataset_id"], context["file_id"],
                    owner=owner, conversation_id=context["conversation_id"],
                )
                if payload.dashboard_context is None else None
            )
            dashboard = None
            if (
                cleaning is None
                and payload.dashboard_context is None
                and is_dashboard_generation_request(content, context["dataset_id"])
            ):
                try:
                    reserve_dashboard_generation(owner.id, context["workflow_id"])
                    dashboard_generation_id = context["workflow_id"]
                except DashboardQuotaExceeded as error:
                    reset = error.quota.get("next_reset_at")
                    reset_message = f" The next slot opens at {reset} UTC." if reset else ""
                    dashboard = AgentOutcome(
                        status="blocked",
                        assistant_text=f"{error.message}{reset_message}",
                        activities=(),
                        structured_results=(),
                        warnings=(),
                        usage=UsageMetadata(input_tokens=0, output_tokens=0),
                        error_code=error.code,
                    )
                except DashboardQuotaUnavailable:
                    dashboard = AgentOutcome(
                        status="failed",
                        assistant_text="Dashboard quota could not be checked. Try again shortly.",
                        activities=(),
                        structured_results=(),
                        warnings=("Dashboard quota could not be verified.",),
                        usage=UsageMetadata(input_tokens=0, output_tokens=0),
                        error_code="dashboard_quota_unavailable",
                    )
                if dashboard is None:
                    dashboard = automatic_chat_dashboard(
                        content, context["dataset_id"], context["file_id"],
                        owner=owner, session_factory=SessionLocal, dashboard_id=context["workflow_id"],
                        conversation_id=context["conversation_id"],
                    )
            outcome = cleaning or dashboard
            if outcome is None:
                outcome = execute_agent_request(
                    user_message=content,
                    history=history,
                    context=context,
                    account_owner_id=owner.id,
                    workflow_scheduler=timed_scheduler,
                    checkpointer=checkpointer,
                    stage_timings=execution_timings,
                )
            return outcome

        request_graph = build_request_orchestration_graph(
            route_classifier=is_everyday_chat_request,
            everyday_chat_executor=execute_everyday_route,
            data_intelligence_executor=execute_data_route,
            outcome_validator=lambda state: (
                isinstance(state.get("outcome"), AgentOutcome)
                and bool(state["outcome"].assistant_text.strip())
                and (
                    state.get("route") != "everyday_chat"
                    or not (state["outcome"].activities or state["outcome"].structured_results)
                )
            ),
        )
        request_state = request_graph.invoke(
            {
                "user_request": content,
                "history": history,
                "pending_clarification": context["pending_clarification"],
                "dashboard_context": payload.dashboard_context,
                "everyday_enabled": everyday_settings.enabled,
                "workflow_id": context["workflow_id"],
                "conversation_id": conversation_id,
                "owner_id": owner.id,
                "user_message_id": user_message.id,
                "dataset_id": context["dataset_id"],
                "file_id": context["file_id"],
            }
        )
        outcome = request_state.get("outcome")
        if not isinstance(outcome, AgentOutcome):
            raise RuntimeError("The request graph returned no valid execution outcome.")
        if request_state.get("error_code") == "request_outcome_invalid":
            raise RuntimeError("The request graph rejected the execution outcome.")
        metadata = public_outcome_metadata(outcome)
        metadata["request_orchestration"] = {
            "workflow_id": context["workflow_id"],
            "route": request_state.get("route"),
            "stage": request_state.get("workflow_stage"),
            "clarification_status": request_state.get("clarification_status", "none"),
            "approval_status": request_state.get("approval_status", "none"),
        }
    except Exception as error:
        logger.error(
            "Agent execution failed for conversation %s (%s)",
            conversation_id,
            type(error).__name__,
        )
        outcome = AgentOutcome(
            status="failed",
            assistant_text="The assistant could not complete this request. Please retry.",
            activities=(),
            structured_results=(),
            warnings=("The assistant execution failed before producing a result.",),
            usage=UsageMetadata(),
            error_code="agent_execution_failed",
        )
        metadata = public_outcome_metadata(outcome)
    mark("execute")
    pending_clarification_result = _pending_clarification_from_results(
        outcome.structured_results,
        workflow_id=context["workflow_id"],
    )
    try:
        assistant_size = len(outcome.assistant_text.encode("utf-8"))
        metadata_size = len(
            json.dumps(
                metadata,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )
    except (UnicodeError, TypeError, ValueError):
        assistant_size = MAX_PERSISTED_MESSAGE_BYTES + 1
        metadata_size = MAX_PERSISTED_MESSAGE_BYTES + 1
    if assistant_size + metadata_size > MAX_PERSISTED_MESSAGE_BYTES:
        if pending_clarification_result is not None:
            outcome_text = outcome.assistant_text
            metadata = {
                "execution_status": "blocked",
                "tool_activities": [],
                "structured_results": [
                    {
                        "type": "pending_clarification",
                        "status": "pending",
                        **pending_clarification_result,
                    }
                ],
                "warnings": [
                    "Some unrelated workflow results exceeded the safe conversation storage limit."
                ],
                "error_code": None,
                "usage": {
                    "input_tokens": outcome.usage.input_tokens,
                    "output_tokens": outcome.usage.output_tokens,
                },
            }
        else:
            outcome_text = (
                "The request produced results that exceeded the safe conversation storage limit. "
                "Please retry with a narrower request."
            )
            metadata = {
                "execution_status": "partial",
                "tool_activities": [],
                "structured_results": [],
                "warnings": ["The conversation response exceeded its storage limit."],
                "error_code": "response_too_large",
                "usage": {
                    "input_tokens": outcome.usage.input_tokens,
                    "output_tokens": outcome.usage.output_tokens,
                },
            }
    else:
        outcome_text = outcome.assistant_text

    mark("validate")
    with SessionLocal() as session:
        try:
            conversation = (
                session.query(Conversation)
                .filter(Conversation.id == conversation_id)
                .with_for_update()
                .one_or_none()
            )
            if conversation is None or conversation.owner_user_id != owner.id or conversation.history_class != "normal":
                raise HTTPException(status_code=404, detail="Conversation not found.")
            if conversation.processing_token != processing_token:
                interrupted = session.get(WorkflowExecution, context["workflow_id"])
                if interrupted is not None and interrupted.status == "running":
                    interrupted.status = "cancelled"
                    interrupted.error_code = "response_superseded"
                    interrupted.completed_at = _utcnow()
                if dashboard_generation_id is not None:
                    finish_dashboard_generation(
                        session,
                        owner.id,
                        dashboard_generation_id,
                        succeeded=False,
                    )
                session.commit()
                raise HTTPException(
                    status_code=409,
                    detail="This response was superseded by a newer request.",
                )
            sequence = (
                session.query(func.max(ConversationMessage.sequence))
                .filter(ConversationMessage.conversation_id == conversation_id)
                .scalar()
                or 0
            ) + 1
            assistant_message = ConversationMessage(
                conversation_id=conversation_id,
                sequence=sequence,
                role="assistant",
                content=outcome_text,
                metadata_json=metadata,
            )
            session.add(assistant_message)
            workflow = session.get(WorkflowExecution, context["workflow_id"])
            if (
                workflow is None
                or workflow.owner_user_id != context["owner_user_id"]
                or workflow.conversation_id != conversation_id
            ):
                raise HTTPException(
                    status_code=409,
                    detail="The workflow could not be associated with this conversation.",
                )
            automatic_dashboard_result = next(
                (
                    result for result in metadata["structured_results"]
                    if result.get("tool") == "automatic_dashboard"
                    and result.get("status") == "succeeded"
                ),
                None,
            )
            if dashboard_generation_id is not None:
                generation_succeeded = (
                    outcome.status == "completed" and automatic_dashboard_result is not None
                )
                reservation_finished = finish_dashboard_generation(
                    session,
                    owner.id,
                    dashboard_generation_id,
                    succeeded=generation_succeeded,
                )
                if generation_succeeded and not reservation_finished:
                    outcome = AgentOutcome(
                        status="blocked",
                        assistant_text="The dashboard quota changed while this dashboard was being generated. No dashboard was saved; try again when a slot is available.",
                        activities=(),
                        structured_results=(),
                        warnings=(),
                        usage=UsageMetadata(input_tokens=0, output_tokens=0),
                        error_code="dashboard_generation_quota_exceeded",
                    )
                    outcome_text = outcome.assistant_text
                    metadata = public_outcome_metadata(outcome)
                    metadata["execution_status"] = "blocked"
                    assistant_message.content = outcome_text
                    assistant_message.metadata_json = metadata
                    automatic_dashboard_result = None
                if generation_succeeded and reservation_finished and automatic_dashboard_result is not None:
                    session.add(Dashboard(
                        id=workflow.id,
                        owner_user_id=owner.id,
                        title=automatic_dashboard_result["summary"],
                        description=automatic_dashboard_result["data"]["summary"],
                        definition={
                            "automatic_snapshot": automatic_dashboard_result["data"],
                            "chart_requests": [],
                            "layout": [],
                        },
                    ))
            trace = next(
                (
                    item
                    for item in outcome.structured_results
                    if isinstance(item, dict)
                    and item.get("tool") == "orchestration_trace"
                    and isinstance(item.get("data"), dict)
                ),
                None,
            )
            if trace is not None:
                source_identity = trace["data"].get("source_identity")
                if isinstance(source_identity, dict):
                    fingerprint = source_identity.get("source_fingerprint")
                    workflow_scope = (
                        dict(workflow.source_scope)
                        if isinstance(workflow.source_scope, dict)
                        else {}
                    )
                    workflow_scope.update({
                        "project_id": context["project_id"],
                        "dataset_id": source_identity.get(
                            "dataset_id",
                            context["dataset_id"],
                        ),
                        "file_id": source_identity.get("file_id"),
                        "source_fingerprint": (
                            fingerprint
                            if isinstance(fingerprint, str) and len(fingerprint) <= 128
                            else None
                        ),
                    })
                    workflow.source_scope = workflow_scope
            workflow_status = {
                "completed": "completed",
                "partial": "partial",
                "failed": "failed",
                "provider_unavailable": "failed",
                "unsupported": "blocked",
                "blocked": "blocked",
            }.get(outcome.status, "failed")
            if workflow.error_code in {
                "workflow_task_persistence_failed",
                "workflow_task_execution_failed",
            }:
                workflow_status = "failed"
            task_statuses = [
                task.status
                for task in session.query(WorkflowTask.status)
                .filter(WorkflowTask.workflow_id == workflow.id)
                .all()
            ]
            if task_statuses and not all(
                task_status == "completed" for task_status in task_statuses
            ):
                if "completed" in task_statuses:
                    workflow_status = "partial"
                elif set(task_statuses).issubset({"blocked", "cancelled"}):
                    workflow_status = "blocked"
                else:
                    workflow_status = "failed"
            workflow_scope = (
                dict(workflow.source_scope)
                if isinstance(workflow.source_scope, dict)
                else {}
            )
            if pending_clarification_result is not None:
                workflow_status = "blocked"
                workflow_scope["pending_clarification"] = {
                    "state": "pending",
                    "questions": pending_clarification_result["questions"],
                }
                metadata["execution_status"] = "blocked"
                assistant_message.metadata_json = metadata

            prior_pending = context.get("pending_clarification")
            prior_workflow_id = (
                prior_pending.get("workflow_id")
                if isinstance(prior_pending, dict)
                else None
            )
            if (
                isinstance(prior_workflow_id, str)
                and prior_workflow_id != workflow.id
                and (
                    pending_clarification_result is not None
                    or outcome.status in {"completed", "partial"}
                )
            ):
                prior_workflow = session.get(WorkflowExecution, prior_workflow_id)
                if (
                    prior_workflow is not None
                    and prior_workflow.owner_user_id == context["owner_user_id"]
                    and prior_workflow.conversation_id == conversation_id
                ):
                    prior_scope = (
                        dict(prior_workflow.source_scope)
                        if isinstance(prior_workflow.source_scope, dict)
                        else {}
                    )
                    prior_clarification = prior_scope.get("pending_clarification")
                    if (
                        isinstance(prior_clarification, dict)
                        and prior_clarification.get("state") == "pending"
                    ):
                        prior_scope["pending_clarification"] = {
                            **prior_clarification,
                            "state": "resolved",
                            "resolved_by_workflow_id": workflow.id,
                        }
                        prior_workflow.source_scope = prior_scope
                        prior_workflow.status = "completed"
                        prior_workflow.completed_at = _utcnow()

            workflow.source_scope = {**workflow_scope, "assistant_sequence": sequence}
            if task_statuses or workflow.error_code in {
                "workflow_task_persistence_failed",
                "workflow_task_execution_failed",
            } or pending_clarification_result is not None:
                metadata["execution_status"] = workflow_status
                if workflow.error_code and metadata.get("error_code") is None:
                    metadata["error_code"] = workflow.error_code
                assistant_message.metadata_json = metadata
            workflow.status = workflow_status
            if "request_orchestration" in metadata:
                if metadata["request_orchestration"].get("approval_status") == "pending":
                    workflow_status = "blocked"
                    workflow.status = workflow_status
                    metadata["execution_status"] = workflow_status
                metadata["request_orchestration"] = {
                    **metadata["request_orchestration"],
                    "stage": (
                        "waiting_for_clarification" if pending_clarification_result
                        else "waiting_for_approval" if metadata["request_orchestration"].get("approval_status") == "pending"
                        else workflow_status
                    ),
                }
                assistant_message.metadata_json = metadata
            workflow.completed_at = _utcnow()
            workflow.final_response = outcome_text[:MAX_USER_MESSAGE_CHARS * 4]
            workflow.final_artifact_references = (
                trace.get("references", [])[:32]
                if trace is not None
                and isinstance(trace.get("references"), list)
                else []
            )
            conversation.status = "Active"
            conversation.processing_started_at = None
            conversation.processing_token = None
            conversation.updated_at = _utcnow()
            session.commit()
            session.refresh(assistant_message)
            session.refresh(conversation)
            result = _chat_turn_response(conversation, user_message, assistant_message, workflow.id, metadata)
            mark("persist")
            finish()
            return result
        except HTTPException:
            session.rollback()
            raise
        except SQLAlchemyError as error:
            session.rollback()
            logger.error(
                "Assistant response persistence failed for conversation %s (%s)",
                conversation_id,
                type(error).__name__,
            )
            raise HTTPException(
                status_code=500,
                detail=(
                    "The assistant response could not be saved. The user message remains stored; "
                    "retry after the conversation becomes available."
                ),
            ) from None


@router.get("/workflows/{workflow_id}")
def get_chat_workflow(workflow_id: str, *, owner: AuthenticatedUser):
    if len(workflow_id) != 32 or any(
        character not in "0123456789abcdef" for character in workflow_id
    ):
        raise HTTPException(status_code=404, detail="Workflow not found.")
    with SessionLocal() as session:
        try:
            workflow = (
                session.query(WorkflowExecution)
                .filter(
                    WorkflowExecution.id == workflow_id,
                    WorkflowExecution.owner_user_id == owner.id,
                )
                .one_or_none()
            )
            if workflow is None:
                raise HTTPException(status_code=404, detail="Workflow not found.")
            if workflow.conversation_id is not None:
                conversation = session.get(Conversation, workflow.conversation_id)
                if conversation is None or conversation.owner_user_id != owner.id or conversation.history_class != "normal":
                    raise HTTPException(status_code=404, detail="Workflow not found.")
                if conversation.project_id is not None:
                    _require_project_access(session, conversation.project_id, owner)
                if conversation.dataset_id is not None:
                    _require_dataset_access(session, conversation.dataset_id, owner)
            if workflow.dataset_id is not None:
                _require_dataset_access(session, workflow.dataset_id, owner)
            tasks = (
                session.query(WorkflowTask)
                .filter(WorkflowTask.workflow_id == workflow.id)
                .order_by(WorkflowTask.sequence)
                .all()
            )
            task_ids = {task.id: task.task_key for task in tasks}
            dependencies = session.query(
                WorkflowTaskDependency.task_id,
                WorkflowTaskDependency.depends_on_task_id,
            ).filter(
                WorkflowTaskDependency.task_id.in_(task_ids)
            ).all() if task_ids else []
            dependency_map: dict[str, list[str]] = {}
            for task_id, depends_on_id in dependencies:
                dependency_map.setdefault(task_id, []).append(
                    task_ids.get(depends_on_id, "")
                )
            return {
                "workflow_id": workflow.id,
                "conversation_id": workflow.conversation_id,
                "objective": workflow.objective,
                "status": workflow.status,
                "current_step": workflow.current_step,
                "plan": workflow.plan,
                "source_scope": workflow.source_scope,
                "final_response": workflow.final_response,
                "final_artifact_references": workflow.final_artifact_references,
                "error_code": workflow.error_code,
                "started_at": workflow.started_at.isoformat() if workflow.started_at else None,
                "completed_at": workflow.completed_at.isoformat() if workflow.completed_at else None,
                "tasks": [
                    {
                        "task_id": task.task_key,
                        "agent": task.agent,
                        "task_type": task.task_type,
                        "status": task.status,
                        "depends_on": dependency_map.get(task.id, []),
                        "dataset_id": task.dataset_id,
                        "file_id": task.file_id,
                        "source_fingerprint": task.source_fingerprint,
                        "input_references": task.input_references,
                        "output_references": task.output_references,
                        "result_summary": (
                            task.result_summary.get("summary")
                            if isinstance(task.result_summary, dict)
                            else None
                        ),
                        "retry_count": task.retry_count,
                        "max_retries": task.max_retries,
                        "timeout_seconds": task.timeout_seconds,
                        "started_at": task.started_at.isoformat() if task.started_at else None,
                        "completed_at": (
                            task.completed_at.isoformat()
                            if task.completed_at
                            else None
                        ),
                        "error_code": task.error_code,
                    }
                    for task in tasks
                ],
            }
        except HTTPException:
            raise
        except SQLAlchemyError as error:
            logger.error(
                "Workflow retrieval failed (%s)",
                type(error).__name__,
            )
            raise HTTPException(
                status_code=500,
                detail="Workflow could not be retrieved.",
            ) from None


@router.get("/analytics/capabilities")
def get_chat_analytics_capabilities(*, owner: AuthenticatedUser):
    return {
        "operations": ToolRegistry().analytics_capabilities(),
        "maximum_parameter_bytes": 4096,
        "maximum_operations_per_request": 1,
        "plan_limits": {
            "maximum_operations": MAX_ANALYTICS_PLAN_OPERATIONS,
            "maximum_dependency_depth": MAX_ANALYTICS_PLAN_DEPTH,
            "supports_dependency_ordering": True,
            "supports_result_handoffs": False,
            "eligible_operations": [
                "generate_evidence_report",
                "generate_eda_evidence_report",
            ],
        },
        "workflow_execution": "synchronous_bounded",
    }


def _validate_analytics_plan(
    request: AnalyticsPlanRequest,
    registry: ToolRegistry,
) -> tuple[list[dict[str, Any]], list[str]]:
    operations: list[dict[str, Any]] = []
    operation_ids = [item.operation_id for item in request.operations]
    if len(set(operation_ids)) != len(operation_ids):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "analytics_plan_duplicate_operation_id",
                "message": "Operation IDs must be unique within an analytics plan.",
            },
        )
    operation_id_set = set(operation_ids)
    operations_by_id = {
        item.operation_id: item
        for item in request.operations
    }
    outputs_by_operation = {
        capability["operation"]: set(capability["supported_outputs"])
        for capability in registry.analytics_capabilities()
    }
    dependencies: dict[str, list[str]] = {}
    depth_by_id: dict[str, int] = {}

    for item in request.operations:
        if len(set(item.depends_on)) != len(item.depends_on):
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "analytics_plan_duplicate_dependency",
                    "operation_id": item.operation_id,
                    "message": "An operation cannot list the same dependency more than once.",
                },
            )
        if item.operation_id in item.depends_on:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "analytics_plan_self_dependency",
                    "operation_id": item.operation_id,
                    "message": "An operation cannot depend on itself.",
                },
            )
        unknown_dependencies = sorted(set(item.depends_on) - operation_id_set)
        if unknown_dependencies:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "analytics_plan_unknown_dependency",
                    "operation_id": item.operation_id,
                    "dependencies": unknown_dependencies,
                    "message": "Every dependency must identify an operation in this plan.",
                },
            )
        for reference in item.result_references:
            if (
                reference.operation_id not in operation_id_set
                or reference.operation_id not in item.depends_on
            ):
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "analytics_result_reference_invalid",
                        "operation_id": item.operation_id,
                        "message": "A result reference must name an explicitly declared dependency.",
                    },
                )
            source_operation = operations_by_id[reference.operation_id]
            if reference.output not in outputs_by_operation.get(
                source_operation.operation,
                set(),
            ):
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "analytics_result_reference_invalid",
                        "operation_id": item.operation_id,
                        "message": "The referenced output is not declared by the registered source operation.",
                    },
                )
        if item.result_references:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "analytics_result_reference_unsupported",
                    "operation_id": item.operation_id,
                    "message": "Registered evidence-report operations do not accept upstream result data.",
                },
            )
        try:
            parameters = registry.validate_workflow_report_parameters(
                item.operation,
                item.parameters,
            )
        except LookupError:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "analytics_operation_unsupported",
                    "operation_id": item.operation_id,
                    "message": "Only registered operations that produce verified evidence reports can run in a structured plan.",
                },
            ) from None
        except ValidationError as error:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "analytics_parameters_invalid",
                    "operation_id": item.operation_id,
                    "message": "Operation parameters do not match the registered schema.",
                    "errors": [
                        {
                            "location": list(issue["loc"]),
                            "message": issue["msg"],
                            "type": issue["type"],
                        }
                        for issue in error.errors()
                    ],
                },
            ) from None
        try:
            encoded_parameters = json.dumps(
                parameters,
                ensure_ascii=False,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "analytics_parameters_invalid",
                    "operation_id": item.operation_id,
                    "message": "Validated operation parameters must contain finite JSON values.",
                },
            ) from None
        if len(encoded_parameters.encode("utf-8")) > 4096:
            raise HTTPException(
                status_code=413,
                detail={
                    "code": "analytics_parameters_too_large",
                    "operation_id": item.operation_id,
                    "message": "Each operation is limited to 4096 bytes of validated parameters.",
                },
            )
        dependencies[item.operation_id] = list(item.depends_on)
        operations.append(
            {
                "operation_id": item.operation_id,
                "operation": item.operation,
                "parameters": parameters,
                "depends_on": list(item.depends_on),
            }
        )

    try:
        plan_bytes = len(
            json.dumps(
                [item.model_dump(mode="json") for item in request.operations],
                ensure_ascii=False,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        )
    except (TypeError, ValueError, UnicodeError, OverflowError):
        plan_bytes = MAX_ANALYTICS_PLAN_BYTES + 1
    if plan_bytes > MAX_ANALYTICS_PLAN_BYTES:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "analytics_plan_too_large",
                "message": f"An analytics plan is limited to {MAX_ANALYTICS_PLAN_BYTES} bytes.",
            },
        )

    pending = set(operation_ids)
    ordered_ids: list[str] = []
    while pending:
        ready = [
            operation_id
            for operation_id in operation_ids
            if operation_id in pending
            and set(dependencies[operation_id]).issubset(ordered_ids)
        ]
        if not ready:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "analytics_plan_dependency_cycle",
                    "message": "Operation dependencies must form an acyclic graph.",
                },
            )
        for operation_id in ready:
            dependency_depth = max(
                (depth_by_id[dependency] for dependency in dependencies[operation_id]),
                default=0,
            )
            depth = dependency_depth + 1
            if depth > MAX_ANALYTICS_PLAN_DEPTH:
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "analytics_plan_dependency_depth_exceeded",
                        "maximum_dependency_depth": MAX_ANALYTICS_PLAN_DEPTH,
                        "message": "The dependency chain exceeds the supported depth.",
                    },
                )
            depth_by_id[operation_id] = depth
        ordered_ids.extend(ready)
        pending.difference_update(ready)
    return operations, ordered_ids


def _analytics_plan_result(
    session: SessionLocal,
    owner: Principal,
    workflow: WorkflowExecution,
) -> dict[str, Any]:
    tasks = (
        session.query(WorkflowTask)
        .filter(WorkflowTask.workflow_id == workflow.id)
        .order_by(WorkflowTask.sequence)
        .all()
    )
    task_ids = {task.id: task.task_key for task in tasks}
    dependency_edges = (
        session.query(
            WorkflowTaskDependency.task_id,
            WorkflowTaskDependency.depends_on_task_id,
        )
        .filter(WorkflowTaskDependency.task_id.in_(task_ids))
        .all()
        if task_ids
        else []
    )
    dependency_map: dict[str, list[str]] = {}
    for task_id, dependency_id in dependency_edges:
        dependency_map.setdefault(task_ids[task_id], []).append(
            task_ids.get(dependency_id, "")
        )
    for dependency_ids in dependency_map.values():
        dependency_ids.sort()

    operation_results: list[dict[str, Any]] = []
    for task in tasks:
        operation_result: dict[str, Any] = {
            "operation_id": task.task_key,
            "operation": task.task_type,
            "status": task.status,
            "depends_on": dependency_map.get(task.task_key, []),
            "result_reference": None,
            "result": None,
            "source_references": [],
            "provenance": None,
            "warnings": [],
            "error_code": task.error_code,
            "reason": (
                task.result_summary.get("summary")
                if isinstance(task.result_summary, dict)
                else None
            ),
        }
        if task.status == "completed":
            try:
                verified = get_verified_analytics_workflow_result(
                    session,
                    owner,
                    workflow.id,
                    task.task_key,
                )
            except HTTPException as error:
                detail = error.detail
                code = detail.get("code") if isinstance(detail, dict) else None
                operation_result["status"] = (
                    "stale" if isinstance(code, str) and "stale" in code else "unavailable"
                )
                operation_result["error_code"] = code or "analytics_result_unavailable"
                operation_result["reason"] = (
                    detail.get("message")
                    if isinstance(detail, dict)
                    else str(detail)
                )
            else:
                operation_result.update(
                    {
                        "result_reference": {
                            "workflow_id": workflow.id,
                            "task_id": task.task_key,
                            "result_sha256": verified["result_sha256"],
                        },
                        "result": verified["result"],
                        "source_references": verified["source_references"],
                        "provenance": verified["provenance"],
                        "warnings": verified["warnings"],
                        "reason": None,
                    }
                )
        operation_results.append(operation_result)

    statuses = {item["status"] for item in operation_results}
    completed_count = sum(item["status"] == "completed" for item in operation_results)
    if statuses.intersection({"pending", "running"}):
        overall_status = "running"
    elif completed_count == len(operation_results):
        overall_status = "completed"
    elif completed_count:
        overall_status = "partial"
    elif statuses and statuses == {"blocked"}:
        overall_status = "blocked"
    elif statuses and statuses.issubset({"cancelled"}):
        overall_status = "cancelled"
    else:
        overall_status = "failed"
    return {
        "contract_version": 1,
        "plan_id": workflow.id,
        "workflow_id": workflow.id,
        "status": overall_status,
        "limits": {
            "maximum_operations": MAX_ANALYTICS_PLAN_OPERATIONS,
            "maximum_dependency_depth": MAX_ANALYTICS_PLAN_DEPTH,
            "supports_result_handoffs": False,
        },
        "operations": operation_results,
        "error_code": workflow.error_code,
        "completed_at": workflow.completed_at.isoformat() if workflow.completed_at else None,
    }


def _validate_analytics_journey_sources(
    session: SessionLocal,
    owner: Principal,
    operation: str,
    parameters: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    from app.main import (
        EDAReportRequest,
        MultiDatasetReportRequest,
        MultiDatasetSourceRequest,
        _load_multi_dataset_sources,
        _validate_multi_dataset_request,
    )

    if operation == "generate_evidence_report":
        request = MultiDatasetReportRequest.model_validate(parameters)
        try:
            _validate_multi_dataset_request(
                request.sources,
                request.joins,
                request.dimensions,
                request.metrics,
            )
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": getattr(error, "code", "analytics_plan_invalid"),
                    "message": str(error),
                },
            ) from None
        with ExitStack() as cleanup:
            sources = _load_multi_dataset_sources(
                session,
                request.sources,
                owner,
                cleanup,
            )
        dataset_id = sources[0].dataset_id
    elif operation == "generate_eda_evidence_report":
        request = EDAReportRequest.model_validate(parameters)
        _require_dataset_access(session, request.dataset_id, owner)
        dataset_file = (
            session.query(DatasetFile)
            .filter(
                DatasetFile.id == request.file_id,
                DatasetFile.dataset_id == request.dataset_id,
            )
            .one_or_none()
        )
        if dataset_file is None:
            raise HTTPException(status_code=404, detail="Dataset file not found.")
        analysis = (
            session.query(EDAAnalysis)
            .filter(
                EDAAnalysis.id == request.analysis_id,
                EDAAnalysis.dataset_id == request.dataset_id,
                EDAAnalysis.file_id == request.file_id,
            )
            .one_or_none()
        )
        if analysis is None:
            raise HTTPException(status_code=404, detail="EDA analysis not found.")
        if (
            analysis.status not in {"Completed", "PartiallyCompleted"}
            or not isinstance(analysis.result, dict)
            or dataset_file.status != "Ready"
            or dataset_file.normalization_status != "Ready"
            or not isinstance(dataset_file.normalization_result, dict)
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "eda_result_unavailable",
                    "message": "A completed stored EDA result and its normalized source are required.",
                },
            )
        source_record = analysis.result.get("source")
        table_index = analysis.table_index
        tables = dataset_file.normalization_result.get("tables")
        current_table = (
            tables[table_index]
            if isinstance(tables, list) and 0 <= table_index < len(tables)
            else None
        )
        if (
            not isinstance(source_record, dict)
            or not isinstance(current_table, dict)
            or source_record.get("table_index") != table_index
            or source_record.get("artifact_sha256") != current_table.get("sha256")
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "eda_result_stale",
                    "message": "The stored EDA result no longer matches the current normalized source.",
                },
            )
        try:
            provenance = validate_provenance(analysis.provenance)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "eda_provenance_invalid",
                    "message": "The stored EDA provenance could not be verified.",
                },
            ) from None
        if not any(
            item.get("kind") == "normalized_parquet"
            and item.get("dataset_id") == request.dataset_id
            and item.get("file_id") == request.file_id
            and item.get("table_index") == table_index
            and item.get("sha256") == source_record.get("artifact_sha256")
            for item in provenance["inputs"]
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "eda_provenance_mismatch",
                    "message": "The stored EDA result does not match its source provenance.",
                },
            )
        source_request = MultiDatasetSourceRequest(
            alias="source",
            dataset_id=request.dataset_id,
            file_id=request.file_id,
            table_index=table_index,
        )
        with ExitStack() as cleanup:
            sources = _load_multi_dataset_sources(
                session,
                [source_request],
                owner,
                cleanup,
            )
        if sources[0].artifact_sha256 != source_record.get("artifact_sha256"):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "eda_result_stale",
                    "message": "The normalized EDA source changed before execution.",
                },
            )
        dataset_id = request.dataset_id
    else:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "analytics_operation_unsupported",
                "message": "This registered analytics capability is not available in the unified report workflow.",
            },
        )

    source_identity = _tool_source_state_identity(
        session,
        parameters,
        dataset_id,
        owner.id,
    )
    if source_identity is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "analytics_source_unavailable",
                "message": "One or more requested source datasets are unavailable.",
            },
        )
    return source_identity, dataset_id


@router.post("/analytics/executions")
def execute_analytics_journey(request: AnalyticsJourneyRequest, *, owner: AuthenticatedUser):
    registry = ToolRegistry()
    try:
        parameters = registry.validate_workflow_report_parameters(
            request.operation,
            request.parameters,
        )
    except LookupError:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "analytics_operation_unsupported",
                "message": "Choose a registered operation that produces a persisted evidence report.",
            },
        ) from None
    except ValidationError as error:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "analytics_parameters_invalid",
                "message": "The operation parameters do not match its registered schema.",
                "errors": [
                    {
                        "location": list(item["loc"]),
                        "message": item["msg"],
                        "type": item["type"],
                    }
                    for item in error.errors()
                ],
            },
        ) from None

    parameters_json = json.dumps(
        parameters,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    if len(parameters_json.encode("utf-8")) > 4096:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "analytics_parameters_too_large",
                "message": "Analytics parameters exceed the 4096-byte workflow input limit.",
            },
        )

    with SessionLocal() as session:
        try:
            source_identity, dataset_id = _validate_analytics_journey_sources(
                session,
                owner,
                request.operation,
                parameters,
            )
            request_identity = canonical_sha256(
                {
                    "operation": request.operation,
                    "parameters": parameters,
                    "source_identity": source_identity,
                    "owner_user_id": owner.id,
                }
            )
            workflow_id = request_identity[:32]
            workflow = session.get(WorkflowExecution, workflow_id)
            if workflow is None:
                workflow = WorkflowExecution(
                    id=workflow_id,
                    owner_user_id=owner.id,
                    idempotency_key=request_identity,
                    objective=f"Structured analytics: {request.operation}",
                    status="queued",
                    current_step=0,
                    source_scope={"project_id": None, "dataset_id": None},
                    dataset_id=dataset_id,
                )
                session.add(workflow)
                session.commit()
            elif workflow.owner_user_id != owner.id:
                raise HTTPException(status_code=404, detail="Workflow not found.")

            existing_task = (
                session.query(WorkflowTask)
                .filter(WorkflowTask.workflow_id == workflow_id)
                .order_by(WorkflowTask.sequence)
                .first()
            )
            if existing_task is not None:
                if (
                    workflow.status == "completed"
                    and existing_task.status == "completed"
                ):
                    verified_result = get_verified_analytics_workflow_result(
                        session,
                        owner,
                        workflow_id,
                        existing_task.task_key,
                    )
                    return verified_result
                return {
                    "workflow_id": workflow_id,
                    "task_id": existing_task.task_key,
                    "operation": request.operation,
                    "workflow_status": workflow.status,
                    "task_status": existing_task.status,
                    "summary": (
                        existing_task.result_summary.get("summary")
                        if isinstance(existing_task.result_summary, dict)
                        else None
                    ),
                    "error_code": existing_task.error_code,
                    "result": None,
                    "duplicate": True,
                }

            if workflow.status != "queued":
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "analytics_workflow_unavailable",
                        "message": "The existing workflow has no runnable operation; explicit recovery is required where supported.",
                    },
                )
            workflow_id_for_execution = workflow.id
            owner_id_for_execution = owner.id
            execution_context = {
                "project_id": None,
                "dataset_id": None,
                "workflow_id": workflow.id,
                "owner_user_id": owner.id,
                "user_message": "Generate an evidence-backed analytics report for the explicitly supplied data.",
            }
        except HTTPException:
            raise
        except (SQLAlchemyError, OSError) as error:
            session.rollback()
            logger.error(
                "Analytics workflow could not be prepared (%s)",
                type(error).__name__,
            )
            raise HTTPException(
                status_code=503,
                detail="The analytics workflow could not be prepared.",
            ) from None

    def execute_registered_report():
        return registry.execute(
            request.operation,
            parameters,
            context=execution_context,
        )

    raw_output, tool_result, label, task_key = _workflow_tool_scheduler(
        workflow_id_for_execution,
        owner_id_for_execution,
        execution_context,
    )(
        request.operation,
        parameters,
        execute_registered_report,
        idempotent=True,
        max_retries=1,
    )
    del raw_output, label
    if task_key is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": tool_result.error_code or "analytics_task_unavailable",
                "message": tool_result.summary,
            },
        )
    with SessionLocal() as session:
        workflow = session.get(WorkflowExecution, workflow_id_for_execution)
        task = (
            session.query(WorkflowTask)
            .filter(
                WorkflowTask.workflow_id == workflow_id_for_execution,
                WorkflowTask.task_key == task_key,
            )
            .one_or_none()
        )
        if workflow is None or task is None:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "analytics_result_unavailable",
                    "message": "The persisted workflow task could not be retrieved.",
                },
            )
        if workflow.status == "completed" and task.status == "completed":
            return get_verified_analytics_workflow_result(
                session,
                owner,
                workflow_id_for_execution,
                task_key,
            )
        return {
            "workflow_id": workflow.id,
            "task_id": task.task_key,
            "operation": request.operation,
            "workflow_status": workflow.status,
            "task_status": task.status,
            "summary": (
                task.result_summary.get("summary")
                if isinstance(task.result_summary, dict)
                else tool_result.summary
            ),
            "error_code": task.error_code or tool_result.error_code,
            "result": None,
            "duplicate": False,
        }


@router.post(
    "/analytics/plans",
    response_model=AnalyticsPlanResultContract,
)
def execute_analytics_plan(request: AnalyticsPlanRequest, *, owner: AuthenticatedUser):
    registry = ToolRegistry()
    operations, ordered_ids = _validate_analytics_plan(request, registry)
    if len(operations) > MAX_WORKFLOW_TASKS:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "analytics_plan_task_limit",
                "message": "The analytics plan exceeds the existing workflow task limit.",
            },
        )

    with SessionLocal() as session:
        try:
            operation_sources: dict[str, dict[str, Any]] = {}
            task_plan: list[dict[str, Any]] = []
            source_scope_ids: list[int] = []
            for operation in operations:
                source_identity, dataset_id = _validate_analytics_journey_sources(
                    session,
                    owner,
                    operation["operation"],
                    operation["parameters"],
                )
                operation_sources[operation["operation_id"]] = {
                    "identity": source_identity,
                    "dataset_id": dataset_id,
                }
                source_scope_ids.append(dataset_id)
                arguments = operation["parameters"]
                context = {"project_id": None, "dataset_id": None}
                identity = json.dumps(
                    {
                        "tool": operation["operation"],
                        "arguments": arguments,
                        **context,
                        "source_identity": source_identity,
                    },
                    ensure_ascii=False,
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                input_digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
                source_digest = hashlib.sha256(
                    json.dumps(
                        source_identity,
                        ensure_ascii=False,
                        allow_nan=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode("utf-8")
                ).hexdigest()
                source_file_id = arguments.get("file_id")
                if source_file_id is None and isinstance(arguments.get("sources"), list):
                    first_source = next(
                        (
                            source
                            for source in arguments["sources"]
                            if isinstance(source, dict)
                        ),
                        None,
                    )
                    source_file_id = (
                        first_source.get("file_id")
                        if first_source is not None
                        else None
                    )
                task_plan.append(
                    {
                        "task_id": operation["operation_id"],
                        "agent": "registered_tool",
                        "operation": operation["operation"],
                        "depends_on": operation["depends_on"],
                        "status": "pending",
                        "dataset_id": dataset_id,
                        "file_id": source_file_id,
                        "source_fingerprint": source_digest,
                        "input_references": [
                            {"type": "input_identity", "sha256": input_digest},
                            {
                                "type": "tool_arguments",
                                "tool": operation["operation"],
                                "arguments": arguments,
                            },
                            {"type": "input_context", "context": context},
                            *(
                                [
                                    {
                                        "type": "dependency_order",
                                        "task_ids": sorted(
                                            operation["depends_on"]
                                        ),
                                    }
                                ]
                                if operation["depends_on"]
                                else []
                            ),
                        ],
                        "output_references": [],
                        "idempotent": True,
                        "max_retries": 1,
                    }
                )

            ordered_operations = {
                operation["operation_id"]: operation for operation in operations
            }
            identity_payload = {
                "operations": [
                    {
                        **ordered_operations[operation_id],
                        "source_identity": operation_sources[operation_id]["identity"],
                    }
                    for operation_id in ordered_ids
                ],
                "owner_user_id": owner.id,
            }
            request_identity = canonical_sha256(identity_payload)
            workflow_id = request_identity[:32]
            workflow = session.get(WorkflowExecution, workflow_id)
            should_execute = workflow is None
            if workflow is None:
                workflow = WorkflowExecution(
                    id=workflow_id,
                    owner_user_id=owner.id,
                    idempotency_key=request_identity,
                    objective="Execute a bounded evidence report analytics plan.",
                    status="queued",
                    current_step=0,
                    source_scope={"project_id": None, "dataset_id": None},
                    dataset_id=source_scope_ids[0] if source_scope_ids else None,
                )
                session.add(workflow)
                session.flush()
                persist_trace_plan(session, workflow, task_plan)
                session.commit()
            elif workflow.owner_user_id != owner.id:
                raise HTTPException(status_code=404, detail="Workflow not found.")
            elif not session.query(WorkflowTask.id).filter(
                WorkflowTask.workflow_id == workflow_id
            ).first():
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "analytics_plan_unavailable",
                        "message": "The existing workflow has no persisted tasks; explicit recovery is required.",
                    },
                )
            workflow_id_for_execution = workflow.id
            owner_id_for_execution = owner.id
        except HTTPException:
            raise
        except (SQLAlchemyError, WorkflowPlanError, OSError) as error:
            session.rollback()
            logger.error(
                "Analytics plan could not be persisted (%s)",
                type(error).__name__,
            )
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "analytics_plan_persistence_failed",
                    "message": "The analytics plan could not be safely persisted.",
                },
            ) from None

    if should_execute:
        execution_context = {
            "project_id": None,
            "dataset_id": None,
            "workflow_id": workflow_id_for_execution,
            "owner_user_id": owner_id_for_execution,
            "user_message": "Generate an evidence-backed analytics report for the explicitly supplied data.",
        }

        def make_handler(tool_name: str):
            def execute_task(task: WorkflowTask) -> dict[str, Any]:
                task_session = object_session(task)
                if task_session is None:
                    raise WorkflowTaskExecutionError(
                        "analytics_task_session_unavailable",
                        "The persisted operation could not access its workflow session.",
                    )
                workflow = task_session.get(WorkflowExecution, workflow_id_for_execution)
                if workflow is None:
                    raise WorkflowTaskExecutionError(
                        "analytics_workflow_unavailable",
                        "The persisted analytics workflow is unavailable.",
                    )
                if not _workflow_task_input_is_current(
                    task_session,
                    workflow,
                    task,
                ):
                    raise WorkflowTaskExecutionError(
                        "analytics_source_stale",
                        "The operation source or dependency evidence changed before execution.",
                    )
                argument_references = [
                    item
                    for item in task.input_references
                    if isinstance(item, dict)
                    and item.get("type") == "tool_arguments"
                    and item.get("tool") == tool_name
                    and isinstance(item.get("arguments"), dict)
                ]
                if len(argument_references) != 1:
                    raise WorkflowTaskExecutionError(
                        "analytics_input_invalid",
                        "The persisted operation inputs are missing or ambiguous.",
                    )
                _raw, result, label = registry.execute(
                    tool_name,
                    argument_references[0]["arguments"],
                    context=execution_context,
                )
                if result.status != "succeeded":
                    raise WorkflowTaskExecutionError(
                        result.error_code or "analytics_operation_failed",
                        result.summary,
                        retryable=result.retryable,
                    )
                references = list(result.references)
                references.append(
                    {
                        "type": "analytics_workflow_result",
                        "workflow_id": workflow_id_for_execution,
                        "task_id": task.task_key,
                    }
                )
                return {
                    "status": result.status,
                    "summary": result.summary,
                    "data": result.data,
                    "warnings": list(result.warnings),
                    "references": references,
                    "limitations": list(result.limitations),
                    "error_code": result.error_code,
                    "label": label,
                }

            return execute_task

        try:
            with SessionLocal() as session:
                run_persisted_workflow(
                    session,
                    workflow_id_for_execution,
                    {
                        operation: make_handler(operation)
                        for operation in (
                            "generate_evidence_report",
                            "generate_eda_evidence_report",
                        )
                    },
                    max_steps=MAX_ANALYTICS_PLAN_OPERATIONS,
                )
        except (SQLAlchemyError, WorkflowPlanError, LookupError) as error:
            logger.error(
                "Analytics plan execution failed for %s (%s)",
                workflow_id_for_execution,
                type(error).__name__,
            )
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "analytics_plan_execution_unavailable",
                    "message": "The persisted analytics plan could not be completed.",
                },
            ) from None

    with SessionLocal() as session:
        try:
            workflow = (
                session.query(WorkflowExecution)
                .filter(
                    WorkflowExecution.id == workflow_id_for_execution,
                    WorkflowExecution.owner_user_id == owner.id,
                )
                .one_or_none()
            )
            if workflow is None:
                raise HTTPException(status_code=404, detail="Workflow not found.")
            return _analytics_plan_result(session, owner, workflow)
        except HTTPException:
            raise
        except SQLAlchemyError as error:
            logger.error(
                "Analytics plan result retrieval failed (%s)",
                type(error).__name__,
            )
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "analytics_plan_result_unavailable",
                    "message": "The persisted analytics plan result could not be retrieved.",
                },
            ) from None


@router.get(
    "/workflows/{workflow_id}/tasks/{task_key}/analytics-result",
    response_model=AnalyticsWorkflowResultContract,
)
def get_chat_analytics_workflow_result(workflow_id: str, task_key: str, *, owner: AuthenticatedUser):
    if len(workflow_id) != 32 or any(
        character not in "0123456789abcdef" for character in workflow_id
    ):
        raise HTTPException(status_code=404, detail="Workflow not found.")
    if not task_key or len(task_key) > 80:
        raise HTTPException(status_code=404, detail="Workflow task not found.")
    with SessionLocal() as session:
        try:
            return get_verified_analytics_workflow_result(
                session,
                owner,
                workflow_id,
                task_key,
            )
        except HTTPException:
            raise
        except SQLAlchemyError as error:
            logger.error(
                "Analytics workflow result retrieval failed (%s)",
                type(error).__name__,
            )
            raise HTTPException(
                status_code=503,
                detail="The persisted analytics result could not be retrieved.",
            ) from None


def _recover_stream_test_workflow(session, candidate, owner):
    bound_stream_db_waits(session)
    conversation = session.get(Conversation, candidate.conversation_id, with_for_update=True, populate_existing=True)
    if conversation is None or conversation.owner_user_id != owner.id or conversation.history_class != "stream_test":
        raise HTTPException(status_code=404, detail="Workflow not found.")
    if conversation.project_id is not None:
        _require_project_access(session, conversation.project_id, owner)
    if conversation.dataset_id is not None:
        _require_dataset_access(session, conversation.dataset_id, owner)
    workflow = session.get(WorkflowExecution, candidate.id, with_for_update=True, populate_existing=True)
    if workflow is None or workflow.owner_user_id != owner.id or workflow.conversation_id != conversation.id:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    if workflow.dataset_id is not None:
        _require_dataset_access(session, workflow.dataset_id, owner)
    now = _utcnow()
    if workflow.status in {"running", "queued"}:
        if workflow.updated_at > now - timedelta(seconds=MAX_RECOVERY_AGE_SECONDS):
            raise HTTPException(status_code=409, detail={"code": "workflow_not_stale"})
        workflow.stream_finalization_status = "processing"
        workflow.stream_finalization_attempt_count = (workflow.stream_finalization_attempt_count or 0) + 1
        workflow.status = "cancelled"
        workflow.error_code = "stream_test_cancelled"
        workflow.completed_at = now
    if conversation.processing_token == workflow.idempotency_key:
        _clear_stream_processing(conversation)
    session.commit()
    scope = dict(workflow.source_scope or {})
    receipt = dict(scope.get("stream_budget") or {})
    if receipt:
        measured_usage = UsageMetadata(
            input_tokens=(
                receipt.get("measured_input_tokens")
                if isinstance(receipt.get("measured_input_tokens"), int)
                and not isinstance(receipt.get("measured_input_tokens"), bool)
                else None
            ),
            output_tokens=(
                receipt.get("measured_output_tokens")
                if isinstance(receipt.get("measured_output_tokens"), int)
                and not isinstance(receipt.get("measured_output_tokens"), bool)
                else None
            ),
        )
        dispatch_state = workflow.stream_dispatch_state or "dispatch_unknown"
        dispatched = dispatch_state not in {
            "reserved",
            "rejected_before_dispatch",
        }
        basis_override = (
            "no_dispatch" if dispatch_state == "rejected_before_dispatch"
            else "measured" if measured_usage.input_tokens is not None and measured_usage.output_tokens is not None
            else "partially_measured" if measured_usage.input_tokens is not None or measured_usage.output_tokens is not None
            else "estimated_allowance"
        )
        try:
            settle_stream_generation(
                owner.id,
                workflow.id,
                measured_usage,
                dispatched=dispatched,
                basis_override=basis_override,
                dispatch_state=dispatch_state,
            )
            with SessionLocal.begin() as finalization:
                final_workflow = finalization.get(WorkflowExecution, workflow.id, with_for_update=True)
                if final_workflow is not None:
                    final_workflow.stream_finalization_status = "completed"
                    final_workflow.stream_finalization_completed_at = _utcnow()
        except ProviderError as error:
            with SessionLocal.begin() as finalization:
                final_workflow = finalization.get(WorkflowExecution, workflow.id, with_for_update=True)
                if final_workflow is not None:
                    final_workflow.stream_finalization_status = "retryable_failure"
                    final_workflow.stream_finalization_last_error = error.code
    return {
        "workflow_id": workflow.id, "status": workflow.status, "error_code": workflow.error_code,
        "recovery": {"recovered": [], "reused": [], "invalidated": [], "not_replayed": []},
    }


@router.get("/conversations/{conversation_id}/requests/{request_id}/status")
def get_chat_request_status(conversation_id: int, request_id: str, *, owner: AuthenticatedUser):
    from app.agent.request_admission import _owned
    from app.models import Dashboard

    with SessionLocal() as session:
        _owned(session, conversation_id, owner)
        workflows = session.query(WorkflowExecution).filter_by(
            conversation_id=conversation_id, owner_user_id=owner.id,
        ).order_by(WorkflowExecution.created_at.desc())
        key = hashlib.sha256(request_id.encode()).hexdigest()
        for workflow in workflows:
            scope = workflow.source_scope or {}
            if scope.get("request_graph_version") != 1 or key not in scope.get("submissions", {}):
                continue
            keys = {task_key for (task_key,) in session.query(WorkflowTask.task_key).filter_by(
                workflow_id=workflow.id, status="completed",
            ).all()}
            dashboard_keys = keys & {"request:dashboard:committed", "request:dashboard:result", "request:dashboard:candidates"}
            successful_dashboard_keys = set()
            if dashboard_keys:
                artifacts = session.query(WorkflowTask.task_key, WorkflowTask.result_summary).filter(
                    WorkflowTask.workflow_id == workflow.id, WorkflowTask.task_key.in_(dashboard_keys),
                )
                for task_key, summary in artifacts:
                    payload = (summary or {}).get("data") or {}
                    outcome = payload.get("outcome", payload)
                    if outcome.get("status") == "completed":
                        successful_dashboard_keys.add(task_key)
            stage = workflow.status
            if workflow.status == "running":
                if "request:dashboard:committed" in successful_dashboard_keys:
                    stage = "dashboard_persisted"
                elif "request:dashboard:result" in successful_dashboard_keys:
                    stage = "dashboard_validated"
                elif "request:dashboard:candidates" in successful_dashboard_keys:
                    stage = "dashboard_candidates_ready"
                elif not keys:
                    stage = "admitted"
            dashboard_id = (scope.get("dashboard_revision") or {}).get("dashboard_id")
            if dashboard_id is None and "request:dashboard:committed" in successful_dashboard_keys:
                saved = session.query(Dashboard.id).filter_by(id=workflow.id, owner_user_id=owner.id).first()
                dashboard_id = saved[0] if saved else None
            return {"conversation_id": conversation_id, "request_id": request_id,
                    "workflow_id": workflow.id, "stage": stage,
                    "dashboard_id": dashboard_id}
        raise HTTPException(404, "Request has not been admitted.")


@router.post("/workflows/{workflow_id}/recover")
def recover_chat_workflow(workflow_id: str, *, owner: AuthenticatedUser):
    with SessionLocal() as request_session:
        candidate = request_session.query(WorkflowExecution).filter_by(id=workflow_id, owner_user_id=owner.id).one_or_none()
        is_request_graph = candidate is not None and (candidate.source_scope or {}).get("request_graph_version") == 1
    if is_request_graph:
        from app.agent.request_admission import recover_durable_workflow
        saver = get_initialized_postgres_checkpoint_saver()
        if saver is None:
            raise HTTPException(503, "PostgreSQL request checkpointing is not initialized.")
        return recover_durable_workflow(workflow_id, owner, SessionLocal, saver)
    if len(workflow_id) != 32 or any(
        character not in "0123456789abcdef" for character in workflow_id
    ):
        raise HTTPException(status_code=404, detail="Workflow not found.")

    with SessionLocal() as session:
        try:
            candidate = session.query(WorkflowExecution).filter(
                WorkflowExecution.id == workflow_id, WorkflowExecution.owner_user_id == owner.id,
            ).one_or_none()
            if candidate is not None and candidate.conversation_id is not None:
                conversation = session.get(Conversation, candidate.conversation_id)
                if conversation is not None and conversation.history_class == "stream_test":
                    return _recover_stream_test_workflow(session, candidate, owner)
            workflow = (
                session.query(WorkflowExecution)
                .filter(
                    WorkflowExecution.id == workflow_id,
                    WorkflowExecution.owner_user_id == owner.id,
                )
                .with_for_update()
                .populate_existing()
                .one_or_none()
            )
            if workflow is None:
                raise HTTPException(status_code=404, detail="Workflow not found.")
            if workflow.conversation_id is not None:
                conversation = session.get(Conversation, workflow.conversation_id)
                if conversation is None or conversation.owner_user_id != owner.id or conversation.history_class != "normal":
                    raise HTTPException(status_code=404, detail="Workflow not found.")
                if conversation.project_id is not None:
                    _require_project_access(session, conversation.project_id, owner)
                if conversation.dataset_id is not None:
                    _require_dataset_access(session, conversation.dataset_id, owner)
            if workflow.dataset_id is not None:
                _require_dataset_access(session, workflow.dataset_id, owner)

            if workflow.status in {"completed", "cancelled"}:
                return {
                    "workflow_id": workflow.id,
                    "status": workflow.status,
                    "recovery": {
                        "recovered": [],
                        "reused": [],
                        "invalidated": [],
                        "not_replayed": [],
                    },
                }

            now = _utcnow()
            stale_before = now - timedelta(seconds=MAX_RECOVERY_AGE_SECONDS)
            if workflow.updated_at > stale_before:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "workflow_not_stale",
                        "message": "The workflow is still within its active execution lease.",
                    },
                )

            recovery_context = {
                "project_id": (
                    workflow.source_scope.get("project_id")
                    if isinstance(workflow.source_scope, dict)
                    else None
                ),
                "dataset_id": (
                    workflow.source_scope.get("dataset_id")
                    if isinstance(workflow.source_scope, dict)
                    else None
                ),
                "conversation_id": workflow.conversation_id,
                "workflow_id": workflow.id,
                "owner_user_id": owner.id,
                "user_message": workflow.objective,
            }
            registry = ToolRegistry()
            registered_tools = {
                item.get("function", {}).get("name")
                for item in registry.provider_schemas(context=recovery_context)
                if isinstance(item, dict)
                and isinstance(item.get("function"), dict)
            }
            handlers: dict[str, Callable[[WorkflowTask], dict[str, Any]]] = {}
            for task in workflow.tasks:
                if (
                    not task.idempotent
                    or task.task_type not in registered_tools
                    or registry.is_engine_operation(task.task_type)
                ):
                    continue

                def execute_recovered_tool(
                    persisted_task: WorkflowTask,
                    *,
                    selected_registry: ToolRegistry = registry,
                    selected_context: dict[str, Any] = recovery_context,
                ) -> dict[str, Any]:
                    argument_refs = [
                        item
                        for item in persisted_task.input_references
                        if isinstance(item, dict)
                        and item.get("type") == "tool_arguments"
                        and item.get("tool") == persisted_task.task_type
                    ]
                    if len(argument_refs) != 1 or not isinstance(
                        argument_refs[0].get("arguments"), dict
                    ):
                        raise WorkflowPlanError(
                            "Stored recovery arguments are missing or ambiguous."
                        )
                    if persisted_task.task_type in {
                        "generate_evidence_report",
                        "generate_eda_evidence_report",
                    }:
                        task_session = object_session(persisted_task)
                        if task_session is None:
                            raise WorkflowPlanError(
                                "The recovered task has no active workflow session."
                            )
                        recovered_workflow = task_session.get(
                            WorkflowExecution,
                            persisted_task.workflow_id,
                        )
                        if recovered_workflow is None or not _workflow_task_input_is_current(
                            task_session,
                            recovered_workflow,
                            persisted_task,
                        ):
                            raise WorkflowPlanError(
                                "A recovered analytics task source is stale."
                            )
                    _raw, result, _label = selected_registry.execute(
                        persisted_task.task_type,
                        argument_refs[0]["arguments"],
                        context=selected_context,
                    )
                    if result.status != "succeeded":
                        raise RuntimeError("Recovered tool execution failed.")
                    references = list(result.references)
                    if persisted_task.task_type in {
                        "generate_evidence_report",
                        "generate_eda_evidence_report",
                    }:
                        references.append(
                            {
                                "type": "analytics_workflow_result",
                                "workflow_id": persisted_task.workflow_id,
                                "task_id": persisted_task.task_key,
                            }
                        )
                    return {
                        "status": result.status,
                        "summary": result.summary,
                        "data": result.data,
                        "warnings": list(result.warnings),
                        "references": references,
                        "limitations": list(result.limitations),
                        "error_code": result.error_code,
                    }

                handlers[task.task_type] = execute_recovered_tool

            handlers.update(
                _specialist_recovery_handlers(
                    session,
                    workflow,
                    registry,
                    recovery_context,
                )
            )
            requires_conversation_continuation = (
                workflow.error_code == "specialist_recovery_requires_continuation"
            )
            workflow, recovery = recover_persisted_workflow(
                session,
                workflow.id,
                handlers,
                _workflow_task_input_is_current,
                stale_before=stale_before,
                max_steps=MAX_WORKFLOW_TASKS,
            )
            completed_engine_task_references = {
                task.task_key
                for task in workflow.tasks
                if task.agent == "deterministic_bi_engine"
                and task.status == "completed"
            }
            session.commit()
            resumed_graph_state = (
                resume_interrupted_specialist_graph(
                    workflow_id=workflow.id,
                    owner_user_id=owner.id,
                    account_owner_id=owner.id,
                    dataset_id=workflow.dataset_id,
                    context=recovery_context,
                    workflow_scheduler=_workflow_tool_scheduler(
                        workflow.id,
                        owner.id,
                        recovery_context,
                    ),
                    checkpointer=get_initialized_postgres_checkpoint_saver(),
                    completed_engine_task_references=completed_engine_task_references,
                )
                if workflow.dataset_id is not None
                else None
            )
            specialist_graph_recovery = (
                {
                    "resumed": True,
                    "execution_status": resumed_graph_state.get(
                        "execution_status"
                    ),
                    "error_code": resumed_graph_state.get("error_code"),
                }
                if resumed_graph_state is not None
                else None
            )
            session.refresh(workflow)
            if specialist_graph_recovery is not None:
                workflow.status = "partial"
                workflow.error_code = "specialist_recovery_requires_continuation"
                workflow.completed_at = _utcnow()
                session.commit()
            elif workflow.status == "completed" and (
                requires_conversation_continuation
                or any(
                    task.task_key in recovery["recovered"]
                    and task.agent
                    in {
                        "data_intelligence",
                        "analytics_modelling",
                        "insights_visualization",
                    }
                    for task in workflow.tasks
                )
            ):
                workflow.status = "partial"
                workflow.error_code = "specialist_recovery_requires_continuation"
                workflow.completed_at = _utcnow()
                session.commit()
            session.refresh(workflow)
            response = {
                "workflow_id": workflow.id,
                "status": workflow.status,
                "error_code": workflow.error_code,
                "recovery": recovery,
            }
            if specialist_graph_recovery is not None:
                response["specialist_graph"] = specialist_graph_recovery
            return response
        except HTTPException:
            raise
        except ProviderError as error:
            session.rollback()
            logger.error(
                "Workflow graph recovery provider failed for %s (%s)",
                workflow_id,
                error.code,
            )
            raise HTTPException(
                status_code=503,
                detail="The interrupted specialist workflow could not be resumed.",
            ) from None
        except (SQLAlchemyError, WorkflowPlanError, LookupError, ValueError) as error:
            session.rollback()
            logger.error(
                "Workflow recovery failed for %s (%s)",
                workflow_id,
                type(error).__name__,
            )
            raise HTTPException(
                status_code=500,
                detail="Workflow recovery could not be completed.",
            ) from None
