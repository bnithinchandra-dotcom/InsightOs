"""Intent and evidence rendering for the default dataset overview."""

import math
import re


_SUMMARY = re.compile(
    r"\b(?:summari[sz]e|summary|overview|key points?|bullet points?|highlights?|takeaways?)\b"
    r"|\b(?:what can you tell me|what is in this data|important findings)\b",
    re.IGNORECASE,
)
_FOCUS = re.compile(
    r"\beverything\s+(?:relat(?:ed|ing)|releted)\s+to\s+(.+?)[.!?]*$",
    re.IGNORECASE,
)
_SPECIFIC = re.compile(
    r"\b(?:metadata|schema|file names?|column names?|compare|forecast|dashboard|"
    r"percentile|p\d{2}|distribution|correlation|histogram|chart|"
    r"Python|JavaScript|SQL|the following|this text|only (?:the )?(?:mean|median|count)|"
    r"when (?:someone|a user|people) ask\w*|if (?:someone|a user) asks?)\b"
    r"|\bsummari[sz]e\s+(?:the\s+)?[^.!?]{1,80}\s+columns?\b",
    re.IGNORECASE,
)
_SOURCE = re.compile(r"\b(?:dataset\w*|data|file\w*)\b", re.IGNORECASE)
_TOPICAL_SUMMARY = re.compile(r"^\s*summari[sz]e\s+(.+?)[.!?]*$", re.IGNORECASE)


def dataset_summary_requested(objective: str, *, attached: bool = False) -> bool:
    original = objective.split("\nUser clarification: ", 1)[0]
    return bool(
        (_SUMMARY.search(original) or (attached and _FOCUS.search(original)))
        and (attached or _SOURCE.search(original))
        and not _SPECIFIC.search(original)
    )


def summary_focus(objective: str) -> str | None:
    for message in reversed(objective.split("\nUser clarification: ")):
        match = _FOCUS.search(message)
        if match:
            return match[1].strip()
        topic = _TOPICAL_SUMMARY.search(message)
        if topic and not _SOURCE.search(topic[1]) and not re.search(
            r"\b(?:this|that|it|bullet points?)\b", topic[1], re.IGNORECASE,
        ):
            return topic[1].strip()
    return None


def summary_tables(file: dict) -> dict[int, dict]:
    return {
        table["table_index"]: table
        for table in file.get("tables", [])
        if isinstance(table, dict)
        and type(table.get("table_index")) is int
        and table["table_index"] >= 0
        and isinstance(table.get("schema"), list)
        and all(isinstance(column, dict) and isinstance(column.get("name"), str) for column in table["schema"])
        and table["schema"]
    }


def _number(value):
    return format(value, ",.8g") if type(value) in (int, float) and math.isfinite(value) else None


def render_dataset_summary(
    data: dict, file: dict, *, focused: bool = False, interpretation: dict | None = None,
    lead_columns: list[str] | None = None,
) -> tuple[str, bool]:
    """Render verified EDA fields and explicitly identify analysis coverage."""
    result = data["result"]
    source = result["source"]
    tables = summary_tables(file)
    table = tables.get(source["table_index"], {})
    findings = (interpretation or {}).get("findings", [])
    ordered = dict.fromkeys([*(lead_columns or []), *(finding["label"] for finding in findings)])
    priorities = {name: index for index, name in enumerate(ordered)}
    columns = sorted(result.get("columns", []), key=lambda column: priorities.get(column["name"], len(priorities)))
    identity = f"dataset {source['dataset_id']}, file {source['file_id']}"
    title = f"{file['filename']} ({identity})" if file.get("filename") else identity.capitalize()
    visible_table = source.get("table_name") or f"Table {source['table_index'] + 1}"
    lines = [
        "Dataset overview",
        f"- {title} · {visible_table} · {result['rows_analyzed']:,} rows analyzed"
        + (f" · {table['column_count']:,} columns" if type(table.get("column_count")) is int else "")
        + (f" · {len(tables)} available tables" if tables else ""),
    ]
    if len(tables) > 1:
        lines.append("- Available tables: " + ", ".join(
            descriptor.get("table_name") or f"Table {index + 1}"
            for index, descriptor in tables.items()
        ))
    groups: dict[str, list[str]] = {
        "Numerical analysis": [], "Categories and entities": [], "Date coverage": [],
        "Group comparisons": [], "Monthly activity": [], "Relationships": [], "Data quality": [],
    }
    for column in columns:
        name = column["name"]
        stats = column.get("statistics") or {}
        if "finite_count" in stats:
            if re.search(r"(?:\b|_)(?:id|identifier|code)(?:\b|_)", name, re.I):
                groups["Categories and entities"].append(f"- {name} — numeric identifier field.")
                if count := column.get("null_count"):
                    groups["Data quality"].append(f"- {name} — {count:,} missing values.")
                continue
            metrics = [
                f"{label} {shown}"
                for key, label in (("total", "total"), ("mean", "mean"), ("median", "median"), ("minimum", "min"),
                                   ("maximum", "max"), ("sample_standard_deviation_ddof_1", "standard deviation"))
                if (shown := _number(stats.get(key))) is not None
            ]
            if metrics:
                groups["Numerical analysis"].append(f"- {name} — " + ", ".join(metrics))
            outliers = stats.get("outlier_count")
            if type(outliers) is int and outliers:
                groups["Data quality"].append(f"- {name} — {outliers:,} values outside the 1.5×IQR fences.")
        elif "frequencies" in stats:
            distinct = stats.get("distinct_value_count")
            parts = [f"{distinct:,} distinct values"] if type(distinct) is int else []
            if distinct != column.get("non_null_count") and not stats.get("category_tracking_truncated"):
                frequencies = stats["frequencies"][:3]
                if frequencies:
                    parts.append("most common among non-missing values: " + ", ".join(
                        f"{item['value']} ({item['count']:,}, {item['percentage_of_non_null']:.1f}%)"
                        for item in frequencies
                    ))
            if parts:
                groups["Categories and entities"].append(f"- {name} — " + ". ".join(parts))
            for variants in stats.get("label_variants", []):
                groups["Data quality"].append(
                    f"- {name} — possible inconsistent labels: " + ", ".join(repr(value) for value in variants)
                )
        elif isinstance(stats.get("minimum"), str) and isinstance(stats.get("maximum"), str):
            groups["Date coverage"].append(f"- {name} — {stats['minimum']} to {stats['maximum']}")
        if count := column.get("null_count"):
            groups["Data quality"].append(f"- {name} — {count:,} missing values.")
        if count := stats.get("empty_string_count"):
            groups["Data quality"].append(f"- {name} — {count:,} empty strings.")
        if column.get("related_quality_findings"):
            groups["Data quality"].append(f"- {name} — see the verified quality findings attached to this result.")

    overview = result.get("dataset_overview", {})
    duplicates = overview.get("duplicate_row_count")
    groups["Data quality"].append(
        f"- Exact duplicate rows: {duplicates:,}." if type(duplicates) is int
        else "- An exact duplicate-row count was unavailable."
    )
    for pair in overview.get("numeric_relationships", []):
        groups["Relationships"].append(
            f"- {pair['left']} and {pair['right']} — Pearson r = {pair['pearson']:.3f} "
            f"across {pair['count']:,} paired observations."
        )
    for comparison in overview.get("group_means", []):
        values = ", ".join(
            f"{item['value']} {_number(item['mean'])} (n={item['count']:,})"
            for item in comparison["groups"] if _number(item["mean"]) is not None
        )
        if values:
            groups["Group comparisons"].append(
                f"- Mean {comparison['measure']} by {comparison['category']}, largest groups — {values}."
            )
    for series in overview.get("monthly_coverage", []):
        peak_month, peak_count = series["peak"]
        first_month, first_count = series["first"]
        last_month, last_count = series["last"]
        details = f"{first_month} ({first_count:,} records)"
        if last_month != first_month:
            details += f" to {last_month} ({last_count:,}), peak {peak_month} ({peak_count:,})"
        groups["Monthly activity"].append(f"- {series['column']} — {details}.")
    if columns and all(column.get("null_count") == 0 for column in columns):
        groups["Data quality"].insert(0, "- No null values in the analyzed columns.")
    for label, findings in groups.items():
        if findings:
            lines.extend(("", label, *findings))

    total = table.get("column_count")
    analyzed = len(result.get("analyzed_columns", []))
    partial = len(tables) > 1 or (type(total) is int and analyzed < total)
    if partial:
        lines.extend(("", f"Coverage: {analyzed} columns analyzed in {visible_table}."))
    if overview.get("supplementary_available") is False:
        lines.append("Group, monthly, and relationship analysis exceeded the overview scan limit.")
        return "\n".join(lines), True
    return "\n".join(lines), partial and not focused
