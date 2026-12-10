from __future__ import annotations

import csv
import hashlib
from datetime import date
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pytest

from app.multi_dataset_analytics import (
    AnalyticsSource,
    JoinKey,
    Metric,
    MultiDatasetAnalyticsError,
    execute_join_aggregation,
    execute_single_source_analysis,
)


CHECKSUM = "a" * 64
CSV_PATH = Path(r"C:\Users\NITHIN\Downloads\archive (4)\Indian_Students_Data.csv")


def source(table: pa.Table, checksum: str = CHECKSUM) -> AnalyticsSource:
    return AnalyticsSource("selected", 7, 11, 0, table, checksum)


def analyze(table: pa.Table, operation: str, column: str | None = None, limit: int | None = None):
    return execute_single_source_analysis(source(table), operation, column=column, limit=limit)["result"]


def test_empty_and_single_row():
    empty = pa.table({"amount": pa.array([], type=pa.int64()), "category": pa.array([], type=pa.string())})
    assert analyze(empty, "overview")["column_count"] == 2
    assert [item["count"] for item in analyze(empty, "missing")["columns"]] == [0, 0]
    assert analyze(empty, "duplicates")["percentage"] == 0
    assert analyze(empty, "sum", "amount")["value"] is None
    assert analyze(empty, "distribution", "category", 5)["values"] == []
    single = pa.table({"amount": [0], "category": ["x"]})
    assert analyze(single, "duplicates")["count"] == 0
    assert analyze(single, "sum", "amount")["value"] == 0


def test_missing_duplicate_numeric_and_ties():
    table = pa.table({
        "amount": pa.array([Decimal("-2"), Decimal("0"), None, Decimal("-2")], type=pa.decimal128(8, 0)),
        "category": ["b", "a", None, "b"],
    })
    assert analyze(table, "missing")["columns"] == [
        {"column": "amount", "count": 1, "percentage": 25.0},
        {"column": "category", "count": 1, "percentage": 25.0},
    ]
    assert analyze(table, "duplicates")["count"] == 1
    assert analyze(table, "sum", "amount")["value"] == -4
    assert analyze(table, "average", "amount")["value"] == pytest.approx(-4 / 3)
    assert analyze(table, "minimum", "amount")["value"] == -2
    assert analyze(table, "maximum", "amount")["value"] == 0
    assert analyze(table, "distribution", "category", 2)["values"] == [
        {"value": "b", "count": 2, "percentage": 50.0},
        {"value": "a", "count": 1, "percentage": 25.0},
    ]


def test_invalid_requests_and_date_types():
    table = pa.table({"amount": ["1", "bad"], "when": pa.array([date(2024, 1, 1), None], type=pa.date32())})
    with pytest.raises(MultiDatasetAnalyticsError, match="numeric"):
        analyze(table, "sum", "amount")
    for limit in (0, 101, -1):
        with pytest.raises(MultiDatasetAnalyticsError):
            analyze(table, "distribution", "amount", limit)
    with pytest.raises(MultiDatasetAnalyticsError):
        analyze(table, "sum", "missing")
    with pytest.raises(MultiDatasetAnalyticsError, match="date"):
        analyze(table, "date_range", "amount")
    assert analyze(table, "date_range", "when")["earliest"] == "2024-01-01"
    assert analyze(table, "monthly_count", "when")["months"] == [{"month": "2024-01", "count": 1}]
    dates = pa.table({"when": pa.array([date(2024, 3, 2), None, date(2023, 12, 31), date(2024, 1, 1)], type=pa.date32())})
    assert analyze(dates, "date_range", "when") == {
        "earliest": "2023-12-31", "latest": "2024-03-02",
        "valid_count": 3, "null_count": 1,
    }
    assert analyze(dates, "monthly_count", "when")["months"] == [
        {"month": "2023-12", "count": 1},
        {"month": "2024-01", "count": 1},
        {"month": "2024-03", "count": 1},
    ]


def test_high_cardinality_distribution_is_bounded():
    table = pa.table({"category": [f"value_{index}" for index in range(1000)]})
    assert len(analyze(table, "distribution", "category", 5)["values"]) == 5


@pytest.mark.skipif(not CSV_PATH.is_file(), reason="Local acceptance CSV is unavailable")
def test_real_csv_independent_expectations():
    checksum = hashlib.sha256(CSV_PATH.read_bytes()).hexdigest()
    assert checksum == "ea55f1cb73f4d2955af856833781a6796eeed2bd43b888e8be8e9b981b0ba378"
    with CSV_PATH.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 19955
    assert len(rows[0]) == 10
    expected_missing = {column: sum(row[column] == "" for row in rows) for column in rows[0]}
    expected_duplicates = len(rows) - len({tuple(row.items()) for row in rows})
    prices = [Decimal(row["price"]) for row in rows if row["price"]]
    expected_status = Counter(row["payment_status"] for row in rows)
    expected_courses = Counter(row["course_name"] for row in rows)
    table = pa.table({
        column: pa.array(
            [None if row[column] == "" else int(row[column]) if column in {"srno", "price"} else row[column] for row in rows]
        )
        for column in rows[0]
    })
    selected = source(table, checksum)
    overview = execute_single_source_analysis(selected, "overview")["result"]
    assert overview["column_count"] == 10
    assert [item["name"] for item in overview["columns"]] == list(rows[0])
    missing = execute_single_source_analysis(selected, "missing")["result"]
    assert {item["column"]: item["count"] for item in missing["columns"]} == expected_missing
    assert all(item["percentage"] == 100 * item["count"] / len(rows) for item in missing["columns"])
    assert execute_single_source_analysis(selected, "duplicates")["result"]["count"] == expected_duplicates
    assert execute_single_source_analysis(selected, "duplicates")["result"]["percentage"] == 100 * expected_duplicates / len(rows)
    for operation, expected in (
        ("sum", sum(prices)), ("average", sum(prices) / len(prices)),
        ("minimum", min(prices)), ("maximum", max(prices)),
    ):
        actual = execute_single_source_analysis(selected, operation, column="price")["result"]["value"]
        assert actual == pytest.approx(float(expected))
    distribution = execute_single_source_analysis(selected, "distribution", column="course_name", limit=5)["result"]
    expected_top = sorted(expected_courses.items(), key=lambda item: (-item[1], repr(item[0])))[:5]
    assert [(item["value"], item["count"]) for item in distribution["values"]] == expected_top
    assert distribution["null_count"] == expected_missing["course_name"]
    grouped_status = execute_join_aggregation(
        [selected], [], [JoinKey("selected", "payment_status")], [Metric("rows", "count")]
    )
    assert {item["selected.payment_status"]: item["rows"] for item in grouped_status["results"]} == expected_status
    grouped_price = execute_join_aggregation(
        [selected], [], [JoinKey("selected", "course_name")],
        [Metric("price_sum", "sum", JoinKey("selected", "price"))],
    )
    expected_price_by_course = {
        course: sum(Decimal(row["price"]) for row in rows if row["course_name"] == course and row["price"])
        for course in expected_courses
    }
    assert {item["selected.course_name"]: item["price_sum"] for item in grouped_price["results"]} == expected_price_by_course
