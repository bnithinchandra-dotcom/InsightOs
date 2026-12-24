"""Run the supported chat cleaning policy against a conversation's data."""

import hashlib
import re

from fastapi import HTTPException

from app.auth import Principal
from app.agent.contracts import AgentOutcome, UsageMetadata
from app.authorization import require_dataset_access
from app.database import SessionLocal
from app.models import DatasetFile, PreprocessingExecution


_SOURCE = r"(?:(?:the |this |my |attached |uploaded )*(?:data\s*set|data|file|spreadsheet|workbook|csv|xlsx|excel)(?:\s+file)?|it)"
_CLEAN_VERB = r"(?:please\s+)?(?:(?:can|could|would) you\s+(?:please\s+)?)?clean(?:\s+up)?"
_CLEAN = rf"{_CLEAN_VERB}(?:\s+{_SOURCE})?"
_DELIVER = (
    r"(?:(?:please\s+)?(?:give|send|return|export|let me download)(?:\s+(?:me|back))?"
    r"(?:\s+(?:the|a))?\s+(?:cleaned|clean)\s+(?:copy|data\s*set|data|file|csv)"
    r"(?:\s+(?:as|in)\s+(?:a\s+)?csv)?)"
)
_CLEAN_PREFIX = re.compile(rf"^{_CLEAN_VERB}\s+{_SOURCE}(?=$|[\s,.!?])", re.IGNORECASE)
_BASIC_REQUEST = re.compile(rf"(?:{_CLEAN}(?:\s*(?:,|and|then)\s*{_DELIVER})?|{_DELIVER})", re.IGNORECASE)
_TEXT_REQUEST = re.compile(
    rf"(?:{_CLEAN}\s+by\s+)?trim\s+(?:leading and trailing\s+)?whitespace"
    rf"(?:\s+from\s+(?:all\s+)?(?:text columns|text values))?"
    rf"(?:\s*(?:,|and|then)\s*{_DELIVER})?",
    re.IGNORECASE,
)
_CSV_TYPE = re.compile(
    r"^(?:u?int\d+|float|double|bool|string|large_string|decimal\d+|date\d+|time\d+|timestamp)(?:$|\[|\()"
)


def _outcome(status, text, results=(), *, error_code=None):
    return AgentOutcome(
        status=status,
        assistant_text=text,
        activities=(),
        structured_results=tuple(results),
        warnings=(),
        usage=UsageMetadata(),
        error_code=error_code,
    )


def clean_chat_dataset(
    content: str, dataset_id: int | None, file_id: int | None, *, owner: Principal
) -> AgentOutcome | None:
    """Handle direct cleaning requests with a deterministic, row-preserving policy."""
    request = " ".join(content.strip().rstrip(".!?").split())
    basic = _BASIC_REQUEST.fullmatch(request)
    trim_only = _TEXT_REQUEST.fullmatch(request)
    if not (basic or trim_only or _CLEAN_PREFIX.match(request)):
        return None
    if not (basic or trim_only):
        return _outcome(
            "blocked",
            "Chat can apply basic cleaning across the file or trim whitespace in text columns. "
            "Try “Clean this dataset and return the cleaned file” to trim text and treat blank text as missing.",
        )
    if file_id is None:
        if dataset_id is None:
            text = "Attach a file with the plus button and ask me to clean it."
        else:
            text = "Attach the specific file you want cleaned so I can apply the changes to the right source."
        return _outcome("blocked", text)

    from app.main import normalize_dataset_file, preprocess_dataset_file

    with SessionLocal() as session:
        require_dataset_access(session, dataset_id, owner)
        file = session.get(DatasetFile, file_id)
        if file is None or file.dataset_id != dataset_id or file.status != "Ready":
            return _outcome("blocked", "The source file is unavailable. Attach it again to continue.")
        normalized = file.normalization_result if file.normalization_status == "Ready" else None
        filename = file.filename

    if not normalized:
        try:
            preparation = normalize_dataset_file(dataset_id, file_id, owner=owner)
        except HTTPException:
            return _outcome("failed", "I couldn’t prepare the file for cleaning. You can retry this request in chat.")
        if preparation["status"] != "Ready":
            return _outcome("failed", "I couldn’t prepare the file for cleaning. Check the file or attach it again.")
        normalized = preparation["normalization_result"]

    results = []
    failed_tables = 0
    text_tables = 0
    size_error = None
    for table in normalized.get("tables", []):
        index = table["table_index"]
        columns = [
            field["name"] for field in table["schema"]
            if field["type"] in {"string", "large_string"}
        ]
        if not table.get("object_key"):
            failed_tables += 1
            continue
        steps = []
        approvals = []
        if columns:
            step = {
                "step_id": "clean-text",
                "operation_id": "da.string_normalization",
                "configuration": {
                    "columns": columns,
                    "trim": True,
                    "empty_strings_as_missing": bool(basic),
                },
            }
            steps.append(step)
            approvals.append({**step, "approved_approvals": ["approved_normalization_policy"]})
        try:
            execution = preprocess_dataset_file(
                dataset_id, file_id, {"table_index": index, "steps": steps, "approvals": approvals},
                owner=owner,
            )
        except HTTPException as error:
            failed_tables += 1
            if (
                error.status_code == 413
                and isinstance(error.detail, dict)
                and error.detail.get("code") == "preprocessing_input_limit"
            ):
                size_error = error.detail["message"]
            continue
        if execution["status"] != "Completed" or not execution.get("artifact"):
            failed_tables += 1
            continue
        text_tables += bool(columns)
        results.append({
            "tool": "clean_dataset",
            "status": "succeeded",
            "summary": None,
            "data": {
                "dataset_id": dataset_id,
                "file_id": file_id,
                "execution_id": execution["id"],
                "table_name": table.get("table_name") or filename,
                "rows": execution["artifact"]["rows"],
                "csv_available": all(_CSV_TYPE.match(field["type"]) for field in table["schema"]),
            },
        })

    if not results:
        if size_error:
            return _outcome("blocked", size_error, error_code="preprocessing_input_limit")
        return _outcome("failed", "I couldn’t produce a cleaned download from this file. Attach a readable, non-empty file or try a smaller extract.")
    if text_tables:
        description = "I trimmed leading and trailing whitespace in text columns"
        if basic:
            description += " and treated blank text as missing"
        description += "."
    else:
        description = "The exported data had no text columns to clean."
    description += " All exported rows were kept."
    if failed_tables:
        description += f" {failed_tables} table(s) could not be exported."
    if size_error:
        description += f" {size_error}"
    return _outcome("partial" if failed_tables else "completed", description, results)


_CONFIRM_PLAN = re.compile(r"^confirm cleaning plan\s+(\d+)\s+([a-f0-9]{64})$", re.IGNORECASE)
_CLEANING_REQUEST = re.compile(
    r"\b(?:clean|cleaned|cleaning|transformations?|preprocess|prepare\s+(?:this|the|my)\s+dataset|"
    r"remove\s+duplicate|drop\s+duplicate|fill\s+missing|remove\s+rows\s+with\s+missing|"
    r"trim\s+whitespace|normalize\s+whitespace|standardize\s+category|"
    r"detect\s+outliers?|remove\s+outliers?|clip\s+outliers?|correct\s+data\s+types?|"
    r"(?:convert|cast|change|correct)\b.{0,80}\b(?:to|as)\s+"
    r"(?:integer|int|floating|float|double|number|numeric|string|text|boolean|bool|date|timestamp))\b",
    re.IGNORECASE,
)


def _cleaning_steps(message: str, schema: list[dict]) -> tuple[list[dict], str | None]:
    lower = message.casefold()
    names = [field["name"] for field in schema]
    string_columns = [
        field["name"] for field in schema
        if field["type"] in {"string", "large_string"}
    ]
    categorical_columns = [
        field["name"] for field in schema
        if field["type"] in {"string", "large_string", "bool", "boolean"}
    ]
    numeric_columns = [
        field["name"] for field in schema
        if re.match(r"^(?:u?int\d+|float|double|decimal)", field["type"])
    ]
    def mentioned(candidates: list[str]) -> list[str]:
        return [
            name for name in candidates
            if re.search(r"(?<![a-z0-9])" + re.escape(name.casefold()).replace("_", r"[_\s]+") + r"(?![a-z0-9])", lower)
        ]
    steps: list[dict] = []
    if re.search(r"\b(?:remove|drop)\s+(?:exact\s+)?duplicate(?:\s+rows?|\s+records?)?\b", lower):
        subset = mentioned(names)
        if "subset" in lower and not subset:
            return [], "Name the exact columns for subset-based duplicate removal."
        steps.append({
            "step_id": "remove-duplicates",
            "operation_id": "da.remove_duplicate_rows",
            "configuration": {"columns": subset or names, "keep": "first"},
        })
    if re.search(r"\b(?:fill|impute)\s+missing", lower):
        if re.search(r"\bconstant\b", lower):
            selected = mentioned(names)
            if len(selected) != 1:
                return [], "Name exactly one column and an explicit typed constant for missing-value filling."
            field = next((item for item in schema if item["name"] == selected[0]), None)
            constant_match = re.search(r"\b(?:with|to)\s+constant\s+(?:value\s+)?([^\n]+)", message, re.IGNORECASE)
            if not constant_match:
                return [], "Provide an explicit constant value, for example fill missing in price with constant 0."
            raw = constant_match.group(1).strip().rstrip(".")
            if field and re.match(r"^(?:u?int\d+|float|double|decimal)", field["type"]):
                try:
                    constant_value = float(raw)
                except ValueError:
                    return [], "The constant must be numeric for this numeric column."
                config = {"columns": selected, "strategy": "fill_constant", "constant_number": constant_value}
            else:
                if raw[:1] in {'"', "'"} and raw[-1:] == raw[:1]:
                    raw = raw[1:-1]
                config = {"columns": selected, "strategy": "fill_constant", "constant_string": raw}
            steps.append({
                "step_id": "fill-missing",
                "operation_id": "da.missing_value_handling",
                "configuration": config,
            })
        elif re.search(r"\b(?:mean|average)\b", lower):
            strategy, candidates = "mean", numeric_columns
        elif re.search(r"\bmedian\b", lower):
            strategy, candidates = "median", numeric_columns
        elif re.search(r"\b(?:mode|most\s+frequent)\b", lower):
            strategy, candidates = "most_frequent", categorical_columns
        else:
            return [], "Specify mean, median, mode, or an explicit constant for missing values."
        if "strategy" in locals():
            selected = mentioned(candidates)
            if len(selected) != 1:
                return [], "Name exactly one compatible column for mean, median, or mode imputation."
            field = next((item for item in schema if item["name"] == selected[0]), None)
            if field is None:
                return [], "The requested target column was not found."
            if strategy in {"mean", "median"} and field["name"] not in numeric_columns:
                return [], f"{strategy.capitalize()} imputation requires a numeric column."
            if strategy == "most_frequent" and field["name"] not in categorical_columns:
                return [], "Mode imputation requires a string or boolean column."
            steps.append({
                "step_id": "fill-missing",
                "operation_id": "da.missing_value_handling",
                "configuration": {"columns": selected, "strategy": strategy, "empty_strings_as_missing": False},
            })
    if re.search(r"\b(?:remove|drop)\s+rows?\s+(?:with|containing)\s+missing", lower):
        selected = mentioned(names) or names
        steps.append({
            "step_id": "drop-missing-rows",
            "operation_id": "da.missing_value_handling",
            "configuration": {"columns": selected, "strategy": "drop_rows", "empty_strings_as_missing": False},
        })
    if re.search(r"\b(?:trim|normalize\s+(?:repeated\s+)?whitespace)\b", lower):
        selected = mentioned(string_columns)
        if not selected and re.search(r"\b(?:text|string)\s+columns?\b", lower):
            selected = string_columns
        if not selected:
            return [], "Name a text column or explicitly say text columns for whitespace normalization."
        steps.append({
            "step_id": "normalize-text",
            "operation_id": "da.string_normalization",
            "configuration": {
                "columns": selected,
                "trim": True,
                "collapse_whitespace": "repeated whitespace" in lower or "normalize whitespace" in lower,
                "case": "lower" if "lowercase" in lower else "upper" if "uppercase" in lower else "none",
                "empty_strings_as_missing": False,
            },
        })
    target_match = re.search(
        r"\b(?:to|as)\s+(integer|int|floating|float|double|number|numeric|string|text|boolean|bool|date|timestamp)\b",
        lower,
    )
    if target_match and re.search(r"\b(?:convert|cast|change|correct)\b", lower):
        selected = mentioned(names)
        if len(selected) != 1:
            return [], "Name exactly one column and its target type for safe conversion."
        target_type = {
            "int": "integer",
            "integer": "integer",
            "floating": "floating",
            "float": "floating",
            "double": "floating",
            "number": "floating",
            "numeric": "floating",
            "string": "string",
            "text": "string",
            "bool": "boolean",
            "boolean": "boolean",
            "date": "date",
            "timestamp": "timestamp",
        }[target_match.group(1)]
        configuration = {"columns": selected, "target_type": target_type}
        date_format = re.search(r"""\bformat\s+['"]([^'"]+)['"]""", message)
        if date_format is None:
            date_format = re.search(
                r"\bformat\s+([%A-Za-z0-9_:/-]{1,128})",
                message,
            )
        if date_format:
            configuration["date_format"] = date_format.group(1)
        if target_type in {"date", "timestamp"} and schema:
            selected_types = {
                field["type"]
                for field in schema
                if field["name"] in selected
            }
            if any(value in {"string", "large_string"} for value in selected_types) and not date_format:
                return [], "Provide an explicit date format, such as %Y-%m-%d, before converting text dates."
        steps.append({
            "step_id": "convert-type",
            "operation_id": "da.type_conversion",
            "configuration": configuration,
        })
    if re.search(r"\b(?:detect|remove|clip)\s+outliers?\b", lower):
        method = (
            "iqr"
            if re.search(r"\biqr\b", lower)
            else "z_score"
            if re.search(r"\bz[\s-]?score\b", lower)
            else None
        )
        if method is None:
            return [], "Specify IQR or Z-score for outlier detection or handling."
        selected = mentioned(numeric_columns)
        if not selected and re.search(r"\bnumeric\s+columns?\b", lower):
            selected = numeric_columns
        if not selected:
            return [], "Name the numeric column(s) to inspect for outliers."
        if "detect" in lower:
            configuration = {"columns": selected, "method": method}
            steps.append({
                "step_id": "detect-outliers",
                "operation_id": "da.numeric_outlier_detection",
                "configuration": configuration,
            })
        elif method == "iqr" and "remove" in lower:
            steps.append({
                "step_id": "remove-outliers",
                "operation_id": "da.numeric_outlier_handling",
                "configuration": {
                    "columns": selected,
                    "strategy": "iqr_remove",
                    "iqr_multiplier": 1.5,
                },
            })
        elif method == "iqr" and "clip" in lower:
            steps.append({
                "step_id": "clip-outliers",
                "operation_id": "da.numeric_outlier_handling",
                "configuration": {
                    "columns": selected,
                    "strategy": "iqr_clip",
                    "iqr_multiplier": 1.5,
                },
            })
        else:
            return [], "Outlier removal or replacement currently supports explicit IQR clipping or row removal."
    if re.search(r"\b(?:remove|drop)\s+columns?\b", lower):
        selected = mentioned(names)
        if not selected:
            return [], "Name the exact column(s) to remove."
        if len(selected) >= len(names):
            return [], "Refusing to remove every column."
        steps.append({
            "step_id": "remove-columns",
            "operation_id": "da.column_removal",
            "configuration": {"columns": selected},
        })
    if re.search(r"\b(?:map|standardize)\s+(?:categor(?:y|ies)?|column)\b", lower):
        selected = mentioned(names)
        if len(selected) != 1:
            return [], "Name exactly one category column and explicit from-to mappings."
        mappings = []
        mapping_text = re.search(r"\b(?:map(?:ping)?s?|standardize)\b.{0,500}", message, re.IGNORECASE)
        payload = mapping_text.group(0) if mapping_text else message
        for pair in re.findall(
            r"\b([A-Za-z0-9_.]+)\s*(?:=|->)\s*([A-Za-z0-9_.]+)",
            payload,
        ):
            source = pair[0].strip()
            target = pair[1].strip()
            if source and target:
                mappings.append({"from": source, "to": target})
        if not mappings:
            return [], "Provide explicit mappings, for example map status captured=paid, failed=rejected."
        steps.append({
            "step_id": "map-category",
            "operation_id": "ba.category_mapping",
            "configuration": {
                "column": selected[0],
                "mappings": mappings,
                "unmapped_policy": "preserve",
                "null_policy": "preserve",
            },
        })
    if not steps:
        return [], "Name the transformations to preview, such as removing duplicates or filling a named numeric column with the median."
    return steps, None


def _resolve_cleaning_table(
    message: str,
    tables: list[dict],
) -> tuple[dict | None, str | None]:
    if not tables:
        return None, "No normalized tables are available for cleaning."
    if len(tables) == 1:
        return tables[0], None

    index_match = re.search(r"\b(?:table|sheet)\s+(?:index\s+)?(\d+)\b", message, re.IGNORECASE)
    name_matches = []
    for table in tables:
        table_name = str(table.get("table_name") or "").strip()
        if not table_name:
            continue
        if re.search(
            r"(?<![a-z0-9])" + re.escape(table_name.casefold()).replace("_", r"[_\s]+") + r"(?![a-z0-9])",
            message.casefold(),
        ):
            name_matches.append(table)

    if index_match:
        requested = int(index_match.group(1))
        matches = [
            table for table in tables
            if int(table.get("table_index", -1)) == requested
        ]
    else:
        matches = name_matches

    if not matches:
        available = ", ".join(
            str(table.get("table_name") or f"Table {table.get('table_index', 0)}")
            for table in tables
        )
        return None, f"This file has multiple tables: {available}. Name the exact table to clean."
    if len(matches) != 1:
        return None, "The table reference is ambiguous. Name exactly one table."
    return matches[0], None


def discover_cleaned_file_id(
    session,
    *,
    dataset_id: int,
    owner: Principal,
) -> int | None:
    executions = (
        session.query(PreprocessingExecution)
        .filter(
            PreprocessingExecution.dataset_id == dataset_id,
            PreprocessingExecution.status == "Completed",
        )
        .order_by(PreprocessingExecution.id.desc())
        .limit(30)
        .all()
    )
    for execution in executions:
        summary = execution.result_summary or {}
        provenance = summary.get("cleaning_provenance")
        candidate = summary.get("cleaned_file_id")
        if not isinstance(provenance, dict) or type(candidate) is not int:
            continue
        if (
            provenance.get("owner_user_id") != owner.id
            or provenance.get("source_dataset_id") != dataset_id
            or provenance.get("source_file_id") != execution.file_id
            or provenance.get("cleaned_file_id") != candidate
        ):
            continue
        source = session.get(DatasetFile, execution.file_id)
        cleaned = session.get(DatasetFile, candidate)
        if (
            source is None
            or source.dataset_id != dataset_id
            or source.status != "Ready"
            or cleaned is None
            or cleaned.dataset_id != dataset_id
            or cleaned.status != "Ready"
        ):
            continue
        if provenance.get("source_sha256") != source.checksum:
            continue
        if provenance.get("output_sha256") != cleaned.checksum:
            continue
        if provenance.get("plan_fingerprint") != execution.execution_key:
            continue
        return candidate
    return None


def cleaning_file_lineage(session, dataset_id, files):
    """Return verified parent/execution pairs, or None for an unresolved derived file."""
    files_by_id = {file.id: file for file in files}
    files_by_upload = {file.idempotency_key: file for file in files if file.idempotency_key}
    lineage = {}
    executions = session.query(PreprocessingExecution).filter_by(
        dataset_id=dataset_id, status="Completed",
    ).all()
    for execution in executions:
        summary = execution.result_summary or {}
        provenance = summary.get("cleaning_provenance") or {}
        if not isinstance(provenance, dict):
            provenance = {}
        upload_hash = hashlib.sha256(f"client:cleaning:{execution.execution_key}".encode()).hexdigest()
        candidates = {
            value for value in (summary.get("cleaned_file_id"), provenance.get("cleaned_file_id"))
            if type(value) is int and value in files_by_id
        }
        uploaded = files_by_upload.get(upload_hash)
        if uploaded is not None:
            candidates.add(uploaded.id)
        for file_id in candidates:
            output = files_by_id[file_id]
            parent = files_by_id.get(execution.file_id) or session.get(DatasetFile, execution.file_id)
            valid = (
                file_id not in lineage
                and summary.get("cleaned_file_id") == file_id
                and parent is not None and parent.id != file_id and parent.dataset_id == dataset_id
                and output.checksum is not None and output.checksum == execution.artifact_sha256
                and (not provenance or (
                    provenance.get("cleaned_file_id") == file_id
                    and provenance.get("source_file_id") == parent.id
                    and provenance.get("source_dataset_id") == dataset_id
                    and provenance.get("source_sha256") == parent.checksum
                    and provenance.get("output_sha256") == output.checksum
                    and provenance.get("plan_fingerprint") == execution.execution_key
                ))
            )
            lineage[file_id] = (parent.id, execution.id) if valid else None
    return lineage


def clean_chat_dataset_v2(
    content: str,
    dataset_id: int | None,
    file_id: int | None,
    *,
    owner: Principal,
    conversation_id: int | None = None,
    preview_workflow_id: str | None = None,
) -> AgentOutcome | None:
    message = " ".join(content.strip().split())
    confirmation = _CONFIRM_PLAN.fullmatch(message.rstrip(".!?"))
    if not confirmation and not _CLEANING_REQUEST.search(message):
        return None
    if re.search(r"\b(?:show|list|what)\b.{0,40}\b(?:cleaned\s+datasets?|cleaning\s+history|transformations?\s+(?:were\s+)?applied)\b", message, re.IGNORECASE):
        if type(dataset_id) is not int:
            return _outcome("blocked", "Select a dataset to view its cleaning history.")
        with SessionLocal() as session:
            require_dataset_access(session, dataset_id, owner)
            records = session.query(PreprocessingExecution).filter(
                PreprocessingExecution.dataset_id == dataset_id,
                PreprocessingExecution.status == "Completed",
            ).order_by(PreprocessingExecution.id.desc()).limit(20).all()
            items = [
                {
                    "execution_id": record.id,
                    "source_file_id": record.file_id,
                    "cleaned_file_id": (record.result_summary or {}).get("cleaned_file_id"),
                    "operations": [step.get("operation_id") for step in record.plan.get("steps", [])],
                    "rows_after": record.artifact_rows,
                }
                for record in records
                if (record.result_summary or {}).get("cleaned_file_id") is not None
            ]
        return _outcome(
            "completed",
            f"{len(items)} cleaned file(s) are registered in this dataset.",
            ({"tool": "cleaning_history", "status": "succeeded", "summary": "Registered cleaned files.", "data": {"items": items}},),
        )
    if type(dataset_id) is not int or type(file_id) is not int or type(conversation_id) is not int:
        return _outcome("blocked", "Select a ready dataset file in this conversation before planning cleaning.")
    from app.main import confirm_cleaning_plan, _create_cleaning_plan
    if confirmation:
        try:
            result = confirm_cleaning_plan(
                dataset_id, file_id, int(confirmation.group(1)),
                {"conversation_id": conversation_id, "plan_fingerprint": confirmation.group(2)},
                owner=owner,
            )
        except HTTPException as error:
            return _outcome("blocked", "The cleaning plan could not be confirmed. Preview the plan again or check the selected file.", error_code="cleaning_confirmation_failed")
        cleaned_file_id = result["cleaned_file_id"]
        return _outcome(
            "completed",
            f"Cleaning completed. The original file remains unchanged. Cleaned file {cleaned_file_id} is ready for analysis.",
            ({
                "tool": "clean_dataset", "status": "succeeded", "summary": "Cleaned file registered.",
                "data": {
                    "dataset_id": dataset_id, "file_id": file_id,
                    "execution_id": result["execution_id"],
                    "cleaned_file_id": cleaned_file_id,
                    "table_name": "Cleaned dataset",
                    "rows": result["rows_after"],
                    "csv_available": True,
                },
            },),
        )
    with SessionLocal() as session:
        require_dataset_access(session, dataset_id, owner)
        source = session.query(DatasetFile).filter(
            DatasetFile.id == file_id, DatasetFile.dataset_id == dataset_id,
        ).one_or_none()
        if source is None or source.status != "Ready" or source.normalization_status != "Ready":
            return _outcome("blocked", "A ready, normalized file is required before cleaning can be previewed.")
        tables = (source.normalization_result or {}).get("tables", [])
        selected_table, table_issue = _resolve_cleaning_table(message, tables)
        if table_issue:
            return _outcome("blocked", table_issue, error_code="cleaning_table_selection_required")
        table_index = int(selected_table["table_index"])
        schema = selected_table.get("schema", [])
    steps, issue = _cleaning_steps(message, schema)
    if issue:
        return _outcome("blocked", issue, error_code="cleaning_clarification_required")
    try:
        plan = _create_cleaning_plan(
            dataset_id, file_id,
            {"conversation_id": conversation_id, "table_index": table_index, "steps": steps},
            owner=owner, preview_workflow_id=preview_workflow_id,
        )
    except HTTPException as error:
        detail = error.detail
        if isinstance(detail, dict):
            message = detail.get("message")
            error_code = detail.get("code")
        else:
            message = detail
            error_code = None
        if not isinstance(message, str) or not message.strip():
            message = "The cleaning preview could not be created from this source and request."
        return _outcome(
            "blocked",
            message,
            error_code=error_code if isinstance(error_code, str) else "cleaning_plan_unavailable",
        )
    descriptions = [
        f"{item['operation_id']} on {', '.join(item['columns'])}"
        for item in plan["preview"]["expected_behavior"]
    ]
    return _outcome(
        "completed",
        "Cleaning preview only; no values were changed. " + "; ".join(descriptions)
        + f". Original: {plan['preview']['rows_before']} rows, {plan['preview']['columns_before']} columns. "
        + f"Confirm plan {plan['id']} before {plan['expires_at']} to create a separate cleaned file.",
        ({
            "tool": "cleaning_plan", "status": "succeeded", "summary": "Review the plan before confirming.",
            "data": plan,
        },),
    )


clean_chat_dataset = clean_chat_dataset_v2
