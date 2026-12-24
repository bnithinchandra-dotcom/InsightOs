from __future__ import annotations

import json
import hashlib
import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

from app.agent.claim_validation import validate_claim_envelope
from app.agent.claim_validation import validate_handoff_identity
from app.agent.contracts import (
    AgentExecutionStatus,
    AgentOutcome,
    ToolActivity,
    ToolResult,
    UsageMetadata,
)
from app.agent.tools import (
    ToolRegistry,
    single_dataset_grouped_aggregation_requested,
    single_source_analysis_requested,
)


INSPECTION_CONTRACT_VERSION = 1
MAX_READ_ATTEMPTS = 2
MAX_ORCHESTRATION_STEPS = 6
_INSPECTION_TERMS = {
    "rows": re.compile(r"\b(rows?|records?)\b", re.IGNORECASE),
    "columns": re.compile(r"\b(columns?|fields?)\b", re.IGNORECASE),
    "missing": re.compile(r"\b(missing|null|empty)\b", re.IGNORECASE),
    "types": re.compile(r"\b(types?|schema|data\s+types?)\b", re.IGNORECASE),
    "duplicates": re.compile(r"\bduplicates?|duplicate\s+rows?\b", re.IGNORECASE),
}
_DATASET_OVERVIEW = re.compile(
    r"(?:describe|summari[sz]e)(?:\s+about)?\s+"
    r"(?:(?:my|this|the|given|selected)\s+)?(?:dataset|data|file)[.!?]?",
    re.IGNORECASE,
)
_USER_SUPPLIED_PROFILE_COUNTS = re.compile(
    r"(?=.*\bprofile\b)(?=.*\b\d+\s+rows?\b)(?=.*\b\d+\s+columns?\b)",
    re.IGNORECASE | re.DOTALL,
)
_UNSUPPORTED_ANALYTICS = re.compile(
    r"\b(top\s+\d+|sum|total|highest|lowest|trend|forecast|predict|"
    r"prediction|correlation|average|mean|median|anomal(?:y|ies)|"
    r"invalid|suspicious)\b",
    re.IGNORECASE,
)
_EXPLICIT_ENGINE_REQUEST = re.compile(
    r"\b(?:generate|create|make|build|run|perform|execute|calculate|compute)\b"
    r".{0,60}\b(?:monthly\s+)?forecast(?:ing)?\b|"
    r"\b(?:normalize|normalise|run|perform|execute|calculate|compute|analy[sz]e|"
    r"check)\b.{0,60}\b(?:normalization|normalisation|eda|exploratory(?:\s+data\s+analysis)?|"
    r"quality|distribution|statistics|histogram|correlation)\b|"
    r"\b(?:normalize|normalise)\b",
    re.IGNORECASE,
)
_COLUMN_NAMED = re.compile(
    r"\b(?:column|field)\s+(?:named\s+)?[\"']?([A-Za-z_][A-Za-z0-9_.-]*)",
    re.IGNORECASE,
)
_COLUMN_SUFFIX = re.compile(
    r"\b([A-Za-z_][A-Za-z0-9_.-]*)\s+(?:column|field)\b",
    re.IGNORECASE,
)
_COLUMN_TARGET = re.compile(
    r"\b(?:in|for|of)\s+(?:(?:the|my|this|that)\s+)?([A-Za-z_][A-Za-z0-9_.-]*)",
    re.IGNORECASE,
)
_COLUMN_STOP_WORDS = {
    "this",
    "that",
    "the",
    "given",
    "dataset",
    "file",
    "table",
    "data",
    "values",
    "value",
    "columns",
    "fields",
    "rows",
    "records",
    "all",
    "each",
    "duplicate",
    "duplicates",
    "invalid",
    "missing",
    "null",
    "empty",
    "type",
    "types",
    "contains",
    "contain",
    "have",
    "with",
    "and",
}
_RETRYABLE_TOOL_ERRORS = {
    "tool_execution_failed",
    "task_execution_failed",
    "http_500",
    "http_503",
}


class HandoffContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal[1]
    task_id: StrictStr = Field(min_length=32, max_length=32)
    phase: StrictStr
    role: StrictStr
    status: Literal[
        "completed",
        "partial",
        "failed",
        "blocked",
        "unsupported",
        "skipped",
    ]
    dataset_id: StrictInt | None
    file_id: StrictInt | None
    retry_count: StrictInt = Field(ge=0, le=MAX_READ_ATTEMPTS - 1)
    step: StrictInt = Field(ge=1, le=MAX_ORCHESTRATION_STEPS)
    evidence_references: list[dict[str, Any]]
    summary: StrictStr = Field(max_length=1000)


class WorkflowTaskContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    task_id: StrictStr = Field(min_length=1, max_length=80)
    agent: StrictStr = Field(min_length=1, max_length=64)
    operation: StrictStr = Field(min_length=1, max_length=128)
    depends_on: list[StrictStr] = Field(max_length=8)
    status: Literal[
        "pending",
        "running",
        "completed",
        "partial",
        "failed",
        "blocked",
        "skipped",
        "unsupported",
    ]
    dataset_id: StrictInt | None
    file_id: StrictInt | None
    source_fingerprint: StrictStr | None = None
    input_references: list[dict[str, Any]]
    output_references: list[dict[str, Any]]


@dataclass(frozen=True)
class _InspectionIntent:
    requested_facts: tuple[str, ...]
    unsupported: bool = False
    target_column: str | None = None
    unsupported_topics: tuple[str, ...] = ()


@dataclass(frozen=True)
class _GroupedAggregationIntent:
    operation: Literal["count", "sum"]
    table_index: int
    dimension_column: str
    metric_column: str | None


@dataclass(frozen=True)
class _SingleSourceIntent:
    operation: str
    table_index: int
    column: str | None = None
    limit: int | None = None


def _single_source_plan(message: str, handoff: dict[str, Any]) -> tuple[_SingleSourceIntent | None, str | None]:
    tables = handoff.get("tables")
    if not isinstance(tables, list) or len(tables) != 1:
        return None, "Select a file containing exactly one table."
    table = tables[0]
    columns = table.get("columns")
    table_index = table.get("table_index")
    if not isinstance(columns, list) or type(table_index) is not int:
        return None, "The selected table schema is unavailable."
    lower = message.casefold()
    if re.search(r"\b(?:missing|null|empty)\b", lower):
        operation = "missing"
    elif re.search(r"\bduplicate", lower):
        operation = "duplicates"
    elif re.search(r"\b(?:top|frequency|frequencies|most frequent(?:ly)?|distribution)\b", lower):
        operation = "distribution"
    elif re.search(r"\b(?:per month|by month|each month|monthly)\b", lower):
        operation = "monthly_count"
    elif re.search(r"\b(?:date range|earliest date|latest date)\b", lower):
        operation = "date_range"
    elif re.search(r"\b(?:average|mean)\b", lower):
        operation = "average"
    elif re.search(r"\b(?:minimum|min)\b", lower):
        operation = "minimum"
    elif re.search(r"\b(?:maximum|max)\b", lower):
        operation = "maximum"
    elif re.search(r"\b(?:sum|total)\b", lower):
        operation = "sum"
    elif re.search(r"\b(?:overview|structure|schema|columns?|data types?|summari[sz]e|describe)\b", lower):
        operation = "overview"
    else:
        return None, "Specify a supported single-source analytical question."
    needs_column = operation in {
        "sum", "average", "minimum", "maximum", "distribution",
        "date_range", "monthly_count",
    }
    matched = [
        item for item in columns
        if isinstance(item, dict) and isinstance(item.get("name"), str)
        and _contains_column_reference(message, item["name"])
    ]
    column = None
    if needs_column:
        if len(matched) != 1:
            if operation in {"date_range", "monthly_count"} and not matched:
                date_columns = [
                    item for item in columns
                    if isinstance(item, dict)
                    and isinstance(item.get("physical_types"), list)
                    and item["physical_types"]
                    and all(
                        isinstance(kind, str)
                        and (kind.casefold().startswith(("date32", "date64", "timestamp")) or kind.casefold() in {"date", "datetime"})
                        for kind in item["physical_types"]
                    )
                ]
                if len(date_columns) == 1:
                    matched = date_columns
            if len(matched) != 1:
                return None, "Name exactly one unambiguous column for this analysis."
        column = matched[0]["name"]
        if operation in {"sum", "average", "minimum", "maximum"} and not _is_numeric_profile_column(matched[0]):
            return None, f"Column {column!r} is not a verified numeric column."
        if operation in {"date_range", "monthly_count"}:
            physical_types = matched[0].get("physical_types")
            if (
                not isinstance(physical_types, list)
                or not physical_types
                or not all(
                    isinstance(kind, str)
                    and (kind.casefold().startswith(("date32", "date64", "timestamp")) or kind.casefold() in {"date", "datetime"})
                    for kind in physical_types
                )
            ):
                return None, f"Column {column!r} is not a verified date-like column."
    limit = None
    if operation == "distribution":
        numeric = re.search(r"\btop\s+(-?\d+)\b", lower)
        word = re.search(r"\btop\s+(zero|one|two|three|four|five|six|seven|eight|nine|ten)\b", lower)
        if numeric:
            limit = int(numeric.group(1))
        elif word:
            limit = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                     "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}[word.group(1)]
        else:
            limit = 10
        if not 1 <= limit <= 100:
            return None, "Top-N must be between 1 and 100."
    return _SingleSourceIntent(operation, table_index, column, limit), None


def _column_tokens(value: str) -> tuple[str, ...]:
    tokens = re.findall(r"[a-z0-9]+", value.casefold())
    def singular(token: str) -> str:
        if token.endswith("ies") and len(token) > 4:
            return token[:-3] + "y"
        if token.endswith("es") and token[:-2].endswith(("s", "x", "z", "ch", "sh")):
            return token[:-2]
        if token.endswith("s") and len(token) > 3 and not token.endswith(("ss", "us")):
            return token[:-1]
        return token
    return tuple(singular(token) for token in tokens)


def _contains_column_reference(text: str, column_name: str) -> bool:
    text_tokens = _column_tokens(text)
    column_tokens = _column_tokens(column_name)
    return bool(column_tokens) and any(
        text_tokens[index : index + len(column_tokens)] == column_tokens
        for index in range(len(text_tokens) - len(column_tokens) + 1)
    )


def _is_numeric_profile_column(column: dict[str, Any]) -> bool:
    physical_types = column.get("physical_types")
    numeric_types = {
        "decimal",
        "double",
        "float",
        "integer",
        "int",
        "long",
        "number",
        "numeric",
        "real",
    }
    return (
        isinstance(physical_types, list)
        and bool(physical_types)
        and all(
            isinstance(value, str) and value.casefold() in numeric_types
            for value in physical_types
        )
    )


def _grouped_aggregation_plan(
    message: str,
    handoff: dict[str, Any],
) -> tuple[_GroupedAggregationIntent | None, str | None]:
    tables = handoff.get("tables")
    if not isinstance(tables, list) or len(tables) != 1:
        return None, "Select a file containing exactly one table for grouped analysis."
    table = tables[0]
    columns = table.get("columns") if isinstance(table, dict) else None
    if not isinstance(columns, list):
        return None, "The selected table schema is unavailable for grouped analysis."

    marker = re.search(r"\b(?:for\s+each|each|by|per)\b", message, re.IGNORECASE)
    if marker is None:
        return None, "Specify one category column to group by."
    group_text = message[marker.end() :]
    group_text = re.split(
        r"\b(?:across|over|where|using|including)\b|[?!;]",
        group_text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    grouped_columns = [
        column
        for column in columns
        if isinstance(column, dict)
        and isinstance(column.get("name"), str)
        and _contains_column_reference(group_text, column["name"])
    ]
    if len(grouped_columns) != 1:
        return None, "Name exactly one category column to group by."

    prefix = message[: marker.start()]
    if re.search(r"\bsum\b", message, re.IGNORECASE):
        operation: Literal["count", "sum"] = "sum"
    elif re.search(
        r"\b(?:how\s+many|count|number\s+of)\b",
        message,
        re.IGNORECASE,
    ):
        operation = "count"
    elif re.search(r"\btotal\b", message, re.IGNORECASE):
        operation = "sum"
    else:
        return None, "Only grouped row counts and sums are supported in this chat path."

    metric_column = None
    if operation == "sum":
        numeric_columns = [
            column
            for column in columns
            if isinstance(column, dict)
            and isinstance(column.get("name"), str)
            and column["name"] != grouped_columns[0]["name"]
            and _is_numeric_profile_column(column)
            and _contains_column_reference(prefix, column["name"])
        ]
        if len(numeric_columns) != 1:
            return None, "Name exactly one numeric column to sum."
        metric_column = numeric_columns[0]["name"]

    table_index = table.get("table_index")
    if (
        not isinstance(table_index, int)
        or isinstance(table_index, bool)
        or table_index < 0
    ):
        return None, "The selected table index is unavailable."
    return (
        _GroupedAggregationIntent(
            operation=operation,
            table_index=table_index,
            dimension_column=grouped_columns[0]["name"],
            metric_column=metric_column,
        ),
        None,
    )


def _validate_grouped_aggregation_result(
    data: Any,
    *,
    intent: _GroupedAggregationIntent,
    dataset_id: int,
    file_id: int,
    source_fingerprint: str,
    row_count: int,
) -> bool:
    if not isinstance(data, dict):
        return False
    sources = data.get("input_sources")
    if not isinstance(sources, list) or len(sources) != 1:
        return False
    source = sources[0]
    if (
        not isinstance(source, dict)
        or source.get("alias") != "selected"
        or type(source.get("dataset_id")) is not int
        or source["dataset_id"] != dataset_id
        or type(source.get("file_id")) is not int
        or source["file_id"] != file_id
        or type(source.get("table_index")) is not int
        or source["table_index"] != intent.table_index
        or source.get("source_sha256") != source_fingerprint
        or type(source.get("row_count")) is not int
        or source["row_count"] != row_count
        or data.get("dimensions")
        != [f"selected.{intent.dimension_column}"]
        or data.get("join_evidence") != []
        or type(data.get("joined_row_count")) is not int
        or data["joined_row_count"] != row_count
        or type(data.get("group_count")) is not int
        or not re.fullmatch(r"[a-f0-9]{64}", str(data.get("execution_fingerprint", "")))
    ):
        return False

    metric_name = (
        "rows"
        if intent.operation == "count"
        else f"sum_{intent.metric_column}"
    )
    expected_metric = {
        "name": metric_name,
        "operation": intent.operation,
        "column": (
            None
            if intent.metric_column is None
            else f"selected.{intent.metric_column}"
        ),
    }
    if data.get("metrics") != [expected_metric]:
        return False
    results = data.get("results")
    evidence = data.get("result_evidence")
    if (
        not isinstance(results, list)
        or not isinstance(evidence, list)
        or len(results) != len(evidence)
        or data["group_count"] != len(results)
    ):
        return False

    total_group_rows = 0
    dimension_key = f"selected.{intent.dimension_column}"
    for result, evidence_row in zip(results, evidence):
        if (
            not isinstance(result, dict)
            or set(result) != {dimension_key, metric_name}
            or not isinstance(evidence_row, dict)
            or set(evidence_row)
            != {dimension_key, "group_row_count", "metrics"}
        ):
            return False
        dimension_value = result.get(dimension_key)
        if (
            dimension_value is not None
            and not isinstance(dimension_value, (str, int, float, bool))
        ):
            return False
        if isinstance(dimension_value, float) and not math.isfinite(dimension_value):
            return False
        group_rows = evidence_row.get("group_row_count")
        metric_evidence = evidence_row.get("metrics")
        value = result.get(metric_name)
        if (
            evidence_row.get(dimension_key) != dimension_value
            or not isinstance(group_rows, int)
            or isinstance(group_rows, bool)
            or group_rows < 0
            or not isinstance(metric_evidence, list)
            or len(metric_evidence) != 1
            or not isinstance(metric_evidence[0], dict)
            or set(metric_evidence[0])
            != {"name", "value", "valid_count", "missing_count"}
        ):
            return False
        item = metric_evidence[0]
        valid_count = item.get("valid_count")
        missing_count = item.get("missing_count")
        if (
            item.get("name") != metric_name
            or item.get("value") != value
            or not isinstance(valid_count, int)
            or isinstance(valid_count, bool)
            or not isinstance(missing_count, int)
            or isinstance(missing_count, bool)
            or valid_count < 0
            or missing_count < 0
            or valid_count + missing_count != group_rows
        ):
            return False
        if intent.operation == "count":
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value != group_rows
                or valid_count != group_rows
                or missing_count != 0
            ):
                return False
        elif value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or isinstance(value, float) and not math.isfinite(value)
        ):
            return False
        elif intent.operation == "sum" and (valid_count == 0) != (value is None):
            return False
        total_group_rows += group_rows
    return total_group_rows == row_count


def _format_grouped_aggregation(
    data: dict[str, Any],
    intent: _GroupedAggregationIntent,
    row_count: int,
) -> str:
    dimension_key = f"selected.{intent.dimension_column}"
    metric_name = "rows" if intent.operation == "count" else f"sum_{intent.metric_column}"
    label = (
        f"Row counts by {intent.dimension_column}"
        if intent.operation == "count"
        else f"All-row sum of {intent.metric_column} by {intent.dimension_column}"
    )
    if not data["results"]:
        return f"{label} across {row_count} rows: no groups were present."
    entries = []
    for result, evidence in zip(data["results"], data["result_evidence"]):
        group_value = result[dimension_key]
        metric_evidence = evidence["metrics"][0]
        value = result[metric_name]
        rendered_group = "missing/null" if group_value is None else group_value
        if intent.operation == "sum" and value is None:
            rendered = (
                f"{rendered_group}: unavailable "
                f"({metric_evidence['missing_count']} missing or nonnumeric values)"
            )
        elif intent.operation == "sum" and metric_evidence["missing_count"]:
            rendered = (
                f"{rendered_group}: {value} "
                f"({metric_evidence['valid_count']} valid; "
                f"{metric_evidence['missing_count']} missing or nonnumeric)"
            )
        else:
            rendered = f"{rendered_group}: {value}"
        entries.append(rendered)
    return f"{label} across {row_count} rows: " + "; ".join(entries)


def _target_column(message: str) -> str | None:
    match = _COLUMN_NAMED.search(message)
    if match is None:
        match = _COLUMN_SUFFIX.search(message)
    if match is None:
        match = _COLUMN_TARGET.search(message)
    if match is None:
        return None
    value = match.group(1).strip(" .,:;!?\"'")
    return value if value.casefold() not in _COLUMN_STOP_WORDS else None


def _inspection_intent(message: str) -> _InspectionIntent | None:
    if _DATASET_OVERVIEW.fullmatch(message.strip()):
        return _InspectionIntent(("rows", "columns", "types", "missing"))
    facts = tuple(
        name
        for name, pattern in _INSPECTION_TERMS.items()
        if pattern.search(message)
    )
    if facts:
        unsupported_topics = (
            ("semantic_invalid_value_detection",)
            if re.search(r"\b(invalid|suspicious)\b", message, re.IGNORECASE)
            else ()
        )
        return _InspectionIntent(
            facts,
            target_column=_target_column(message),
            unsupported_topics=unsupported_topics,
        )
    if _UNSUPPORTED_ANALYTICS.search(message):
        return _InspectionIntent((), unsupported=True)
    return None


def _stage(
    *,
    task_id: str,
    phase: str,
    role: str,
    status: str,
    dataset_id: int | None,
    file_id: int | None = None,
    retry_count: int = 0,
    step: int,
    summary: str,
    evidence_references: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return HandoffContract.model_validate(
        {
            "contract_version": INSPECTION_CONTRACT_VERSION,
            "task_id": task_id,
            "phase": phase,
            "role": role,
            "status": status,
            "dataset_id": dataset_id,
            "file_id": file_id,
            "retry_count": retry_count,
            "step": step,
            "evidence_references": evidence_references or [],
            "summary": summary,
        }
    ).model_dump(mode="json")


def _trace_result(
    *,
    task_id: str,
    dataset_id: int | None,
    status: str,
    stages: list[dict[str, Any]],
    summary: str,
) -> dict[str, Any]:
    return {
        "tool": "orchestration_trace",
        "status": "succeeded" if status == "completed" else status,
        "summary": summary,
        "data": {
            "contract_version": INSPECTION_CONTRACT_VERSION,
            "task_id": task_id,
            "dataset_id": dataset_id,
            "outcome": status,
            "max_steps": MAX_ORCHESTRATION_STEPS,
            "max_read_attempts": MAX_READ_ATTEMPTS,
            "stages": stages,
        },
        "warnings": [],
        "references": [],
        "limitations": [
            "The trace is written to durable task records after request execution; intermediate checkpoints are not created."
        ],
    }


def build_engine_workflow_trace(
    *,
    engine_result: dict[str, Any],
    dataset_id: int | None,
    file_id: int | None,
    workflow_id: str,
    conversation_id: int | None,
) -> tuple[dict[str, Any], bool]:
    task_id = workflow_id
    tool_name = engine_result.get("tool")
    result_status = engine_result.get("status")
    data = engine_result.get("data")
    data = data if isinstance(data, dict) else {}
    agent1_inspection = data.get("agent1_inspection")
    agent1_inspection = (
        agent1_inspection if isinstance(agent1_inspection, dict) else {}
    )
    agent1_model_result = data.get("agent1_model_result")
    agent1_model_result = (
        agent1_model_result if isinstance(agent1_model_result, dict) else {}
    )
    agent2_model_result = data.get("agent2_model_result")
    agent2_model_result = (
        agent2_model_result if isinstance(agent2_model_result, dict) else {}
    )
    inspected_file = agent1_inspection.get("file")
    inspected_file = inspected_file if isinstance(inspected_file, dict) else {}
    summary = engine_result.get("summary")
    summary = summary if isinstance(summary, str) else "The engine returned no summary."

    source_matches = (
        isinstance(dataset_id, int)
        and not isinstance(dataset_id, bool)
        and isinstance(file_id, int)
        and not isinstance(file_id, bool)
        and data.get("dataset_id") == dataset_id
        and data.get("file_id") == file_id
        and agent1_inspection.get("status") == "completed"
        and agent1_inspection.get("dataset_id") == dataset_id
        and agent1_inspection.get("file_id") == file_id
        and agent1_model_result.get("status") == "completed"
    )
    if tool_name == "run_eda_analysis":
        result = data.get("result")
        source = result.get("source") if isinstance(result, dict) else None
        source_matches = (
            source_matches
            and isinstance(source, dict)
            and source.get("dataset_id") == dataset_id
            and source.get("file_id") == file_id
        )

    engine_status = data.get("status")
    is_success = result_status == "succeeded"
    is_partial = is_success and engine_status == "PartiallyCompleted"
    verified = (
        is_success
        and source_matches
        and agent2_model_result.get("status") == "approved"
    )
    workflow_status = (
        "failed"
        if not is_success or not source_matches
        else "partial"
        if is_partial
        else "completed"
    )
    evidence_references = [
        item
        for item in engine_result.get("references", [])
        if isinstance(item, dict)
    ] if isinstance(engine_result.get("references"), list) else []
    evidence_references.append(
        {
            "type": "engine_result",
            "tool": tool_name if isinstance(tool_name, str) else "unknown",
            "dataset_id": dataset_id,
            "file_id": file_id,
            "result_id": data.get("id"),
        }
    )
    inspection_references = [
        item
        for item in engine_result.get("references", [])
        if isinstance(item, dict)
        and item.get("type") == "dataset_file_inspection"
    ] if isinstance(engine_result.get("references"), list) else []
    tables = inspected_file.get("tables")
    table_count = len(tables) if isinstance(tables, list) else 0
    inspected_filename = inspected_file.get("filename")
    profile = agent1_inspection.get("profile")
    profile_available = isinstance(profile, dict)
    inspection_succeeded = (
        agent1_inspection.get("status") == "completed"
        and agent1_inspection.get("dataset_id") == dataset_id
        and agent1_inspection.get("file_id") == file_id
        and agent1_model_result.get("status") == "completed"
    )
    engine_succeeded = is_success and source_matches
    verification_status = (
        "completed"
        if verified and not is_partial
        else "partial"
        if verified
        else "blocked"
    )
    data_findings = (
        f"Inspected {inspected_filename} with {table_count} normalized table(s); "
        f"stored profile {'was available' if profile_available else 'was not available'}."
        if isinstance(inspected_filename, str)
        else "Inspected selected file status and available stored profile metadata."
    )

    stages = [
        _stage(
            task_id=task_id,
            phase="planning",
            role="planner_coordinator",
            status="completed",
            dataset_id=dataset_id,
            file_id=file_id,
            step=1,
            summary=f"Dispatched the explicitly requested registered operation: {tool_name}.",
        ),
        _stage(
            task_id=task_id,
            phase="data_understanding",
            role="data_intelligence",
            status="completed" if inspection_succeeded else "failed",
            dataset_id=dataset_id,
            file_id=file_id,
            step=2,
            summary=(data_findings if inspection_succeeded else
                "The selected file inspection or engine output did not verify dataset/file identity."),
            evidence_references=inspection_references,
        ),
        _stage(
            task_id=task_id,
            phase="analytics",
            role="analytics_modelling",
            status=(
                "failed"
                if not is_success
                or not source_matches
                or agent2_model_result.get("status") != "approved"
                else "partial"
                if is_partial
                else "completed"
            ),
            dataset_id=dataset_id,
            file_id=file_id,
            step=3,
            summary=summary[:1000],
            evidence_references=evidence_references,
        ),
        _stage(
            task_id=task_id,
            phase="verification",
            role="verification",
            status=(
                "completed"
                if verified and not is_partial
                else "partial"
                if verified
                else "blocked"
            ),
            dataset_id=dataset_id,
            file_id=file_id,
            step=4,
            summary=(
                "Verified the engine result against the selected data scope."
                if verified
                else "No successful claim was accepted because execution or scope validation failed."
            ),
            evidence_references=evidence_references,
        ),
        _stage(
            task_id=task_id,
            phase="presentation",
            role="insights_visualization",
            status="completed" if verified else "skipped",
            dataset_id=dataset_id,
            file_id=file_id,
            step=5,
            summary=(
                "Prepared the response from the validated structured engine result."
                if verified
                else "Presentation was skipped because verification did not succeed."
            ),
            evidence_references=evidence_references,
        ),
    ]
    trace = _trace_result(
        task_id=task_id,
        dataset_id=dataset_id,
        status=workflow_status,
        stages=stages,
        summary=(
            "The registered engine workflow completed."
            if workflow_status == "completed"
            else "The registered engine workflow returned a partial result."
            if workflow_status == "partial"
            else "The registered engine workflow failed validation or execution."
        ),
    )
    trace["data"]["conversation_id"] = conversation_id
    trace["data"]["file_id"] = file_id
    candidate_fingerprint = agent1_inspection.get("source_fingerprint")
    source_fingerprint = (
        candidate_fingerprint
        if isinstance(candidate_fingerprint, str) and len(candidate_fingerprint) <= 128
        else None
    )
    trace["data"]["source_identity"] = {
        "dataset_id": dataset_id,
        "file_id": file_id,
        "source_fingerprint": source_fingerprint,
    }
    execution_plan = [
        {
            "task_id": f"{task_id}:plan",
            "agent": "planner_coordinator",
            "operation": "dispatch_explicit_engine_request",
            "depends_on": [],
            "status": "completed",
            "dataset_id": dataset_id,
            "file_id": file_id,
            "source_fingerprint": source_fingerprint,
            "input_references": [],
            "output_references": inspection_references,
        },
        {
            "task_id": f"{task_id}:inspect",
            "agent": "data_intelligence",
            "operation": "inspect_selected_file",
            "depends_on": [f"{task_id}:plan"],
            "status": "completed" if inspection_succeeded else "failed",
            "dataset_id": dataset_id,
            "file_id": file_id,
            "source_fingerprint": source_fingerprint,
            "input_references": [],
            "output_references": inspection_references,
        },
        {
            "task_id": f"{task_id}:engine",
            "agent": "analytics_modelling",
            "operation": tool_name,
            "depends_on": [f"{task_id}:inspect"],
            "status": (
                "completed"
                if engine_succeeded and not is_partial
                else "partial"
                if engine_succeeded
                else "failed"
            ),
            "dataset_id": dataset_id,
            "file_id": file_id,
            "source_fingerprint": source_fingerprint,
            "input_references": inspection_references,
            "output_references": evidence_references,
        },
        {
            "task_id": f"{task_id}:verify",
            "agent": "verification",
            "operation": "validate_source_identity",
            "depends_on": [f"{task_id}:engine"],
            "status": verification_status,
            "dataset_id": dataset_id,
            "file_id": file_id,
            "source_fingerprint": source_fingerprint,
            "input_references": evidence_references,
            "output_references": evidence_references if verified else [],
        },
        {
            "task_id": f"{task_id}:present",
            "agent": "insights_visualization",
            "operation": "format_verified_engine_result",
            "depends_on": [f"{task_id}:verify"],
            "status": "completed" if verified else "skipped",
            "dataset_id": dataset_id,
            "file_id": file_id,
            "source_fingerprint": source_fingerprint,
            "input_references": evidence_references if verified else [],
            "output_references": [],
        },
    ]
    trace["data"]["execution_plan"] = [
        WorkflowTaskContract.model_validate(task).model_dump(mode="json")
        for task in execution_plan
    ]
    return trace, verified


def _outcome(
    *,
    status: AgentExecutionStatus,
    text: str,
    task_id: str,
    dataset_id: int | None,
    stages: list[dict[str, Any]],
    warnings: tuple[str, ...] = (),
    error_code: str | None = None,
    activities: tuple[ToolActivity, ...] = (),
    structured_results: tuple[dict[str, Any], ...] = (),
    source_identity: dict[str, Any] | None = None,
) -> AgentOutcome:
    trace = _trace_result(
        task_id=task_id,
        dataset_id=dataset_id,
        status=status,
        stages=stages,
        summary=text,
    )
    if source_identity is not None:
        trace["data"]["source_identity"] = source_identity
    return AgentOutcome(
        status=status,
        assistant_text=text,
        activities=activities,
        structured_results=structured_results + (trace,),
        warnings=warnings,
        usage=UsageMetadata(),
        error_code=error_code,
    )


def _execute_read(
    registry: ToolRegistry,
    tool_name: str,
    arguments: dict[str, Any],
    context: dict[str, Any],
    workflow_scheduler: Callable[..., tuple[str, ToolResult, str, str | None]] | None = None,
    depends_on: list[str] | None = None,
) -> tuple[ToolResult, str, int, str | None]:
    if workflow_scheduler is not None:
        _output, result, label, task_key = workflow_scheduler(
            tool_name,
            arguments,
            lambda: registry.execute(
                tool_name,
                arguments,
                context=context,
            ),
            idempotent=True,
            max_retries=MAX_READ_ATTEMPTS - 1,
            depends_on=depends_on,
        )
        return result, label, 0, task_key
    attempts = 0
    while attempts < MAX_READ_ATTEMPTS:
        attempts += 1
        _output, result, label = registry.execute(
            tool_name,
            arguments,
            context=context,
        )
        if (
            result.status != "failed"
            or result.error_code not in _RETRYABLE_TOOL_ERRORS
            or attempts == MAX_READ_ATTEMPTS
        ):
            return result, label, attempts - 1, None
    raise RuntimeError("Bounded read operation did not produce a result.")


def _claim(
    *,
    claim_type: str,
    dataset_id: int,
    file_id: int,
    handoff_id: str,
    claim_key: str,
    value: Any,
    unit: str | None,
    denominator: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "claim_type": claim_type,
        "dataset_id": dataset_id,
        "file_id": file_id,
        "claim_key": claim_key,
        "value": value,
        "unit": unit,
        "denominator": denominator,
        "evidence_reference": {
            "handoff_id": handoff_id,
            "dataset_id": dataset_id,
            "file_id": file_id,
        },
    }


def _claims_for_intent(
    intent: _InspectionIntent,
    handoff: dict[str, Any],
) -> list[dict[str, Any]]:
    dataset_id = handoff["dataset_id"]
    file_id = handoff["file_id"]
    handoff_id = handoff["handoff_id"]
    claims: list[dict[str, Any]] = []
    for table in handoff["tables"]:
        table_index = table["table_index"]
        if "rows" in intent.requested_facts:
            claims.append(
                _claim(
                    claim_type="count",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    handoff_id=handoff_id,
                    claim_key=f"table[{table_index}].row_count",
                    value=table["row_count"],
                    unit="rows",
                )
            )
        if "columns" in intent.requested_facts:
            claims.append(
                _claim(
                    claim_type="count",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    handoff_id=handoff_id,
                    claim_key=f"table[{table_index}].column_count",
                    value=table["column_count"],
                    unit="columns",
                )
            )
        for column_index, column in enumerate(table["columns"]):
            if (
                intent.target_column is not None
                and column["name"].casefold() != intent.target_column.casefold()
            ):
                continue
            denominator = {"unit": "rows", "count": table["row_count"]}
            if "missing" in intent.requested_facts:
                claims.append(
                    _claim(
                        claim_type="count",
                        dataset_id=dataset_id,
                        file_id=file_id,
                        handoff_id=handoff_id,
                        claim_key=(
                            f"column[{table_index},{column_index}]."
                            "missing_value_count"
                        ),
                        value=column["missing_value_count"],
                        unit="values",
                        denominator=denominator,
                    )
                )
            if "types" in intent.requested_facts:
                claims.append(
                    _claim(
                        claim_type="schema_type",
                        dataset_id=dataset_id,
                        file_id=file_id,
                        handoff_id=handoff_id,
                        claim_key=f"column[{table_index},{column_index}].physical_types",
                        value=column["physical_types"],
                        unit=None,
                    )
                )
        if "duplicates" in intent.requested_facts and table[
            "duplicate_row_count_exact"
        ]:
            claims.append(
                _claim(
                    claim_type="count",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    handoff_id=handoff_id,
                    claim_key=f"table[{table_index}].duplicate_row_count",
                    value=table["duplicate_row_count"],
                    unit="rows",
                    denominator={"unit": "rows", "count": table["row_count"]},
                )
            )
    return claims


def _execute_grouped_aggregation(
    *,
    message: str,
    handoff: dict[str, Any],
    dataset_id: int,
    file_id: int,
    task_id: str,
    registry: ToolRegistry,
    context: dict[str, Any],
    workflow_scheduler: Callable[..., tuple[str, ToolResult, str, str | None]] | None,
    depends_on: list[str] | None,
    activities: tuple[ToolActivity, ...],
    structured_results: tuple[dict[str, Any], ...],
    stages: list[dict[str, Any]],
) -> AgentOutcome:
    intent, clarification = _grouped_aggregation_plan(message, handoff)
    if intent is None:
        stages.extend(
            [
                _stage(
                    task_id=task_id,
                    phase="analytics",
                    role="analytics_modelling",
                    status="blocked",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    step=4,
                    summary="The grouped request needs an unambiguous supported column selection.",
                ),
                _stage(
                    task_id=task_id,
                    phase="presentation",
                    role="insights_visualization",
                    status="completed",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    step=MAX_ORCHESTRATION_STEPS,
                    summary="Asked for the missing or ambiguous analysis parameter.",
                ),
            ]
        )
        return _outcome(
            status="blocked",
            text=clarification or "Clarify the grouped analysis request.",
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            error_code="grouped_aggregation_clarification_required",
            activities=activities,
            structured_results=structured_results,
            source_identity={
                "dataset_id": dataset_id,
                "file_id": file_id,
                "source_fingerprint": handoff.get("source_sha256"),
            },
        )

    table = handoff["tables"][intent.table_index]
    row_count = table["row_count"]
    source_fingerprint = handoff.get("source_sha256")
    if not isinstance(source_fingerprint, str) or not re.fullmatch(
        r"[a-f0-9]{64}", source_fingerprint
    ):
        stages.extend(
            [
                _stage(
                    task_id=task_id,
                    phase="analytics",
                    role="analytics_modelling",
                    status="blocked",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    step=4,
                    summary="The source fingerprint is unavailable for verified analytics.",
                ),
                _stage(
                    task_id=task_id,
                    phase="presentation",
                    role="insights_visualization",
                    status="completed",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    step=MAX_ORCHESTRATION_STEPS,
                    summary="Reported that a verified source identity is required.",
                ),
            ]
        )
        return _outcome(
            status="blocked",
            text="The selected dataset file has no verified source fingerprint for grouped analysis.",
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            error_code="analytics_source_identity_unavailable",
            activities=activities,
            structured_results=structured_results,
        )

    metric_name = (
        "rows"
        if intent.operation == "count"
        else f"sum_{intent.metric_column}"
    )
    arguments = {
        "sources": [
            {
                "alias": "selected",
                "dataset_id": dataset_id,
                "file_id": file_id,
                "table_index": intent.table_index,
            }
        ],
        "joins": [],
        "dimensions": [
            {"alias": "selected", "column": intent.dimension_column}
        ],
        "metrics": [
            {
                "name": metric_name,
                "operation": intent.operation,
                "column": (
                    None
                    if intent.metric_column is None
                    else {
                        "alias": "selected",
                        "column": intent.metric_column,
                    }
                ),
            }
        ],
    }
    analysis_result, analysis_label, retries, _analysis_task_key = _execute_read(
        registry,
        "analyze_multiple_datasets",
        arguments,
        context,
        workflow_scheduler,
        depends_on=depends_on,
    )
    analysis_activity = ToolActivity(
        "analyze_multiple_datasets",
        analysis_label,
        "succeeded" if analysis_result.status == "succeeded" else "failed",
        analysis_result.summary,
        analysis_result.references,
        analysis_result.warnings,
    )
    all_activities = activities + (analysis_activity,)
    if analysis_result.status != "succeeded":
        stages.extend(
            [
                _stage(
                    task_id=task_id,
                    phase="analytics",
                    role="analytics_modelling",
                    status="failed",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    retry_count=retries,
                    step=4,
                    summary=analysis_result.summary,
                ),
                _stage(
                    task_id=task_id,
                    phase="presentation",
                    role="insights_visualization",
                    status="skipped",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    step=MAX_ORCHESTRATION_STEPS,
                    summary="No grouped result was presented because analysis failed.",
                ),
            ]
        )
        return _outcome(
            status="failed",
            text="The requested grouped analysis could not be completed.",
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            warnings=(analysis_result.summary, *analysis_result.warnings),
            error_code=analysis_result.error_code or "grouped_analytics_failed",
            activities=all_activities,
            structured_results=structured_results
            + (
                {
                    "tool": "analyze_multiple_datasets",
                    "status": "failed",
                    "summary": analysis_result.summary,
                    "warnings": list(analysis_result.warnings),
                    "references": list(analysis_result.references),
                    "error_code": analysis_result.error_code,
                },
            ),
        )

    if not _validate_grouped_aggregation_result(
        analysis_result.data,
        intent=intent,
        dataset_id=dataset_id,
        file_id=file_id,
        source_fingerprint=source_fingerprint,
        row_count=row_count,
    ):
        stages.extend(
            [
                _stage(
                    task_id=task_id,
                    phase="analytics",
                    role="analytics_modelling",
                    status="completed",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    step=4,
                    summary="The deterministic grouped operation returned a result.",
                ),
                _stage(
                    task_id=task_id,
                    phase="verification",
                    role="verification",
                    status="failed",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    step=5,
                    summary="The grouped result did not match the selected source and request.",
                ),
                _stage(
                    task_id=task_id,
                    phase="presentation",
                    role="insights_visualization",
                    status="skipped",
                    dataset_id=dataset_id,
                    file_id=file_id,
                    step=MAX_ORCHESTRATION_STEPS,
                    summary="No unverified grouped values were presented.",
                ),
            ]
        )
        return _outcome(
            status="partial",
            text="The grouped analytics result could not be verified against the selected dataset file.",
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            error_code="grouped_analytics_result_invalid",
            activities=all_activities,
            structured_results=structured_results
            + (
                {
                    "tool": "analyze_multiple_datasets",
                    "status": "failed",
                    "summary": "The deterministic result did not match the selected source and request.",
                    "error_code": "grouped_analytics_result_invalid",
                },
            ),
        )

    result_data = analysis_result.data
    result_fingerprint = result_data["execution_fingerprint"]
    evidence_reference = {
        "dataset_id": dataset_id,
        "file_id": file_id,
        "source_sha256": source_fingerprint,
        "execution_fingerprint": result_fingerprint,
    }
    stages.extend(
        [
            _stage(
                task_id=task_id,
                phase="analytics",
                role="analytics_modelling",
                status="completed",
                dataset_id=dataset_id,
                file_id=file_id,
                retry_count=retries,
                step=4,
                summary="The requested grouped metrics were computed by the deterministic analytics engine.",
                evidence_references=[evidence_reference],
            ),
            _stage(
                task_id=task_id,
                phase="verification",
                role="verification",
                status="completed",
                dataset_id=dataset_id,
                file_id=file_id,
                step=5,
                summary="The grouped result matches the selected dataset, file, table, and metric request.",
                evidence_references=[evidence_reference],
            ),
            _stage(
                task_id=task_id,
                phase="presentation",
                role="insights_visualization",
                status="completed",
                dataset_id=dataset_id,
                file_id=file_id,
                step=MAX_ORCHESTRATION_STEPS,
                summary="Presented only verified deterministic grouped values.",
                evidence_references=[evidence_reference],
            ),
        ]
    )
    analysis_record = {
        "tool": "analyze_multiple_datasets",
        "status": "succeeded",
        "summary": analysis_result.summary,
        "data": result_data,
        "warnings": list(analysis_result.warnings),
        "references": list(analysis_result.references),
        "limitations": list(analysis_result.limitations),
    }
    validation_record = {
        "tool": "grouped_analytics_validator",
        "status": "succeeded",
        "summary": "The result's source identity, operation, metric, group counts, and evidence counts match the request.",
        "data": {"source": evidence_reference},
        "warnings": [],
        "references": [],
        "limitations": [],
    }
    return _outcome(
        status="completed",
        text=_format_grouped_aggregation(result_data, intent, row_count),
        task_id=task_id,
        dataset_id=dataset_id,
        stages=stages,
        warnings=analysis_result.warnings,
        activities=all_activities,
        structured_results=structured_results + (analysis_record, validation_record),
        source_identity={
            "dataset_id": dataset_id,
            "file_id": file_id,
            "source_fingerprint": source_fingerprint,
            "execution_fingerprint": result_fingerprint,
        },
    )


def _execute_single_source_analysis(
    *,
    message: str,
    handoff: dict[str, Any],
    dataset_id: int,
    file_id: int,
    task_id: str,
    registry: ToolRegistry,
    context: dict[str, Any],
    workflow_scheduler: Callable[..., tuple[str, ToolResult, str, str | None]] | None,
    depends_on: list[str] | None,
    activities: tuple[ToolActivity, ...],
    structured_results: tuple[dict[str, Any], ...],
    stages: list[dict[str, Any]],
) -> AgentOutcome:
    intent, clarification = _single_source_plan(message, handoff)
    if intent is None:
        return _outcome(
            status="blocked", text=clarification or "Clarify the analysis request.",
            task_id=task_id, dataset_id=dataset_id, stages=stages,
            error_code="single_source_clarification_required",
            activities=activities, structured_results=structured_results,
        )
    table = handoff["tables"][0]
    row_count = table.get("row_count")
    source_fingerprint = handoff.get("source_sha256")
    if type(row_count) is not int or not isinstance(source_fingerprint, str) or not re.fullmatch(r"[a-f0-9]{64}", source_fingerprint):
        return _outcome(
            status="blocked", text="Verified source identity and row count are required.",
            task_id=task_id, dataset_id=dataset_id, stages=stages,
            error_code="analytics_source_identity_unavailable",
            activities=activities, structured_results=structured_results,
        )
    arguments = {
        "source": {"alias": "selected", "dataset_id": dataset_id, "file_id": file_id, "table_index": intent.table_index},
        "operation": intent.operation, "column": intent.column, "limit": intent.limit,
    }
    analysis, label, retries, _key = _execute_read(
        registry, "analyze_single_source", arguments, context,
        workflow_scheduler, depends_on=depends_on,
    )
    all_activities = activities + (
        ToolActivity(
            "analyze_single_source", label,
            "succeeded" if analysis.status == "succeeded" else "failed",
            analysis.summary, analysis.references, analysis.warnings,
        ),
    )
    if analysis.status != "succeeded":
        return _outcome(
            status="failed", text="The requested analysis could not be completed.",
            task_id=task_id, dataset_id=dataset_id, stages=stages,
            error_code=analysis.error_code or "single_source_analysis_failed",
            activities=all_activities, structured_results=structured_results,
        )
    data = analysis.data
    valid = isinstance(data, dict)
    if valid:
        sources = data.get("input_sources")
        valid = (
            isinstance(sources, list) and len(sources) == 1
            and isinstance(sources[0], dict)
            and sources[0] == {
                "alias": "selected", "dataset_id": dataset_id, "file_id": file_id,
                "table_index": intent.table_index, "source_sha256": source_fingerprint,
                "row_count": row_count,
            }
            and data.get("operation") == intent.operation
            and data.get("column") == intent.column
            and data.get("limit") == intent.limit
            and isinstance(data.get("result"), dict)
        )
    if valid:
        fingerprint = data.get("execution_fingerprint")
        payload = {key: value for key, value in data.items() if key != "execution_fingerprint"}
        try:
            calculated = hashlib.sha256(json.dumps(payload, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        except (TypeError, ValueError, OverflowError):
            calculated = None
        valid = isinstance(fingerprint, str) and fingerprint == calculated
    if valid:
        result = data["result"]
        nonnegative = lambda value: type(value) is int and 0 <= value <= row_count
        percentage = lambda value: type(value) in {int, float} and math.isfinite(value) and 0 <= value <= 100
        if intent.operation == "overview":
            observed = [item.get("name") for item in table.get("columns", [])]
            valid = (
                result.get("column_count") == len(observed)
                and isinstance(result.get("columns"), list)
                and [item.get("name") for item in result["columns"] if isinstance(item, dict)] == observed
            )
        elif intent.operation == "missing":
            observed = [item.get("name") for item in table.get("columns", [])]
            entries = result.get("columns")
            valid = (
                isinstance(entries, list)
                and [item.get("column") for item in entries if isinstance(item, dict)] == observed
                and all(
                    nonnegative(item.get("count"))
                    and percentage(item.get("percentage"))
                    and math.isclose(item["percentage"], 100 * item["count"] / row_count if row_count else 0)
                    for item in entries
                )
            )
        elif intent.operation == "duplicates":
            valid = (
                nonnegative(result.get("count"))
                and percentage(result.get("percentage"))
                and math.isclose(result["percentage"], 100 * result["count"] / row_count if row_count else 0)
                and result.get("definition") == "rows beyond the first occurrence"
            )
        elif intent.operation in {"sum", "average", "minimum", "maximum"}:
            value = result.get("value")
            valid_count = result.get("valid_count")
            missing_count = result.get("missing_count")
            valid = (
                nonnegative(valid_count) and nonnegative(missing_count)
                and valid_count + missing_count == row_count
                and ((value is None) == (valid_count == 0))
                and (value is None or type(value) in {int, float} and math.isfinite(value))
            )
        elif intent.operation == "distribution":
            entries = result.get("values")
            valid = (
                isinstance(entries, list) and len(entries) <= intent.limit
                and nonnegative(result.get("null_count"))
                and result.get("denominator") == row_count
                and all(
                    isinstance(item, dict) and nonnegative(item.get("count"))
                    and percentage(item.get("percentage"))
                    and math.isclose(item["percentage"], 100 * item["count"] / row_count if row_count else 0)
                    for item in entries
                )
                and sum(item["count"] for item in entries) + result["null_count"] <= row_count
            )
        elif intent.operation == "date_range":
            valid = (
                nonnegative(result.get("valid_count"))
                and nonnegative(result.get("null_count"))
                and result["valid_count"] + result["null_count"] == row_count
            )
        else:
            entries = result.get("months")
            valid = (
                isinstance(entries, list)
                and nonnegative(result.get("valid_count"))
                and nonnegative(result.get("null_count"))
                and result["valid_count"] + result["null_count"] == row_count
                and all(
                    isinstance(item, dict) and re.fullmatch(r"\d{4}-\d{2}", str(item.get("month")))
                    and nonnegative(item.get("count"))
                    for item in entries
                )
                and [item["month"] for item in entries] == sorted({item["month"] for item in entries})
                and sum(item["count"] for item in entries) == result["valid_count"]
            )
    if not valid:
        return _outcome(
            status="partial",
            text="The analytics result could not be verified against the selected dataset file.",
            task_id=task_id, dataset_id=dataset_id, stages=stages,
            error_code="single_source_result_invalid",
            activities=all_activities, structured_results=structured_results,
        )
    result = data["result"]
    if intent.operation == "overview":
        columns = result.get("columns", [])
        text = f"{row_count} rows and {result.get('column_count')} columns. " + "; ".join(
            f"{item['name']}: detected {item['detected_type']} (inferred classification: {item['classification']})"
            for item in columns
        )
    elif intent.operation == "missing":
        entries = result.get("columns", [])
        if re.search(r"\bmost\b", message, re.IGNORECASE) and entries:
            entries = [max(entries, key=lambda item: (item["count"], item["column"]))]
        elif re.search(r"\bwhich\b", message, re.IGNORECASE):
            entries = [item for item in entries if item["count"]]
        text = "Missing values (null cells; percentages of all rows): " + (
            "; ".join(f"{item['column']}: {item['count']} ({item['percentage']:.2f}%)" for item in entries)
            or "none"
        )
    elif intent.operation == "duplicates":
        text = f"{result['count']} duplicate rows beyond the first occurrence ({result['percentage']:.2f}% of {row_count} rows)."
    elif intent.operation == "distribution":
        text = f"Top {intent.limit} values in {intent.column} (percentages of all {row_count} rows; nulls excluded from ranking, {result['null_count']} null): " + (
            "; ".join(f"{item['value']}: {item['count']} ({item['percentage']:.2f}%)" for item in result["values"])
            or "no non-null values"
        )
    elif intent.operation == "date_range":
        text = f"{intent.column} ranges from {result['earliest']} to {result['latest']} ({result['valid_count']} valid; {result['null_count']} null)."
    elif intent.operation == "monthly_count":
        text = f"Records per month for {intent.column} ({result['null_count']} null): " + (
            "; ".join(f"{item['month']}: {item['count']}" for item in result["months"])
            or "no valid dates"
        )
    else:
        value = result["value"]
        text = f"{intent.operation.title()} of {intent.column}: {value if value is not None else 'unavailable'} ({result['valid_count']} valid; {result['missing_count']} null or invalid)."
    evidence_reference = {
        "dataset_id": dataset_id, "file_id": file_id,
        "source_sha256": source_fingerprint,
        "execution_fingerprint": data["execution_fingerprint"],
    }
    stages.extend([
        _stage(task_id=task_id, phase="analytics", role="analytics_modelling", status="completed", dataset_id=dataset_id, file_id=file_id, retry_count=retries, step=4, summary="Computed deterministic single-source analytics.", evidence_references=[evidence_reference]),
        _stage(task_id=task_id, phase="verification", role="verification", status="completed", dataset_id=dataset_id, file_id=file_id, step=5, summary="Validated selected source and execution fingerprint.", evidence_references=[evidence_reference]),
        _stage(task_id=task_id, phase="presentation", role="insights_visualization", status="completed", dataset_id=dataset_id, file_id=file_id, step=MAX_ORCHESTRATION_STEPS, summary="Presented verified deterministic values.", evidence_references=[evidence_reference]),
    ])
    return _outcome(
        status="completed", text=text, task_id=task_id, dataset_id=dataset_id,
        stages=stages, activities=all_activities,
        structured_results=structured_results + ({
            "tool": "analyze_single_source", "status": "succeeded",
            "summary": analysis.summary, "data": data,
            "warnings": list(analysis.warnings),
            "references": list(analysis.references),
            "limitations": list(analysis.limitations),
        },),
        source_identity={
            "dataset_id": dataset_id, "file_id": file_id,
            "source_fingerprint": source_fingerprint,
            "execution_fingerprint": data["execution_fingerprint"],
        },
    )


def execute_orchestrated_inspection(
    *,
    user_message: str,
    context: dict[str, Any] | None,
    registry: ToolRegistry,
    workflow_scheduler: Callable[..., tuple[str, ToolResult, str, str | None]] | None = None,
) -> AgentOutcome | None:
    if _EXPLICIT_ENGINE_REQUEST.search(user_message) and not re.search(
        r"\b(?:distribution|frequencies|frequency)\b",
        user_message, re.IGNORECASE,
    ):
        return None
    grouped_aggregation_requested = (
        single_dataset_grouped_aggregation_requested(user_message)
        and not re.search(
            r"\b(?:per\s+month|by\s+month|each\s+month|monthly)\b",
            user_message, re.IGNORECASE,
        )
    )
    single_analysis_requested = (
        not grouped_aggregation_requested
        and bool(re.search(
            r"\b(?:overview|structure|sum|total|average|mean|minimum|maximum|"
            r"earliest|latest|date\s+range|per\s+month|by\s+month|monthly|"
            r"top\s+\S+|distribution|frequencies|frequency|most\s+frequent(?:ly)?)\b|"
            r"\b(?:missing|duplicate)\b.{0,80}\bpercentages?\b",
            user_message, re.IGNORECASE,
        ))
    )
    intent = (
        _InspectionIntent(())
        if grouped_aggregation_requested or single_analysis_requested
        else _inspection_intent(user_message)
    )
    if intent is None:
        return None
    if _DATASET_OVERVIEW.fullmatch(user_message.strip()) and (
        not isinstance(context, dict)
        or (context.get("dataset_id") is None and context.get("file_id") is None)
    ):
        return None
    if (
        not intent.unsupported
        and set(intent.requested_facts).issubset({"rows", "columns"})
        and _USER_SUPPLIED_PROFILE_COUNTS.search(user_message)
    ):
        return None
    registered_tools = {
        item.get("function", {}).get("name")
        for item in registry.provider_schemas()
        if isinstance(item, dict)
        and isinstance(item.get("function"), dict)
    }
    if (
        not intent.unsupported
        and not {"list_files", "get_inspection_handoff"}.issubset(registered_tools)
    ):
        return None

    workflow_id = context.get("workflow_id") if isinstance(context, dict) else None
    task_id = (
        workflow_id
        if isinstance(workflow_id, str)
        and re.fullmatch(r"[0-9a-f]{32}", workflow_id)
        else uuid4().hex
    )
    dataset_id = (
        context.get("dataset_id")
        if isinstance(context, dict)
        and isinstance(context.get("dataset_id"), int)
        and not isinstance(context.get("dataset_id"), bool)
        and context["dataset_id"] > 0
        else None
    )
    stages = [
        _stage(
            task_id=task_id,
            phase="planning",
            role="planner_coordinator",
            status="completed",
            dataset_id=dataset_id,
            step=1,
            summary=(
                "Classified the request as deterministic grouped analytics."
                if grouped_aggregation_requested
                else "Classified the request as a supported dataset inspection."
            ),
        )
    ]
    if intent.unsupported:
        text = (
            "This chat path supports verified single-file overview, missing values, "
            "duplicates, numeric sum/average/minimum/maximum, categorical top-N, "
            "date statistics for verified date columns, and grouped row counts/sums. "
            "The requested operation is unsupported or needs more precise columns."
        )
        stages.extend(
            [
                _stage(
                    task_id=task_id,
                    phase="analytics",
                    role="analytics_modelling",
                    status="unsupported",
                    dataset_id=dataset_id,
                    step=2,
                    summary="No registered deterministic chat operation computes the requested metric.",
                ),
                _stage(
                    task_id=task_id,
                    phase="presentation",
                    role="insights_visualization",
                    status="completed",
                    dataset_id=dataset_id,
                    step=3,
                    summary="Returned the unsupported capability explicitly.",
                ),
            ]
        )
        return _outcome(
            status="unsupported",
            text=text,
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            warnings=("No analytical tool was run for this request.",),
            error_code="unsupported_capability",
        )

    if dataset_id is None:
        text = (
            "Select a dataset in the chat context before requesting grouped analytics."
            if grouped_aggregation_requested
            else "Select a dataset in the chat context before asking for an inspection result."
        )
        stages.append(
            _stage(
                task_id=task_id,
                phase="data_understanding",
                role="data_intelligence",
                status="blocked",
                dataset_id=None,
                step=2,
                summary="Dataset context is required and was not selected.",
            )
        )
        return _outcome(
            status="blocked",
            text=text,
            task_id=task_id,
            dataset_id=None,
            stages=stages,
            error_code="dataset_context_required",
        )

    files_result, files_label, files_retries, files_task_key = _execute_read(
        registry,
        "list_files",
        {"dataset_id": dataset_id},
        {**(context or {}), "user_message": user_message},
        workflow_scheduler,
    )
    stages.append(
        _stage(
            task_id=task_id,
            phase="data_understanding",
            role="data_intelligence",
            status=(
                "completed" if files_result.status == "succeeded" else "failed"
            ),
            dataset_id=dataset_id,
            retry_count=files_retries,
            step=2,
            summary=files_result.summary,
        )
    )
    files = files_result.data if isinstance(files_result.data, list) else []
    ready_files = [
        item
        for item in files
        if isinstance(item, dict)
        and item.get("status") == "Ready"
        and isinstance(item.get("id"), int)
        and not isinstance(item.get("id"), bool)
    ]
    if files_result.status != "succeeded":
        text = "Dataset files could not be inspected. Retry the request or check the dataset status."
        return _outcome(
            status="failed",
            text=text,
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            warnings=(files_result.summary,),
            error_code=files_result.error_code or "file_lookup_failed",
            activities=(
                ToolActivity(
                    "list_files",
                    files_label,
                    "failed",
                    files_result.summary,
                    files_result.references,
                    files_result.warnings,
                ),
            ),
        )
    selected_file_id = context.get("file_id") if isinstance(context, dict) else None
    if type(selected_file_id) is int and selected_file_id > 0:
        pinned_ready = [item for item in ready_files if item["id"] == selected_file_id]
        if not pinned_ready:
            available_ids = [item["id"] for item in ready_files]
            stages.append(
                _stage(
                    task_id=task_id,
                    phase="analytics",
                    role="analytics_modelling",
                    status="blocked",
                    dataset_id=dataset_id,
                    file_id=selected_file_id,
                    step=3,
                    summary="The conversation's pinned file is not available in the resolved dataset.",
                )
            )
            return _outcome(
                status="blocked",
                text="The selected conversation file is not available in this dataset.",
                task_id=task_id,
                dataset_id=dataset_id,
                stages=stages,
                error_code="dataset_scope_mismatch",
                activities=(ToolActivity(
                    "list_files",
                    files_label,
                    "succeeded",
                    files_result.summary,
                    files_result.references,
                    files_result.warnings,
                ),),
                structured_results=({
                    "tool": "list_files",
                    "status": "succeeded",
                    "summary": files_result.summary,
                    "data": {"available_file_ids": available_ids},
                    "warnings": list(files_result.warnings),
                    "references": list(files_result.references),
                    "limitations": ("Do not use another file after an explicit file mismatch.",),
                },),
            )
        ready_files = pinned_ready
    if len(ready_files) != 1:
        text = (
            "This inspection path needs exactly one successfully processed file "
            "in the selected dataset. "
            + (
                "No ready file is available yet."
                if not ready_files
                else "More than one ready file is available; select a specific file."
            )
        )
        stages.append(
            _stage(
                task_id=task_id,
                phase="analytics",
                role="analytics_modelling",
                status="blocked",
                dataset_id=dataset_id,
                step=3,
                summary="A unique ready file could not be resolved.",
            )
        )
        return _outcome(
            status="blocked",
            text=text,
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            error_code="file_selection_required",
            activities=(
                ToolActivity(
                    "list_files",
                    files_label,
                    "succeeded",
                    files_result.summary,
                    files_result.references,
                    files_result.warnings,
                ),
            ),
            structured_results=(
                {
                    "tool": "list_files",
                    "status": "succeeded",
                    "summary": files_result.summary,
                    "data": files_result.data,
                    "warnings": list(files_result.warnings),
                    "references": list(files_result.references),
                    "limitations": list(files_result.limitations),
                },
            ),
        )

    file_id = ready_files[0]["id"]
    request_context = {**(context or {}), "user_message": user_message}
    if grouped_aggregation_requested or single_analysis_requested:
        pinned_file_id = request_context.get("file_id")
        if (
            isinstance(pinned_file_id, int)
            and not isinstance(pinned_file_id, bool)
            and pinned_file_id != file_id
        ):
            stages.append(
                _stage(
                    task_id=task_id,
                    phase="analytics",
                    role="analytics_modelling",
                    status="blocked",
                    dataset_id=dataset_id,
                    file_id=pinned_file_id,
                    step=3,
                    summary="The resolved ready file does not match the conversation's selected file.",
                )
            )
            return _outcome(
                status="blocked",
                text="The selected conversation file is not the unique ready file in this dataset.",
                task_id=task_id,
                dataset_id=dataset_id,
                stages=stages,
                error_code="dataset_scope_mismatch",
                activities=(
                    ToolActivity(
                        "list_files",
                        files_label,
                        "succeeded",
                        files_result.summary,
                        files_result.references,
                        files_result.warnings,
                    ),
                ),
                structured_results=(
                    {
                        "tool": "list_files",
                        "status": "succeeded",
                        "summary": files_result.summary,
                        "data": files_result.data,
                        "warnings": list(files_result.warnings),
                        "references": list(files_result.references),
                        "limitations": list(files_result.limitations),
                    },
                ),
            )
        request_context["file_id"] = file_id
    handoff_result, handoff_label, handoff_retries, _handoff_task_key = _execute_read(
        registry,
        "get_inspection_handoff",
        {"dataset_id": dataset_id, "file_id": file_id},
        request_context,
        workflow_scheduler,
        depends_on=([files_task_key] if files_task_key is not None else None),
    )
    stages.append(
        _stage(
            task_id=task_id,
            phase="data_understanding",
            role="data_intelligence",
            status=(
                "completed" if handoff_result.status == "succeeded" else "failed"
            ),
            dataset_id=dataset_id,
            file_id=file_id,
            retry_count=handoff_retries,
            step=3,
            summary=handoff_result.summary,
        )
    )
    activities = (
        ToolActivity(
            "list_files",
            files_label,
            "succeeded",
            files_result.summary,
            files_result.references,
            files_result.warnings,
        ),
        ToolActivity(
            "get_inspection_handoff",
            handoff_label,
            "succeeded" if handoff_result.status == "succeeded" else "failed",
            handoff_result.summary,
            handoff_result.references,
            handoff_result.warnings,
        ),
    )
    structured_results = (
        {
            "tool": "list_files",
            "status": "succeeded",
            "summary": files_result.summary,
            "data": files_result.data,
            "warnings": list(files_result.warnings),
            "references": list(files_result.references),
            "limitations": list(files_result.limitations),
        },
        {
            "tool": "get_inspection_handoff",
            "status": handoff_result.status,
            "summary": handoff_result.summary,
            "data": handoff_result.data,
            "warnings": list(handoff_result.warnings),
            "references": list(handoff_result.references),
            "limitations": list(handoff_result.limitations),
            "error_code": handoff_result.error_code,
        },
    )
    if handoff_result.status != "succeeded" or not isinstance(
        handoff_result.data, dict
    ):
        text = "The stored inspection evidence could not be validated for this file."
        return _outcome(
            status="partial",
            text=text,
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            warnings=(handoff_result.summary,),
            error_code=handoff_result.error_code or "inspection_evidence_unavailable",
            activities=activities,
            structured_results=structured_results,
        )

    handoff = validate_handoff_identity(handoff_result.data)
    if handoff is None:
        text = "The stored inspection evidence failed its identity check and cannot support an answer."
        stages.append(
            _stage(
                task_id=task_id,
                phase="verification",
                role="verification",
                status="failed",
                dataset_id=dataset_id,
                file_id=file_id,
                step=4,
                summary="The inspection handoff identity did not validate.",
            )
        )
        return _outcome(
            status="partial",
            text=text,
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            error_code="inspection_handoff_identity_invalid",
            activities=activities,
            structured_results=structured_results,
        )

    if grouped_aggregation_requested:
        return _execute_grouped_aggregation(
            message=user_message,
            handoff=handoff,
            dataset_id=dataset_id,
            file_id=file_id,
            task_id=task_id,
            registry=registry,
            context=request_context,
            workflow_scheduler=workflow_scheduler,
            depends_on=(
                [_handoff_task_key]
                if _handoff_task_key is not None
                else None
            ),
            activities=activities,
            structured_results=structured_results,
            stages=stages,
        )

    if single_analysis_requested:
        return _execute_single_source_analysis(
            message=user_message,
            handoff=handoff,
            dataset_id=dataset_id,
            file_id=file_id,
            task_id=task_id,
            registry=registry,
            context=request_context,
            workflow_scheduler=workflow_scheduler,
            depends_on=([_handoff_task_key] if _handoff_task_key is not None else None),
            activities=activities,
            structured_results=structured_results,
            stages=stages,
        )

    if intent.target_column is not None:
        observed_columns = [
            column["name"]
            for table in handoff["tables"]
            for column in table["columns"]
        ]
        if not any(
            name.casefold() == intent.target_column.casefold()
            for name in observed_columns
        ):
            known_columns = ", ".join(dict.fromkeys(observed_columns)) or "none"
            text = (
                f"Column {intent.target_column!r} was not found in the inspected "
                f"file schema. Observed columns: {known_columns}."
            )
            evidence_reference = {
                "handoff_id": handoff["handoff_id"],
                "dataset_id": dataset_id,
                "file_id": file_id,
            }
            stages.extend(
                [
                    _stage(
                        task_id=task_id,
                        phase="analytics",
                        role="analytics_modelling",
                        status="unsupported",
                        dataset_id=dataset_id,
                        file_id=file_id,
                        step=4,
                        summary="The requested column is absent from the inspected schema.",
                        evidence_references=[evidence_reference],
                    ),
                    _stage(
                        task_id=task_id,
                        phase="presentation",
                        role="insights_visualization",
                        status="completed",
                        dataset_id=dataset_id,
                        file_id=file_id,
                        step=5,
                        summary="Reported the schema mismatch without inventing a measurement.",
                        evidence_references=[evidence_reference],
                    ),
                ]
            )
            return _outcome(
                status="unsupported",
                text=text,
                task_id=task_id,
                dataset_id=dataset_id,
                stages=stages,
                warnings=("The requested column is not present in the inspected schema.",),
                error_code="unknown_column",
                activities=activities,
                structured_results=structured_results,
            )

    claims = _claims_for_intent(intent, handoff)
    unavailable_duplicates = (
        "duplicates" in intent.requested_facts
        and any(
            not table["duplicate_row_count_exact"]
            for table in handoff.get("tables", [])
        )
    )
    if not claims:
        text = (
            "The stored profile does not contain enough verified measurements "
            "to answer this inspection request."
        )
        stages.append(
            _stage(
                task_id=task_id,
                phase="analytics",
                role="analytics_modelling",
                status="unsupported",
                dataset_id=dataset_id,
                file_id=file_id,
                step=4,
                summary="No supported measurements were available for the request.",
            )
        )
        return _outcome(
            status="unsupported",
            text=text,
            task_id=task_id,
            dataset_id=dataset_id,
            stages=stages,
            warnings=tuple(handoff.get("unresolved", [])),
            error_code="inspection_measurement_unavailable",
            activities=activities,
            structured_results=structured_results,
        )

    stages.append(
        _stage(
            task_id=task_id,
            phase="analytics",
            role="analytics_modelling",
            status="partial" if intent.unsupported_topics else "completed",
            dataset_id=dataset_id,
            file_id=file_id,
            step=4,
            summary=(
                "Selected stored profile measurements; semantic invalid-value "
                "assessment is unsupported."
                if intent.unsupported_topics
                else "Selected only stored profile measurements requested by the user."
            ),
            evidence_references=handoff.get("evidence_references", []),
        )
    )
    validated_text, decisions, claims_supported = validate_claim_envelope(
        json.dumps({"claims": claims}, ensure_ascii=False, allow_nan=False),
        structured_results=structured_results,
        context=context,
    )
    verification_status = "completed" if claims_supported else "failed"
    stages.append(
        _stage(
            task_id=task_id,
            phase="verification",
            role="verification",
            status=verification_status,
            dataset_id=dataset_id,
            file_id=file_id,
            step=5,
            summary=(
                "Profile claims matched the current validated inspection handoff."
                if claims_supported
                else "At least one requested profile claim could not be validated."
            ),
            evidence_references=[
                {
                    "handoff_id": handoff.get("handoff_id"),
                    "dataset_id": dataset_id,
                    "file_id": file_id,
                }
            ],
        )
    )
    stages.append(
        _stage(
            task_id=task_id,
            phase="presentation",
            role="insights_visualization",
            status="completed" if claims_supported else "partial",
            dataset_id=dataset_id,
            file_id=file_id,
            step=MAX_ORCHESTRATION_STEPS,
            summary="Rendered only the statements produced by claim validation.",
            evidence_references=[
                {
                    "handoff_id": handoff.get("handoff_id"),
                    "dataset_id": dataset_id,
                    "file_id": file_id,
                }
            ],
        )
    )
    claim_validation_result = {
        "tool": "claim_validator",
        "status": "succeeded" if claims_supported else "failed",
        "summary": (
            "Final profile claims were checked against current structured evidence."
            if claims_supported
            else "One or more profile claims could not be verified."
        ),
        "data": {"claims": decisions},
        "warnings": [],
        "references": [],
        "limitations": [
            "Validation covers only the supported structured inspection claim keys."
        ],
    }
    final_status = (
        "completed"
        if claims_supported
        and not unavailable_duplicates
        and not intent.unsupported_topics
        else "partial"
    )
    final_warnings = list(handoff_result.warnings)
    if unavailable_duplicates:
        final_warnings.append(
            "An exact duplicate-row count is unavailable for at least one table."
        )
        validated_text += (
            "\nAn exact duplicate-row count is unavailable for at least one table."
        )
    if intent.unsupported_topics:
        final_warnings.append(
            "Semantic invalid-value detection is not supported by the stored profile."
        )
        validated_text += (
            "\nSemantic invalid-value detection is not supported by this chat path."
        )
    if not claims_supported:
        final_warnings.append(
            "One or more requested facts could not be validated against current evidence."
        )
    return _outcome(
        status=final_status,
        text=validated_text,
        task_id=task_id,
        dataset_id=dataset_id,
        stages=stages,
        warnings=tuple(dict.fromkeys(final_warnings)),
        error_code=(
            "evidence_unavailable"
            if (
                not claims_supported
                or unavailable_duplicates
                or intent.unsupported_topics
            )
            else None
        ),
        activities=activities,
        structured_results=structured_results + (claim_validation_result,),
        source_identity={
            "dataset_id": dataset_id,
            "file_id": file_id,
            "source_fingerprint": handoff.get("source_sha256"),
        },
    )
