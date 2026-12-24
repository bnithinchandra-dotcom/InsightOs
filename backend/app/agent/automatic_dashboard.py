"""Choose and compute a dashboard from one verified, authorized dataset table."""

import re
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import date
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.agent.contracts import AgentOutcome, ProviderError, UsageMetadata
from app.agent.dataset_measurements import measure, resolve_field
from app.agent.visualization_contract import build_visualization_candidates
from app.auth import Principal
from app.agent.visualization_planner import (
    create_dashboard_planner_router,
    plan_dashboard_visualizations,
    visualization_planner_enabled,
)

_DASHBOARD_REQUEST = re.compile(r"\b(?:build|create|generate|make|design|show)\b.{0,140}\bdashboard\b", re.I)
_REQUESTED_TITLE = re.compile(r'\bdashboard\s+(?:titled|named|called)\s+(?:"([^"]+)"|“([^”]+)”|(.+?)(?=\s+(?:from|using|with|for)\s|[.!?](?=\s|$)|\n|$))', re.I)
_GROUPED_CHART = re.compile(
    r"\b(horizontal bar|bar) chart of (total|sum of|average|mean of)\s+(.+?)\s+by\s+(.+?)"
    r"(?=\s+and\s+(?:a\s+)?(?:horizontal bar|bar) chart|[.!;,\n]|$)", re.I,
)
_AMOUNT_COLUMNS = ("fee_paid", "fees_paid", "amount_paid", "fee", "fees", "price", "amount")
_PAID = {"captured", "paid", "succeeded", "successful", "success", "settled", "completed"}
_AMBIGUOUS = {"", "unknown", "missing"}
_NUMBER = re.compile(r"[+-]?\d{1,15}(?:\.\d{1,8})?")
_LOCAL_DATE = re.compile(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$")


def _month(value, day_first: bool | None):
    text = str(value or "").strip()
    try:
        local = _LOCAL_DATE.fullmatch(text)
        if local:
            if day_first is None:
                return None
            first, second, year = map(int, local.groups())
            month, day = (second, first) if day_first else (first, second)
            parsed = date(year, month, day)
        else:
            parsed = date.fromisoformat(text[:10])
        return parsed.isoformat()[:7]
    except ValueError:
        return None


def _numeric_value(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def _chart(title, dimension, measure, values, *, chart_type="bar"):
    pairs = list(values)
    return {
        "title": title, "chart_type": chart_type, "x_field": dimension, "y_field": measure,
        "data": {"labels": [label for label, _ in pairs], "series": [{
            "name": measure, "values": [float(value) for _, value in pairs],
        }]},
    }


def _combo_chart(title, dimension, value_measure, count_measure, values, counts):
    labels = sorted(values)
    return {
        "title": title,
        "chart_type": "combo",
        "x_field": dimension,
        "y_field": value_measure,
        "data": {
            "labels": labels,
            "series": [
                {
                    "name": value_measure,
                    "display_type": "bar",
                    "axis": "left",
                    "values": [float(values[label]) for label in labels],
                },
                {
                    "name": count_measure,
                    "display_type": "line",
                    "axis": "right",
                    "values": [counts[label] for label in labels],
                },
            ],
        },
    }


def _payment_report(table, fields):
    amount_key = next((key for key in _AMOUNT_COLUMNS if key in fields), None)
    if amount_key is None:
        return None
    columns = [key for key in (amount_key, "payment_status", "state", "course_name", "payment_date") if key in fields]
    status_counts = Counter()
    by_state = defaultdict(Decimal)
    by_course = defaultdict(Decimal)
    by_month = defaultdict(Decimal)
    by_month_count = Counter()
    count = invalid = 0
    total = Decimal(0)
    date_orders = set()
    if "payment_date" in fields:
        for chunk in table[fields["payment_date"]].chunks:
            for value in chunk:
                match = _LOCAL_DATE.fullmatch(str(value.as_py() or "").strip())
                if match:
                    first, second = map(int, match.groups()[:2])
                    if 1 <= second <= 12 < first <= 31:
                        date_orders.add(True)
                    elif 1 <= first <= 12 < second <= 31:
                        date_orders.add(False)
    day_first = next(iter(date_orders)) if len(date_orders) == 1 else None
    for batch in table.select([fields[key] for key in columns]).to_batches(max_chunksize=2048):
        for values in batch.to_pylist():
            status = str(values.get(fields.get("payment_status")) or "").strip().lower()
            if "payment_status" in fields:
                status_counts[status if status in _PAID | {"failed", "refunded", "authorized", "created", "pending"} else "Other"] += 1
                if status not in _PAID:
                    continue
            amount = str(values[fields[amount_key]]).strip()
            if not _NUMBER.fullmatch(amount):
                invalid += 1
                continue
            parsed = Decimal(amount)
            count += 1
            total += parsed
            if "state" in fields:
                state = str(values.get(fields["state"]) or "").strip()[:60]
                by_state[state or "Unknown"] += parsed
            if "course_name" in fields:
                course = str(values.get(fields["course_name"]) or "").strip()[:80]
                by_course[course or "Unknown"] += parsed
            month = _month(values.get(fields.get("payment_date")), day_first)
            if month:
                by_month[month] += parsed
                by_month_count[month] += 1
    if not count:
        return None
    confirmed = "payment_status" in fields or amount_key in {"fee_paid", "fees_paid", "amount_paid"}
    measure = "Recorded paid fees" if confirmed else "Recorded amounts"
    charts = []
    if by_state:
        charts.append(_chart(f"{measure} by state", "State", measure, sorted(by_state.items(), key=lambda item: (-item[1], item[0]))[:15], chart_type="horizontal_bar"))
    if by_month:
        monthly = sorted(by_month)[-24:]
        if len(monthly) > 1:
            charts.append(_combo_chart(
                f"Monthly {measure.lower()} and payment volume",
                "Month",
                measure,
                "Included payment rows",
                {month: by_month[month] for month in monthly},
                by_month_count,
            ))
        else:
            charts.append(_chart(f"Monthly {measure.lower()}", "Month", measure, sorted(by_month.items()), chart_type="line"))
    if by_course:
        charts.append(_chart(f"{measure} by course", "Course", measure, sorted(by_course.items(), key=lambda item: (-item[1], item[0]))[:12], chart_type="horizontal_bar"))
    if status_counts:
        charts.append(_chart("Payment status breakdown", "Status", "Records", status_counts.most_common(), chart_type="donut"))
    if not charts:
        charts.append(_chart(measure, "Scope", measure, [("All included records", total)]))
    metrics = [
        {"label": f"Total {measure.lower()}", "value": float(total)},
        {"label": "Included payment rows" if confirmed else "Rows with a valid amount", "value": count},
        {"label": "Average per included row", "value": float(round(total / count, 2))},
        {"label": "Source rows", "value": table.num_rows},
    ]
    if by_month:
        monthly = sorted(by_month.items())[-6:]
        latest_total = monthly[-1][1]
        latest_metric = {
            "label": f"Latest month {measure.lower()}",
            "value": float(latest_total),
            "sparkline": [float(value) for _, value in monthly],
        }
        if len(monthly) > 1 and monthly[-2][1] != 0:
            latest_metric["comparison_percent"] = float(
                (latest_total - monthly[-2][1]) / abs(monthly[-2][1]) * 100
            )
            latest_metric["comparison_label"] = "vs previous month"
        metrics.append(latest_metric)
    if by_state:
        metrics.append({"label": "States represented", "value": sum(label.lower() not in _AMBIGUOUS for label in by_state)})
    summary = (
        "Fees include recorded successful payments only." if "payment_status" in fields
        else "Amounts are based on the recorded column. Payment status was unavailable."
    )
    if invalid:
        summary += f" {invalid} included rows were skipped because the amount was missing or invalid."
    return metrics, charts, summary


def _commerce_report(table, fields):
    required = (
        "total_price",
        "quantity",
        "customer_id",
        "order_date",
        "category",
        "region",
        "product_name",
        "shipping_status",
    )
    if any(field not in fields for field in required):
        return None

    customer_column = fields["customer_id"]
    product_column = fields["product_name"]
    selected = list(dict.fromkeys(
        fields[key]
        for key in (*required, "customer_id", "product_name")
        if key in fields
    ))
    revenue = Decimal(0)
    units = Decimal(0)
    valid_orders = 0
    customers = set()
    revenue_by_month = Counter()
    revenue_by_category = Counter()
    revenue_by_region = Counter()
    quantity_by_product = Counter()
    shipping_statuses = Counter()
    order_values = []

    for batch in table.select(selected).to_batches(max_chunksize=4096):
        for row in batch.to_pylist():
            amount = _numeric_value(row[fields["total_price"]])
            quantity = _numeric_value(row[fields["quantity"]])
            if amount is not None:
                valid_orders += 1
                revenue += amount
                order_values.append(amount)
                month = _month(row[fields["order_date"]], None)
                if month:
                    revenue_by_month[month] += amount
                category = str(row[fields["category"]] or "").strip()[:60] or "Unknown"
                region = str(row[fields["region"]] or "").strip()[:60] or "Unknown"
                revenue_by_category[category] += amount
                revenue_by_region[region] += amount
            if quantity is not None:
                units += quantity
                if product_column is not None:
                    product = str(row[product_column] or "").strip()[:80] or "Unknown"
                    quantity_by_product[product] += quantity
            if customer_column is not None:
                customer = str(row[customer_column] or "").strip()
                if customer and customer.casefold() not in _AMBIGUOUS:
                    customers.add(customer)
            status = str(row[fields["shipping_status"]] or "").strip()[:60] or "Unknown"
            shipping_statuses[status] += 1

    if not valid_orders:
        return None

    row_count = table.num_rows
    metrics = [
        {"label": "Total revenue", "value": float(revenue)},
        {"label": "Orders", "value": row_count},
        {"label": "Unique customers", "value": len(customers)},
        {"label": "Units sold", "value": float(units)},
        {"label": "Average order value", "value": float(revenue / valid_orders)},
    ]
    charts = [
        _chart(
            "Monthly revenue",
            fields["order_date"],
            "Revenue",
            sorted(revenue_by_month.items()),
            chart_type="line",
        ),
        _chart(
            "Revenue by category",
            fields["category"],
            "Revenue",
            sorted(revenue_by_category.items(), key=lambda item: (-item[1], item[0])),
            chart_type="horizontal_bar",
        ),
        _chart(
            "Shipping status distribution",
            fields["shipping_status"],
            "Orders",
            sorted(shipping_statuses.items(), key=lambda item: (-item[1], item[0])),
            chart_type="donut",
        ),
    ]
    charts.append(_chart(
        "Units sold by product",
        product_column,
        "Units sold",
        sorted(quantity_by_product.items(), key=lambda item: (-item[1], item[0])),
        chart_type="bar",
    ))

    low, high = min(order_values), max(order_values)
    bin_count = min(8, max(2, int(len(order_values) ** 0.5))) if low != high else 1
    width = (high - low) / bin_count if bin_count > 1 else Decimal(1)
    counts = [0] * bin_count
    for value in order_values:
        index = min(bin_count - 1, int((value - low) / width)) if bin_count > 1 else 0
        counts[index] += 1
    charts.append(_chart(
        "Order value distribution",
        fields["total_price"],
        "Orders",
        [
            (f"{low + index * width:.2f}–{low + (index + 1) * width:.2f}", count)
            for index, count in enumerate(counts)
        ],
        chart_type="histogram",
    ))

    summary = (
        f"Analyzed {row_count} orders with {valid_orders} valid total-price values. "
        "Revenue is the sum of Total Price; average order value uses orders with a valid total price."
    )
    return metrics, charts, summary


def _generic_report(table, fields):
    import pyarrow as pa

    identifier_tokens = ("email", "name", "phone", "address", "password", "token", "secret", "customer_id", "user_id")
    date_tokens = ("date", "time", "timestamp", "month", "period")
    metadata = []
    for normalized, original in fields.items():
        column_type = table.schema.field(original).type
        if pa.types.is_dictionary(column_type):
            column_type = column_type.value_type
        metadata.append((normalized, original, column_type))

    def is_identifier(name):
        return any(token in name for token in identifier_tokens) or name == "id" or name.endswith("_id")

    numeric = [
        (normalized, original)
        for normalized, original, column_type in metadata
        if not is_identifier(normalized)
        and (pa.types.is_integer(column_type) or pa.types.is_floating(column_type) or pa.types.is_decimal(column_type))
    ]
    date_fields = [
        (normalized, original)
        for normalized, original, column_type in metadata
        if any(token in normalized for token in date_tokens)
        or pa.types.is_date(column_type)
        or pa.types.is_timestamp(column_type)
    ]
    categorical = [
        (normalized, original)
        for normalized, original, column_type in metadata
        if not is_identifier(normalized)
        and not any(token in normalized for token in date_tokens)
        and (pa.types.is_string(column_type) or pa.types.is_large_string(column_type) or pa.types.is_boolean(column_type))
    ]
    preferred = ("region", "country", "state", "category", "status", "type", "segment", "department")
    categorical.sort(key=lambda item: (
        next((index for index, token in enumerate(preferred) if token in item[0]), len(preferred)),
        item[0],
    ))

    target_names = {"target", "goal", "quota", "sales_target", "revenue_target", "target_amount", "goal_amount", "quota_amount"}
    target = next((pair for pair in numeric if pair[0] in target_names or pair[0].endswith("_target")), None)
    measures = [pair for pair in numeric if pair != target]
    measure = measures[0] if measures else None
    second_measure = measures[1] if len(measures) > 1 else None
    dimension = categorical[0] if categorical else None
    second_dimension = categorical[1] if len(categorical) > 1 else None
    selected = []
    for pair in (measure, second_measure, target, date_fields[0] if date_fields else None, dimension, second_dimension):
        if pair and pair[1] not in selected:
            selected.append(pair[1])

    totals = Counter()
    category_values = Counter()
    category_totals = Counter()
    heatmap_values = Counter()
    heatmap_categories = (set(), set())
    monthly_totals = Counter()
    monthly_counts = Counter()
    monthly_series = Counter()
    target_values = Counter()
    scatter_points = []
    if selected:
        for batch in table.select(selected).to_batches(max_chunksize=4096):
            for row in batch.to_pylist():
                value = _numeric_value(row.get(measure[1])) if measure else None
                category = None
                if measure and value is not None:
                    totals["count"] += 1
                    totals["sum"] += value
                    totals["min"] = min(totals.get("min", value), value)
                    totals["max"] = max(totals.get("max", value), value)
                target_value = _numeric_value(row.get(target[1])) if target else None
                if target_value is not None and target_value > 0:
                    target_values[target_value] += 1
                if dimension:
                    raw_category = row.get(dimension[1])
                    category = "" if raw_category is None else str(raw_category).strip()[:60]
                    if not category:
                        category = None
                    if category:
                        category_values[category] += 1
                        if value is not None:
                            category_totals[category] += value
                        if second_dimension:
                            raw_series = row.get(second_dimension[1])
                            series_name = "" if raw_series is None else str(raw_series).strip()[:60]
                            if series_name:
                                heatmap_categories[0].add(category)
                                heatmap_categories[1].add(series_name)
                                if value is not None:
                                    heatmap_values[(category, series_name)] += value
                if date_fields and value is not None:
                    month = _month(row.get(date_fields[0][1]), None)
                    if month:
                        monthly_totals[month] += value
                        monthly_counts[month] += 1
                        if category:
                            monthly_series[(month, category)] += value
                if second_measure:
                    x_value = _numeric_value(row.get(measure[1]))
                    y_value = _numeric_value(row.get(second_measure[1]))
                    if x_value is not None and y_value is not None and len(scatter_points) < 200:
                        scatter_points.append({"x": float(x_value), "y": float(y_value), "series": None})

    missing = sorted(
        ((field, table[field].null_count) for field in table.column_names),
        key=lambda item: (-item[1], item[0]),
    )
    metrics = [
        {"label": "Rows", "value": table.num_rows},
        {"label": "Columns", "value": table.num_columns},
        {"label": "Empty cells stored as null", "value": sum(count for _, count in missing)},
    ]
    if measure and totals["count"]:
        metrics.extend([
            {"label": f"Total {measure[1]}", "value": float(totals["sum"])},
            {"label": f"Average {measure[1]}", "value": float(totals["sum"] / totals["count"])},
        ])
        if target and len(target_values) == 1 and totals["sum"] >= 0:
            target_value = next(iter(target_values))
            metrics.append({
                "label": f"{measure[1]} target progress",
                "value": float(totals["sum"]),
                "target_value": float(target_value),
                "progress_percent": float(totals["sum"] / target_value * 100),
            })
        if monthly_totals:
            monthly = sorted(monthly_totals.items())[-6:]
            latest = monthly[-1][1]
            latest_metric = {
                "label": f"Latest month {measure[1]}",
                "value": float(latest),
                "sparkline": [float(value) for _, value in monthly],
            }
            if len(monthly) > 1 and monthly[-2][1] != 0:
                latest_metric["comparison_percent"] = float(
                    (latest - monthly[-2][1]) / abs(monthly[-2][1]) * 100
                )
                latest_metric["comparison_label"] = "vs previous month"
            metrics.append(latest_metric)

    charts = []
    if measure and monthly_totals:
        months = sorted(monthly_totals)[-24:]
        trend_categories = sorted({category for month, category in monthly_series if month in months})
        if 2 <= len(trend_categories) <= 5:
            line_series = [{
                "name": category,
                "values": [float(monthly_series[(month, category)]) if (month, category) in monthly_series else None for month in months],
            } for category in trend_categories]
            charts.append({
                "title": f"Monthly {measure[1]} by {dimension[1]}",
                "chart_type": "line",
                "x_field": date_fields[0][1],
                "y_field": measure[1],
                "series_field": dimension[1],
                "data": {"labels": months, "x_values": months, "series": line_series},
            })
            charts.append({
                "title": f"Monthly {measure[1]} split by {dimension[1]}",
                "chart_type": "stacked_bar",
                "x_field": date_fields[0][1],
                "y_field": measure[1],
                "series_field": dimension[1],
                "data": {"labels": months, "series": line_series},
            })
        elif len(months) > 1:
            charts.append(_combo_chart(
                f"Monthly {measure[1]} and record volume",
                date_fields[0][1],
                measure[1],
                "Records",
                {month: monthly_totals[month] for month in months},
                monthly_counts,
            ))
        else:
            charts.append(_chart(
                f"Monthly {measure[1]}",
                date_fields[0][1],
                measure[1],
                [(month, monthly_totals[month]) for month in months],
                chart_type="line",
            ))
    if measure and dimension and category_totals:
        ranked = sorted(category_totals.items(), key=lambda item: (-item[1], item[0]))
        if len(category_values) <= 25:
            charts.append(_chart(
                f"{measure[1]} by {dimension[1]}",
                dimension[1],
                measure[1],
                ranked[:15],
                chart_type="horizontal_bar",
            ))
            if 2 <= len(ranked) <= 4 and all(value >= 0 for _, value in ranked):
                charts.append(_chart(
                    f"{measure[1]} mix by {dimension[1]}",
                    dimension[1],
                    measure[1],
                    ranked,
                    chart_type="donut",
                ))
    if len(category_values) in (2, 3, 4) and not category_totals:
        charts.append(_chart(
            f"Records by {dimension[1]}",
            dimension[1],
            "Records",
            category_values.most_common(),
            chart_type="donut",
        ))
    if (
        measure
        and second_dimension
        and 2 <= len(heatmap_categories[0]) <= 6
        and 2 <= len(heatmap_categories[1]) <= 6
    ):
        labels = sorted(heatmap_categories[0])
        series_names = sorted(heatmap_categories[1])
        charts.append({
            "title": f"{measure[1]} by {dimension[1]} and {second_dimension[1]}",
            "chart_type": "heatmap",
            "x_field": dimension[1],
            "y_field": measure[1],
            "series_field": second_dimension[1],
            "data": {
                "labels": labels,
                "series": [{
                    "name": series_name,
                    "values": [float(heatmap_values.get((label, series_name), 0)) for label in labels],
                } for series_name in series_names],
            },
        })
    if measure and totals["count"] >= 5:
        low, high = totals["min"], totals["max"]
        if low == high:
            bins = [(str(round(low, 2)), totals["count"])]
        else:
            bin_count = min(8, max(2, int(totals["count"] ** 0.5)))
            width = (high - low) / bin_count
            counts = [0] * bin_count
            for batch in table.select([measure[1]]).to_batches(max_chunksize=4096):
                for row in batch.to_pylist():
                    value = _numeric_value(row[measure[1]])
                    if value is not None:
                        index = min(bin_count - 1, int((value - low) / width))
                        counts[index] += 1
            bins = [
                (f"{low + index * width:.2f}–{low + (index + 1) * width:.2f}", count)
                for index, count in enumerate(counts)
            ]
        charts.append(_chart(
            f"Distribution of {measure[1]}",
            measure[1],
            "Records",
            bins,
            chart_type="histogram",
        ))
    if measure and second_measure and len(scatter_points) >= 2:
        charts.append({
            "title": f"{measure[1]} vs {second_measure[1]}",
            "chart_type": "scatter",
            "x_field": measure[1],
            "y_field": second_measure[1],
            "data": {"points": scatter_points},
        })
    if not charts and any(count for _, count in missing):
        charts.append(_chart(
            "Missing values by column",
            "Column",
            "Missing values",
            [(field, count) for field, count in missing if count],
            chart_type="horizontal_bar",
        ))
    summary = (
        "This overview uses verified rows and selects chart types from available numeric, "
        "date, and low-cardinality category fields. Identifier-like columns are excluded."
    )
    return metrics, charts, summary


def build_dashboard_report(source):
    table = source.table
    fields = {re.sub(r"[^a-z0-9]+", "_", field.strip().lower()).strip("_"): field for field in table.column_names}
    payment = _payment_report(table, fields)
    commerce = _commerce_report(table, fields) if payment is None else None
    if payment is not None:
        metrics, charts, summary = payment
    elif commerce is not None:
        metrics, charts, summary = commerce
    else:
        metrics, charts, summary = _generic_report(table, fields)
    return {
        "metrics": metrics, "charts": charts, "summary": summary,
        "provenance": {
            "dataset_id": source.dataset_id, "file_id": source.file_id, "table_index": source.table_index,
            "source_sha256": source.checksum, "normalized_artifact_sha256": source.artifact_sha256,
        },
    }


def _dashboard_field_types(table) -> dict[str, str]:
    import pyarrow as pa

    field_types: dict[str, str] = {}
    for field in table.schema:
        data_type = field.type
        if pa.types.is_dictionary(data_type):
            data_type = data_type.value_type
        if pa.types.is_boolean(data_type):
            field_types[field.name] = "boolean"
        elif pa.types.is_integer(data_type):
            field_types[field.name] = "integer"
        elif pa.types.is_floating(data_type) or pa.types.is_decimal(data_type):
            field_types[field.name] = "number"
        elif pa.types.is_date(data_type):
            field_types[field.name] = "date"
        elif pa.types.is_timestamp(data_type):
            field_types[field.name] = "datetime"
        elif pa.types.is_string(data_type) or pa.types.is_large_string(data_type):
            field_types[field.name] = "string"
    return field_types


def is_dashboard_generation_request(content: str, dataset_id: int | None) -> bool:
    return dataset_id is not None and _DASHBOARD_REQUEST.search(content) is not None


def apply_dashboard_instructions(report, question, table):
    title_match = _REQUESTED_TITLE.search(question)
    title = next((value.strip() for value in title_match.groups() if value), None) if title_match else None
    if title is not None and (len(title) > 255 or not title or any(ord(c) < 32 for c in title)):
        raise ValueError("The requested dashboard title must contain 1 to 255 printable characters.")
    chart_matches = list(_GROUPED_CHART.finditer(question))
    chart_mentions = re.findall(r"\b(?:bar|line|pie|donut|scatter|area|histogram) charts?\b", question, re.I)
    if chart_mentions and len(chart_mentions) != len(chart_matches):
        raise ValueError("Specify each supported chart as a bar chart of total or average measure by dimension.")
    if re.search(r"\b(?:filter(?:ed)?|excluding|where|format(?:ting)?|axis label|only include)\b", question, re.I):
        raise ValueError("This dashboard workflow does not support the requested filters or formatting instructions.")
    requested_metrics = re.search(r"\bshow\s+((?:total|average)\s+[^.\n]+?)(?=\s+with\s|[.!?]|$)", question, re.I)
    if requested_metrics:
        for requested in re.split(r"\s+and\s+|,\s*", requested_metrics[1].rstrip(" ,"), flags=re.I):
            operation, separator, name = requested.strip().partition(" ")
            if not separator or operation.lower() not in {"total", "average"}:
                raise ValueError("Each dashboard metric must specify a total or average and an existing column.")
            field = resolve_field(table, name)
            label = field if field.lower().startswith(f"{operation.lower()} ") else f"{operation.title()} {field}"
            value = measure(table, field, "sum" if operation.lower() == "total" else "average")[None]
            if not any(item["label"] == label for item in report["metrics"]):
                report["metrics"].append({"label": label, "value": float(value)})
    if not chart_matches:
        return title
    charts = []
    for kind, requested_aggregation, requested_measure, requested_dimension in (m.groups() for m in chart_matches):
        dimension = resolve_field(table, requested_dimension)
        field = resolve_field(table, requested_measure)
        operation = "average" if requested_aggregation.lower().startswith(("average", "mean")) else "sum"
        prefix = "Average" if operation == "average" else "Total"
        label = field if field.lower().startswith(f"{prefix.lower()} ") else f"{prefix} {field}"
        values = measure(table, field, operation, dimension)
        if len(values) > 50:
            raise ValueError(f'Column "{dimension}" has too many groups for this dashboard chart.')
        pairs = [(str(key) if key is not None else "(Missing)", value) for key, value in values.items()]
        chart = _chart(f"{label} by {dimension}", dimension, label,
                       sorted(pairs, key=lambda pair: (-pair[1], pair[0])),
                       chart_type=kind.lower().replace(" ", "_"))
        chart["aggregation"] = operation
        chart["source_measure"] = field
        field_types = {**_dashboard_field_types(table), label: "number"}
        if not build_visualization_candidates([chart], field_types):
            raise ValueError(f'The requested chart "{chart["title"]}" is not valid for the selected table.')
        charts.append(chart)
    report["charts"] = charts
    report["explicit_chart_instructions"] = True
    return title


def apply_dashboard_planning(report, planning):
    if not report.get("explicit_chart_instructions"):
        report["charts"] = planning.charts
        report["layout"] = planning.layout
    report["visualization_planning"] = {
        "status": planning.status,
        "fallback_used": planning.status in {"fallback", "partial"},
        "adapter_status": planning.adapter_status,
        "model": planning.model_name,
        "provenance": planning.provenance,
        "component_references": planning.component_references or [],
        "issues": planning.issues or [],
    }


def automatic_chat_dashboard(content: str, dataset_id: int | None, file_id: int | None, *,
                             owner: Principal, session_factory, dashboard_id: str,
                             conversation_id: int | None = None, presentation_runner=None,
                             admitted_revision: bool = False) -> AgentOutcome | None:
    if not admitted_revision and not _DASHBOARD_REQUEST.search(content):
        return None
    if dataset_id is None or file_id is None:
        if dataset_id is None:
            return None
        return AgentOutcome(status="blocked", assistant_text="Attach one dataset file and I’ll choose the metrics and charts for you.",
                            activities=(), structured_results=(), warnings=(), usage=UsageMetadata())
    from app.main import MultiDatasetSourceRequest, _load_multi_dataset_sources

    try:
        with session_factory() as session, ExitStack() as cleanup:
            source, = _load_multi_dataset_sources(session, [
                MultiDatasetSourceRequest(alias="selected", dataset_id=dataset_id, file_id=file_id, table_index=0),
            ], owner, cleanup)
            report = build_dashboard_report(source)
            requested_title = apply_dashboard_instructions(report, content, source.table)
            plan_router = None
            planning_failure_code = None
            planner_enabled = visualization_planner_enabled()
            if planner_enabled and presentation_runner is None:
                try:
                    plan_router = create_dashboard_planner_router()
                except ProviderError as error:
                    planning_failure_code = error.code
            planning = (presentation_runner or plan_dashboard_visualizations)(
                router=plan_router,
                objective=content,
                workflow_id=dashboard_id,
                conversation_id=conversation_id,
                engine_context={
                    "status": "succeeded",
                    "data": {
                        "dataset_id": dataset_id,
                        "file_id": file_id,
                        "source_fingerprint": source.checksum,
                        "result_type": "automatic_dashboard",
                        "result_identity": dashboard_id,
                    },
                },
                baseline_charts=report["charts"],
                field_types=_dashboard_field_types(source.table),
                enabled=planner_enabled,
                failure_code=planning_failure_code,
            )
            apply_dashboard_planning(report, planning)
    except ValueError as error:
        return AgentOutcome(status="blocked", assistant_text=str(error), activities=(),
                            structured_results=(), warnings=(), usage=UsageMetadata(),
                            error_code="dashboard_instructions_invalid")
    except HTTPException as error:
        text = "This file exceeds the dashboard analysis limits. Try a smaller extract." if error.status_code == 413 else "I couldn’t read a verified table from this file. Open My Data and check that the file is ready."
        return AgentOutcome(status="blocked", assistant_text=text, activities=(), structured_results=(),
                            warnings=(), usage=UsageMetadata(), error_code="dashboard_source_unavailable")
    title = requested_title or ("Dataset dashboard" if report["metrics"][0]["label"] == "Rows" else "Payments dashboard")
    return AgentOutcome(
        status="completed", assistant_text=f"I created **{title}**. {report['summary']}",
        activities=(), warnings=planning.warnings, usage=UsageMetadata(),
        structured_results=({"tool": "automatic_dashboard", "status": "succeeded", "summary": title,
                             "warnings": list(planning.warnings),
                             "data": {**report, "dashboard_id": dashboard_id}},),
    )
