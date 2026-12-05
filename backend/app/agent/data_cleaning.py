"""Run the supported chat cleaning policy against a conversation's data."""

import re

from fastapi import HTTPException

from app.agent.contracts import AgentOutcome, UsageMetadata
from app.database import SessionLocal
from app.models import DatasetFile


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


def _outcome(status, text, results=()):
    return AgentOutcome(
        status=status,
        assistant_text=text,
        activities=(),
        structured_results=tuple(results),
        warnings=(),
        usage=UsageMetadata(),
    )


def clean_chat_dataset(content: str, dataset_id: int | None, file_id: int | None) -> AgentOutcome | None:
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
        file = session.get(DatasetFile, file_id)
        if file is None or file.dataset_id != dataset_id or file.status != "Ready":
            return _outcome("blocked", "The source file is unavailable. Attach it again to continue.")
        normalized = file.normalization_result if file.normalization_status == "Ready" else None
        filename = file.filename

    if not normalized:
        try:
            preparation = normalize_dataset_file(dataset_id, file_id)
        except HTTPException:
            return _outcome("failed", "I couldn’t prepare the file for cleaning. You can retry this request in chat.")
        if preparation["status"] != "Ready":
            return _outcome("failed", "I couldn’t prepare the file for cleaning. Check the file or attach it again.")
        normalized = preparation["normalization_result"]

    results = []
    failed_tables = 0
    text_tables = 0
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
                dataset_id, file_id, {"table_index": index, "steps": steps, "approvals": approvals}
            )
        except HTTPException:
            failed_tables += 1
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
    return _outcome("partial" if failed_tables else "completed", description, results)
