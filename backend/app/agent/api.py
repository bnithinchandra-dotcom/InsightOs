from __future__ import annotations

import hashlib
import json
import logging
from contextlib import ExitStack
from collections.abc import Callable
from dataclasses import replace
from typing import Annotated, Literal
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, ValidationError
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import object_session

from app.agent.config import (
    MAX_HISTORY_MESSAGES,
    MAX_USER_MESSAGE_CHARS,
    get_agent_settings,
)
from app.agent.slim_orchestrator import tool_operation_identity
from app.agent.checkpointer import get_initialized_postgres_checkpoint_saver
from app.agent.data_cleaning import clean_chat_dataset
from app.agent.contracts import (
    AgentOutcome,
    CapabilityStatus,
    ProviderError,
    ToolResult,
    UsageMetadata,
)
from app.agent.providers import OllamaProvider, create_provider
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
from app.database import SessionLocal
from app.provenance import canonical_sha256, validate_provenance
from app.models import (
    Conversation,
    ConversationMessage,
    Dataset,
    DatasetFile,
    EDAAnalysis,
    Project,
    User,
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
    owner: User,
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
        if conversation is None:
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


def _require_workspace_owner(session: SessionLocal) -> User:
    """Resolve the single trusted local workspace user for protected operations."""
    users = session.query(User).order_by(User.id.asc()).limit(2).all()
    if not users:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "workspace_profile_required",
                "message": "Create a local workspace profile before using protected workspace data.",
            },
        )
    if len(users) > 1:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "authentication_required",
                "message": "Authentication is required to choose a project owner.",
            },
        )
    return users[0]


def _require_project_access(session, project_id: int, owner: User) -> Project | None:
    project = session.get(Project, project_id)
    if project is None or project.user_id != owner.id:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def _require_dataset_access(session, dataset_id: int, owner: User) -> Dataset | None:
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    project = session.get(Project, dataset.project_id)
    if project is None or project.user_id != owner.id:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ConversationCreateRequest(StrictRequest):
    title: StrictStr | None = Field(default=None, max_length=160)
    project_id: StrictInt | None = Field(default=None, gt=0)
    dataset_id: StrictInt | None = Field(default=None, gt=0)


class UserMessageRequest(StrictRequest):
    content: StrictStr = Field(min_length=1, max_length=MAX_USER_MESSAGE_CHARS)
    dashboard_context: StrictStr | None = Field(default=None, min_length=1, max_length=4000)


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


def _safe_title(value: str | None) -> str:
    if value is None or not value.strip():
        return "New conversation"
    return value.strip()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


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
        return {
            "provider": "none",
            "status": "not_configured",
            "model": None,
            "message": "Configure Ollama or an OpenAI-compatible model to use the assistant. Deterministic data APIs remain available.",
            "capabilities": capabilities,
            "provider_capabilities": capabilities,
            "model_identity": None,
            "limits": {
                "max_output_tokens": settings.max_output_tokens,
                "context_window_tokens": None,
            },
            "runtime_version": None,
        }
    missing = not settings.model or (
        settings.provider == "openai_compatible" and not settings.api_key
    )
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
def get_chat_provider_status():
    return _provider_status()


@router.post(
    "/conversations",
    status_code=status.HTTP_201_CREATED,
    response_model=ConversationSummaryResponse,
)
def create_conversation(payload: ConversationCreateRequest):
    with SessionLocal() as session:
        try:
            owner = _require_workspace_owner(session)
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
                title=_safe_title(payload.title),
                project_id=project_id,
                dataset_id=payload.dataset_id,
            )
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
):
    with SessionLocal() as session:
        try:
            _require_workspace_owner(session)
            conversations = (
                session.query(Conversation)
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


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
)
def get_conversation(
    conversation_id: Annotated[int, Path(gt=0)],
    limit: int = Query(default=MAX_MESSAGES_PER_CONVERSATION, ge=1, le=MAX_MESSAGES_PER_CONVERSATION),
    offset: int = Query(default=0, ge=0),
):
    with SessionLocal() as session:
        try:
            owner = _require_workspace_owner(session)
            conversation = session.get(Conversation, conversation_id)
            if conversation is None:
                raise HTTPException(status_code=404, detail="Conversation not found.")
            if conversation.project_id is not None:
                _require_project_access(session, conversation.project_id, owner)
            if conversation.dataset_id is not None:
                _require_dataset_access(session, conversation.dataset_id, owner)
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
def send_conversation_message(
    conversation_id: Annotated[int, Path(gt=0)],
    payload: UserMessageRequest,
):
    content = payload.content.strip()
    if not content:
        raise HTTPException(
            status_code=422,
            detail="Message content cannot be blank.",
        )

    user_message: ConversationMessage
    history: list[dict[str, Any]]
    context: dict[str, Any]
    processing_token = str(uuid4())
    with SessionLocal() as session:
        try:
            owner = _require_workspace_owner(session)
            conversation = (
                session.query(Conversation)
                .filter(Conversation.id == conversation_id)
                .with_for_update()
                .one_or_none()
            )
            if conversation is None:
                raise HTTPException(status_code=404, detail="Conversation not found.")
            if conversation.project_id is not None:
                _require_project_access(session, conversation.project_id, owner)
            if conversation.dataset_id is not None:
                _require_dataset_access(session, conversation.dataset_id, owner)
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
            scoped_file_id = None
            if conversation.dataset_id is not None:
                file_ids = (
                    session.query(DatasetFile.id)
                    .filter(
                        DatasetFile.dataset_id == conversation.dataset_id,
                        DatasetFile.status == "Ready",
                    )
                    .limit(2)
                    .all()
                )
                if len(file_ids) == 1:
                    scoped_file_id = file_ids[0][0]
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
            next_sequence = (
                session.query(func.max(ConversationMessage.sequence))
                .filter(ConversationMessage.conversation_id == conversation_id)
                .scalar()
                or 0
            ) + 1
            user_message = ConversationMessage(
                conversation_id=conversation_id,
                sequence=next_sequence,
                role="user",
                content=content,
            )
            session.add(user_message)
            session.flush()
            workflow_id = uuid4().hex
            workflow = WorkflowExecution(
                id=workflow_id,
                owner_user_id=owner.id,
                conversation_id=conversation.id,
                dataset_id=conversation.dataset_id,
                idempotency_key=processing_token,
                objective=content,
                status="running",
                current_step=0,
                source_scope={
                    "project_id": conversation.project_id,
                    "dataset_id": conversation.dataset_id,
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
            raise HTTPException(
                status_code=500,
                detail="Message could not be saved.",
            ) from None

    try:
        cleaning = (
            clean_chat_dataset(content, context["dataset_id"], context["file_id"])
            if payload.dashboard_context is None else None
        )
        outcome = cleaning or execute_agent_request(
            user_message=content,
            history=history,
            context=context,
            workflow_scheduler=_workflow_tool_scheduler(
                context["workflow_id"],
                context["owner_user_id"],
                context,
            ),
            checkpointer=get_initialized_postgres_checkpoint_saver(),
        )
        metadata = public_outcome_metadata(outcome)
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

    with SessionLocal() as session:
        try:
            conversation = (
                session.query(Conversation)
                .filter(Conversation.id == conversation_id)
                .with_for_update()
                .one_or_none()
            )
            if conversation is None:
                raise HTTPException(status_code=404, detail="Conversation not found.")
            if conversation.processing_token != processing_token:
                interrupted = session.get(WorkflowExecution, context["workflow_id"])
                if interrupted is not None and interrupted.status == "running":
                    interrupted.status = "cancelled"
                    interrupted.error_code = "response_superseded"
                    interrupted.completed_at = _utcnow()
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

            workflow.source_scope = workflow_scope
            if task_statuses or workflow.error_code in {
                "workflow_task_persistence_failed",
                "workflow_task_execution_failed",
            } or pending_clarification_result is not None:
                metadata["execution_status"] = workflow_status
                if workflow.error_code and metadata.get("error_code") is None:
                    metadata["error_code"] = workflow.error_code
                assistant_message.metadata_json = metadata
            workflow.status = workflow_status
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
            return {
                "conversation": _conversation_summary(conversation),
                "user_message": _message_response(user_message),
                "assistant_message": _message_response(assistant_message),
                "execution_status": metadata["execution_status"],
                "workflow_id": workflow.id,
                "tool_activities": metadata["tool_activities"],
                "structured_results": metadata["structured_results"],
                "warnings": metadata["warnings"],
                "error_code": metadata["error_code"],
            }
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
def get_chat_workflow(workflow_id: str):
    if len(workflow_id) != 32 or any(
        character not in "0123456789abcdef" for character in workflow_id
    ):
        raise HTTPException(status_code=404, detail="Workflow not found.")
    with SessionLocal() as session:
        try:
            owner = _require_workspace_owner(session)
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
                if conversation is None:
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
def get_chat_analytics_capabilities():
    with SessionLocal() as session:
        _require_workspace_owner(session)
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
    owner: User,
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
    owner: User,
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
def execute_analytics_journey(request: AnalyticsJourneyRequest):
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
            owner = _require_workspace_owner(session)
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
        owner = _require_workspace_owner(session)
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
def execute_analytics_plan(request: AnalyticsPlanRequest):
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
            owner = _require_workspace_owner(session)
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
            owner = _require_workspace_owner(session)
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
def get_chat_analytics_workflow_result(workflow_id: str, task_key: str):
    if len(workflow_id) != 32 or any(
        character not in "0123456789abcdef" for character in workflow_id
    ):
        raise HTTPException(status_code=404, detail="Workflow not found.")
    if not task_key or len(task_key) > 80:
        raise HTTPException(status_code=404, detail="Workflow task not found.")
    with SessionLocal() as session:
        try:
            owner = _require_workspace_owner(session)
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


@router.post("/workflows/{workflow_id}/recover")
def recover_chat_workflow(workflow_id: str):
    if len(workflow_id) != 32 or any(
        character not in "0123456789abcdef" for character in workflow_id
    ):
        raise HTTPException(status_code=404, detail="Workflow not found.")

    with SessionLocal() as session:
        try:
            owner = _require_workspace_owner(session)
            workflow = (
                session.query(WorkflowExecution)
                .filter(
                    WorkflowExecution.id == workflow_id,
                    WorkflowExecution.owner_user_id == owner.id,
                )
                .with_for_update()
                .one_or_none()
            )
            if workflow is None:
                raise HTTPException(status_code=404, detail="Workflow not found.")
            if workflow.conversation_id is not None:
                conversation = session.get(Conversation, workflow.conversation_id)
                if conversation is None:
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
