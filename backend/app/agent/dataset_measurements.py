"""Deterministic measurements over an already authorized normalized table."""

import re
from collections import defaultdict
from decimal import Decimal, localcontext

import pyarrow as pa


ROW_COUNT = re.compile(r"\b(?:how many rows|row count|number of rows)\b", re.I)
COLUMN_COUNT = re.compile(r"\b(?:how many (?:rows and )?columns|column count|number of columns)\b", re.I)
AGGREGATION = re.compile(r"\b(total|sum(?: of)?|average|mean(?: of)?)\s+", re.I)
GROUPED_QUESTION = re.compile(
    r"\b(?:what\s+is|show|calculate|compute)\s+(?:the\s+)?(total|sum of|average|mean of)"
    r"\s+([^?.!]+?)\s+by\s+([^?.!]+)[?.!]?\s*$", re.I,
)
RANKING_QUESTION = re.compile(
    r"^\s*which\s+(.+?)\s+has\s+the\s+(highest|lowest)\s+(?:total\s+)?([^?.!]+)[?.!]?\s*$",
    re.I,
)
DATA_QUESTION = re.compile(
    r"\b(?:how many (?:rows|columns)|(?:row|column) count|number of (?:rows|columns)|"
    r"(?:what is|show|calculate|compute|find)\s+(?:the\s+)?(?:total|sum|average|mean)|"
    r"which\s+.+?\s+has\s+the\s+(?:highest|lowest)|distribution of|unusual values)\b",
    re.I,
)


def resolve_field(table, name):
    matches = [field for field in table.column_names if field.casefold() == name.strip().casefold()]
    if len(matches) != 1:
        raise ValueError(f'Column "{name.strip()}" is missing or ambiguous.')
    return matches[0]


def measure(table, field, aggregation, dimension=None):
    column = table[field]
    data_type = column.type
    if not (pa.types.is_integer(data_type) or pa.types.is_floating(data_type) or pa.types.is_decimal(data_type)):
        raise ValueError(f'Column "{field}" is stored as {data_type}. {aggregation.title()} requires a numeric column.')
    groups = defaultdict(lambda: [Decimal(0), 0])
    dimensions = table[dimension] if dimension else (None for _ in range(table.num_rows))
    with localcontext() as context:
        context.prec = 100
        for key, cell in zip(dimensions, column, strict=True):
            value = cell.as_py()
            if value is None:
                continue
            number = Decimal(str(value))
            if not number.is_finite():
                continue
            label = key.as_py() if dimension else None
            groups[label][0] += number
            groups[label][1] += 1
        if not groups:
            raise ValueError(f'Column "{field}" has no finite numeric values.')
        return {label: total / count if aggregation == "average" else total
                for label, (total, count) in groups.items()}


def simple_measurements(question, table):
    """Resolve counts and one explicitly named aggregate without model inference."""
    if re.search(r"\b(?:where|excluding|between|filtered|only)\b", question, re.I):
        return None
    if ranking := RANKING_QUESTION.search(question):
        dimension = resolve_field(table, ranking[1])
        field = resolve_field(table, ranking[3])
        totals = measure(table, field, "sum", dimension)
        extreme = (max if ranking[2].lower() == "highest" else min)(totals.values())
        return {f"Total {field} — {dimension}: {group}": format(value, "f")
                for group, value in totals.items() if value == extreme}
    if grouped := GROUPED_QUESTION.search(question):
        operation = "average" if grouped[1].lower().startswith(("average", "mean")) else "sum"
        field = resolve_field(table, grouped[2])
        dimension = resolve_field(table, grouped[3])
        groups = measure(table, field, operation, dimension)
        if len(groups) > 50:
            raise ValueError(f'Column "{dimension}" has too many groups. Select a narrower grouping.')
        return {f"{'Average' if operation == 'average' else 'Total'} {field} — {dimension}: {group}": format(value, "f")
                for group, value in groups.items()}
    rows, columns = ROW_COUNT.search(question), COLUMN_COUNT.search(question)
    aggregate = AGGREGATION.search(question)
    if not (rows or columns or aggregate):
        return None
    if re.search(r"\b(?:by|per|where|excluding|highest|lowest)\b", question, re.I):
        return None
    result = {}
    if rows:
        result["Rows"] = table.num_rows
    if columns:
        result["Columns"] = table.num_columns
    if aggregate:
        remainder = question[aggregate.end():]
        name = re.split(r"[?.!,;]|\s+(?:in|for|from|of)\s+", remainder, maxsplit=1)[0].strip()
        field = resolve_field(table, name)
        operation = "average" if aggregate[1].lower().startswith(("average", "mean")) else "sum"
        value = measure(table, field, operation)[None]
        result[f"{'Average' if operation == 'average' else 'Total'} {field}"] = format(value, "f")
    return result
