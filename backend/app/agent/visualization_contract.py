from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator


_VISUALIZATION_DIR = (
    Path(__file__).resolve().parents[2]
    / "training"
    / "finetuning"
    / "visualization"
)
_FRONTEND_RENDERERS = {
    "bar",
    "donut",
    "heatmap",
    "histogram",
    "horizontal_bar",
    "line",
    "scatter",
    "stacked_bar",
}
_REASON_MESSAGES = {
    "unsupported_visualization": "A requested chart type is not supported.",
    "insufficient_verified_data": "There is not enough verified data for a requested chart.",
    "ambiguous_field_mapping": "A requested chart has an ambiguous field mapping.",
    "renderer_unavailable": "A requested chart has no supported renderer.",
    "analytics_recalculation_required": "That edit needs a new deterministic analytics result.",
}


class VisualizationContractError(ValueError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        category: str | None = None,
        component_id: str | None = None,
        field: str | None = None,
        fallback_available: bool = True,
    ):
        super().__init__(message)
        self.code = code
        self.category = category or _error_category(code)
        self.component_id = component_id
        self.field = field
        self.fallback_available = fallback_available

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "category": self.category,
            "component_id": self.component_id,
            "field": self.field,
            "message": _PUBLIC_ERROR_MESSAGES.get(
                self.code,
                "The visualization proposal was rejected by validation.",
            ),
            "fallback_available": self.fallback_available,
        }


_PUBLIC_ERROR_MESSAGES = {
    "plan_schema_invalid": "The visualization plan does not match the supported contract.",
    "plan_mode_invalid": "The visualization plan used an unsupported mode.",
    "plan_components_invalid": "No proposed chart matched a verified deterministic result.",
    "candidate_reference_invalid": "A chart reference did not match a verified result.",
    "result_reference_invalid": "A chart reference belongs to a different verified result.",
    "provenance_invalid": "The source identity for this chart could not be verified.",
    "field_unavailable": "A mapped field is not present in the verified result metadata.",
    "field_type_invalid": "A mapped field has a type incompatible with this visualization.",
    "field_mapping_invalid": "A visualization field mapping is invalid.",
    "encoding_missing": "A required visualization field mapping is missing.",
    "encoding_unsupported": "A visualization field mapping is not supported.",
    "cardinality_invalid": "The result has a field count outside the registered visualization limits.",
    "renderer_unavailable": "No compatible frontend renderer is available for this result.",
    "layout_invalid": "The proposed dashboard layout is outside the supported bounds.",
    "layout_reference_invalid": "The layout references a chart that is not in this dashboard.",
    "layout_overlap": "The proposed chart positions overlap.",
    "stale_revision": "The dashboard changed before this proposal could be validated.",
    "analytics_recalculation_required": "This edit requires a new deterministic analytics result.",
}


def _error_category(code: str) -> str:
    if "schema" in code or "contract" in code or "mode" in code:
        return "contract"
    if "layout" in code or "overlap" in code:
        return "layout"
    if "reference" in code or "provenance" in code or "revision" in code:
        return "provenance"
    if "renderer" in code or "visualization" in code:
        return "renderer"
    if (
        "field" in code
        or "encoding" in code
        or "cardinality" in code
        or "aggregation" in code
        or "configuration" in code
    ):
        return "field_semantics"
    if "adapter" in code:
        return "adapter"
    return "edit_validation"


@dataclass(frozen=True)
class VisualizationAdapterResult:
    charts: list[dict[str, Any]]
    layout: list[dict[str, Any]]
    component_references: list[dict[str, Any]]
    provenance: dict[str, Any]
    unsupported_requests: list[dict[str, Any]]
    issues: list[dict[str, Any]]
    status: Literal["adapted", "partial"]


@lru_cache(maxsize=1)
def load_plan_schema() -> dict[str, Any]:
    path = _VISUALIZATION_DIR / "output_schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


@lru_cache(maxsize=1)
def _plan_validator() -> Draft202012Validator:
    return Draft202012Validator(load_plan_schema())


@lru_cache(maxsize=1)
def _visualization_spec_validator() -> Draft202012Validator:
    return Draft202012Validator(load_plan_schema()["$defs"]["visualization_spec"])


@lru_cache(maxsize=1)
def load_visualization_registry() -> dict[str, Any]:
    path = _VISUALIZATION_DIR / "registry.json"
    registry = json.loads(path.read_text(encoding="utf-8"))
    visualizations = registry.get("visualizations")
    if not isinstance(visualizations, list):
        raise VisualizationContractError("registry_invalid", "Visualization registry is invalid.")
    ids = [row.get("id") for row in visualizations if isinstance(row, dict)]
    if len(ids) != len(visualizations) or len(ids) != len(set(ids)):
        raise VisualizationContractError("registry_invalid", "Visualization registry is invalid.")
    renderers = [
        row["frontend_renderer"]
        for row in visualizations
        if isinstance(row.get("frontend_renderer"), str)
    ]
    for row in visualizations:
        limits = row.get("data_limits", {})
        if not isinstance(limits, dict) or any(
            not isinstance(bound, dict)
            or type(bound.get("max")) is not int
            or bound["max"] < 1
            for bound in limits.values()
        ):
            raise VisualizationContractError(
                "registry_limits_invalid",
                "The visualization registry contains invalid renderer limits.",
                category="contract",
            )
    if (
        len(renderers) != sum("frontend_renderer" in row for row in visualizations)
        or any(renderer not in _FRONTEND_RENDERERS for renderer in renderers)
    ):
        raise VisualizationContractError(
            "registry_renderer_invalid",
            "The visualization registry contains an unsupported frontend renderer.",
        )
    return registry


@lru_cache(maxsize=1)
def _renderer_map() -> dict[str, str]:
    return {
        row["id"]: row["frontend_renderer"]
        for row in load_visualization_registry()["visualizations"]
        if isinstance(row.get("frontend_renderer"), str)
    }


def normalize_result_provenance(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {"status": "unverified"}
    allowed = {
        "dataset_id",
        "file_id",
        "source_fingerprint",
        "result_type",
        "result_identity",
        "status",
    }
    if set(value) - allowed:
        raise VisualizationContractError(
            "provenance_invalid",
            "The source identity contains unsupported fields.",
            category="provenance",
        )
    normalized = {key: value[key] for key in allowed if key in value}
    for key in ("dataset_id", "file_id"):
        if key in normalized and (
            type(normalized[key]) is not int or normalized[key] <= 0
        ):
            raise VisualizationContractError(
                "provenance_invalid",
                "The source identity contains an invalid dataset or file identifier.",
                category="provenance",
            )
    fingerprint = normalized.get("source_fingerprint")
    if fingerprint is not None and (
        not isinstance(fingerprint, str)
        or not re.fullmatch(r"[a-fA-F0-9]{64}", fingerprint)
    ):
        raise VisualizationContractError(
            "provenance_invalid",
            "The source identity contains an invalid fingerprint.",
            category="provenance",
        )
    for key in ("result_type", "result_identity"):
        if key in normalized and (
            not isinstance(normalized[key], str)
            or not normalized[key]
            or len(normalized[key]) > 128
        ):
            raise VisualizationContractError(
                "provenance_invalid",
                "The source identity contains an invalid result reference.",
                category="provenance",
            )
    required = {
        "dataset_id",
        "file_id",
        "source_fingerprint",
        "result_type",
        "result_identity",
    }
    status = (
        "verified" if required <= normalized.keys() else "unverified"
    )
    if "status" in normalized and normalized["status"] != status:
        raise VisualizationContractError(
            "provenance_invalid",
            "The source identity status does not match its verified fields.",
            category="provenance",
        )
    normalized["status"] = status
    if status == "verified":
        normalized["source_fingerprint"] = fingerprint.lower()
    return normalized


def provenance_matches_result(
    provenance: dict[str, Any],
    result_data: Any,
) -> bool:
    if not isinstance(result_data, dict):
        return False
    for key in (
        "dataset_id",
        "file_id",
        "source_fingerprint",
        "result_type",
        "result_identity",
    ):
        actual = result_data.get(key)
        expected = provenance.get(key)
        if actual is None:
            continue
        if key == "source_fingerprint":
            if (
                not isinstance(actual, str)
                or not re.fullmatch(r"[a-fA-F0-9]{64}", actual)
                or actual.lower() != expected
            ):
                return False
        elif key in {"dataset_id", "file_id"} and type(actual) is not int:
            return False
        elif key in {"result_type", "result_identity"} and not isinstance(actual, str):
            return False
        elif actual != expected:
            return False
    return True


def _result_reference(
    chart_index: int,
    provenance: dict[str, Any],
    chart: dict[str, Any] | None = None,
) -> str:
    if provenance.get("status") != "verified":
        return f"chart-{chart_index}"
    identity = {
        key: provenance[key]
        for key in (
            "dataset_id",
            "file_id",
            "source_fingerprint",
            "result_type",
            "result_identity",
        )
    }
    identity["chart_index"] = chart_index
    identity["chart"] = chart
    encoded = json.dumps(
        identity,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"result-{hashlib.sha256(encoded).hexdigest()}"


def _validate_component_schema(specification: dict[str, Any]) -> None:
    errors = sorted(
        _visualization_spec_validator().iter_errors(specification),
        key=lambda error: (list(error.path), error.message),
    )
    if errors:
        raise VisualizationContractError(
            "visualization_spec_invalid",
            f"Visualization specification is invalid: {errors[0].message}",
        )


def _mapped_fields(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [field for field in value if isinstance(field, str)]
    if isinstance(value, dict):
        fields = value.get("fields")
        if isinstance(fields, str):
            return [fields]
        if isinstance(fields, list):
            return [field for field in fields if isinstance(field, str)]
    return []


def validate_visualization_spec(
    specification: dict[str, Any],
    field_types: dict[str, str],
    cardinalities: dict[str, int],
) -> None:
    _validate_component_schema(specification)
    entries = {
        row["id"]: row
        for row in load_visualization_registry()["visualizations"]
    }
    visual_id = specification.get("visualization_id")
    entry = entries.get(visual_id)
    if entry is None:
        raise VisualizationContractError(
            "unsupported_visualization",
            "The visualization identifier is not registered.",
        )

    mappings = specification["data_mappings"]
    missing = sorted(set(entry["encodings"]["required"]) - set(mappings))
    if missing:
        raise VisualizationContractError(
            "encoding_missing",
            f"The visualization is missing required encoding(s): {', '.join(missing)}.",
        )

    referenced: set[str] = set()
    accepted_encodings = set(entry["encodings"]["required"]) | set(entry["encodings"]["optional"])
    for encoding, value in mappings.items():
        if encoding not in accepted_encodings:
            raise VisualizationContractError(
                "encoding_unsupported",
                "The visualization contains an unsupported data encoding.",
            )
        mapped = _mapped_fields(value)
        if not mapped:
            raise VisualizationContractError(
                "field_mapping_invalid",
                "A visualization encoding has no valid field mapping.",
            )
        limits = entry["cardinality"].get(encoding)
        count = cardinalities.get(encoding, len(mapped))
        if limits and not limits.get("min", 0) <= count <= limits.get("max", count):
            raise VisualizationContractError(
                "cardinality_invalid",
                f"Cardinality is outside the registered limits for {encoding}.",
            )
        for field in mapped:
            actual_type = field_types.get(field)
            if actual_type is None:
                raise VisualizationContractError(
                    "field_unavailable",
                    "A visualization references a field without verified metadata.",
                )
            referenced.add(field)
            if actual_type not in entry["accepted_types"][encoding]:
                raise VisualizationContractError(
                    "field_type_invalid",
                    f"Field type is incompatible with the {encoding} encoding.",
                    category="field_semantics",
                    field=field,
                )
        aggregation = value.get("aggregation") if isinstance(value, dict) else None
        if aggregation is not None and (
            aggregation not in {"count", "sum", "avg", "min", "max", "distinct_count", "none"}
            or aggregation in {"sum", "avg", "min", "max"}
            and any(
                field_types[field] not in {"integer", "number"}
                for field in mapped
            )
        ):
            raise VisualizationContractError(
                "aggregation_invalid",
                "A mapped aggregation is incompatible with its verified field.",
                category="field_semantics",
            )
    for encoding, count in cardinalities.items():
        limits = entry["cardinality"].get(encoding)
        if limits and (
            type(count) is not int
            or count < limits.get("min", 0)
            or count > limits.get("max", count)
        ):
            raise VisualizationContractError(
                "cardinality_invalid",
                f"Cardinality is outside the registered limits for {encoding}.",
                category="field_semantics",
            )

    for reference in specification["aggregation"]["references"]:
        field = reference["field"]
        if field not in field_types:
            raise VisualizationContractError(
                "field_unavailable",
                "An aggregation references a field without verified metadata.",
            )
        operation = reference["operation"]
        if operation in {"sum", "avg", "min", "max"} and field_types[field] not in {
            "integer",
            "number",
        }:
            raise VisualizationContractError(
                "aggregation_invalid",
                "A numeric aggregation references a non-numeric field.",
                category="field_semantics",
                field=field,
            )
        referenced.add(field)
    for field in specification["tooltip"]["fields"]:
        if field not in field_types:
            raise VisualizationContractError(
                "field_unavailable",
                "A tooltip references a field without verified metadata.",
            )
        referenced.add(field)

    for option, value in specification.get("configuration", {}).items():
        definition = entry["configuration_options"].get(option)
        if definition is None:
            raise VisualizationContractError(
                "configuration_unsupported",
                "The visualization contains an unsupported configuration option.",
            )
        allowed_values = definition.get("allowed_values")
        if allowed_values is not None and value not in allowed_values:
            raise VisualizationContractError(
                "configuration_invalid",
                "A visualization configuration value is not allowed.",
            )

    for axis, field in specification.get("axis", {}).items():
        if not axis.endswith("_title") and field not in referenced:
            raise VisualizationContractError(
                "axis_field_unavailable",
                "An axis references a field outside the verified mappings.",
            )
    series_field = specification.get("series", {}).get("field")
    if series_field is not None and series_field not in referenced:
        raise VisualizationContractError(
            "series_field_unavailable",
            "A series references a field outside the verified mappings.",
        )
    for dimension in ("width", "height"):
        value = specification["layout"][dimension]
        if isinstance(value, int) and value <= 0:
            raise VisualizationContractError(
                "layout_invalid",
                "Visualization dimensions must be positive.",
            )
        if isinstance(value, str) and value not in {"auto", "100%", "responsive"}:
            raise VisualizationContractError(
                "layout_invalid",
                "Visualization dimensions use an unsupported value.",
            )


def _number_values(chart: dict[str, Any]) -> list[float]:
    data = chart.get("data")
    series = data.get("series") if isinstance(data, dict) else None
    if not isinstance(series, list):
        return []
    values: list[float] = []
    for item in series:
        if not isinstance(item, dict) or not isinstance(item.get("values"), list):
            return []
        for value in item["values"]:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return []
            if not math.isfinite(value):
                return []
            values.append(float(value))
    return values


def _date_values(values: list[Any]) -> bool:
    if not values:
        return False
    parsed = []
    for value in values:
        if not isinstance(value, str):
            return False
        try:
            if re.fullmatch(r"\d{4}-\d{2}", value):
                result = datetime.strptime(value, "%Y-%m")
            else:
                iso_value = value.replace("Z", "+00:00")
                try:
                    result = datetime.fromisoformat(iso_value)
                except ValueError:
                    result = datetime.combine(date.fromisoformat(value), datetime.min.time())
                if result.tzinfo is not None:
                    result = result.astimezone(timezone.utc).replace(tzinfo=None)
        except ValueError:
            return False
        parsed.append(result)
    return all(left < right for left, right in zip(parsed, parsed[1:]))


def _field_type(
    field: str,
    known_types: dict[str, str],
    inferred_type: str,
) -> str | None:
    known = known_types.get(field)
    if known is None:
        return None
    if inferred_type == "date" and known in {"string", "category"}:
        return inferred_type
    return known


def _make_specification(
    chart: dict[str, Any],
    visual_id: str,
    mappings: dict[str, str],
    field_types: dict[str, str],
    cardinalities: dict[str, int],
) -> dict[str, Any]:
    registry_entry = next(
        row
        for row in load_visualization_registry()["visualizations"]
        if row["id"] == visual_id
    )
    title = chart.get("title")
    if not isinstance(title, str) or not title.strip():
        title = registry_entry["display_name"]
    mapped_fields = list(dict.fromkeys(mappings.values()))
    series_field = mappings.get("series")
    series_count = cardinalities.get("series", 0)
    specification: dict[str, Any] = {
        "schema_version": 1,
        "visualization_id": visual_id,
        "purpose": registry_entry["analytical_purposes"][0],
        "data_mappings": mappings,
        "aggregation": {"references": []},
        "formatting": {},
        "legend": {
            "visible": series_count > 1,
            **({"position": "bottom"} if series_count > 1 else {}),
        },
        "tooltip": {"enabled": True, "fields": mapped_fields},
        "layout": {"width": 640, "height": 360, "title": title[:120]},
        "accessibility": {
            "text_alternative": registry_entry["accessibility"],
            "color_mode": "color_with_labels",
            "keyboard_interaction": True,
        },
        "rationale": f"Use the verified {registry_entry['display_name'].lower()} renderer for the existing deterministic result.",
        "fallback": False,
    }
    if "category" in mappings:
        specification["axis"] = {"x": mappings["category"]}
    elif "time" in mappings:
        specification["axis"] = {"x": mappings["time"]}
    elif "x_measure" in mappings:
        specification["axis"] = {
            "x": mappings["x_measure"],
            "y": mappings["y_measure"],
        }
    elif visual_id == "heatmap":
        specification["axis"] = {"x": mappings["x"], "y": mappings["y"]}
    if series_field is not None:
        specification["series"] = {
            "field": series_field,
            "stacked": visual_id == "stacked_bar",
            "normalized": False,
        }
    if visual_id == "ranked_bar":
        specification["configuration"] = {
            "orientation": "horizontal",
            "sort": "descending",
        }
    validate_visualization_spec(specification, field_types, cardinalities)
    return specification


def build_visualization_candidates(
    charts: list[dict[str, Any]],
    field_types: dict[str, str] | None = None,
    provenance: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    known_types = field_types or {}
    verified_provenance = normalize_result_provenance(provenance)
    renderers = _renderer_map()
    candidates: list[dict[str, Any]] = []
    for index, chart in enumerate(charts):
        if not isinstance(chart, dict) or not isinstance(chart.get("data"), dict):
            continue
        chart_type = str(chart.get("chart_type", "")).lower()
        data = chart["data"]
        labels = data.get("labels")
        series = data.get("series")
        if not isinstance(labels, list) or not isinstance(series, list):
            labels = []
            series = []
        is_scatter = chart_type == "scatter"
        values = _number_values(chart)
        if is_scatter:
            points = data.get("points")
            values = (
                [
                    float(point[axis])
                    for point in points
                    for axis in ("x", "y")
                    if isinstance(point, dict)
                    and isinstance(point.get(axis), (int, float))
                    and not isinstance(point.get(axis), bool)
                    and math.isfinite(point[axis])
                ]
                if isinstance(points, list)
                else []
            )
        if not values or (not is_scatter and len(series) < 1):
            continue
        series_names = [
            item.get("name")
            for item in series
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ]
        if len(series_names) != len(series):
            continue
        if any(not name.strip() for name in series_names) or len(set(series_names)) != len(series_names):
            continue
        visual_id: str | None = None
        mappings: dict[str, str] = {}
        counts: dict[str, int] = {}
        candidate_types: dict[str, str] = dict(known_types)

        x_field = chart.get("x_field")
        y_field = chart.get("y_field")
        series_field = chart.get("series_field")
        numeric_values = is_scatter or all(
            len(item.get("values", [])) == len(labels) for item in series
        )
        if not numeric_values:
            continue

        if chart_type in {"horizontal_bar", "bar"} and isinstance(x_field, str) and isinstance(y_field, str):
            if (
                len(labels) < 2
                or any(not isinstance(label, str) or not label for label in labels)
                or len(set(labels)) != len(labels)
            ):
                continue
            if chart_type == "bar" and isinstance(series_field, str) and len(series) >= 2:
                visual_id = "grouped_bar"
                mappings = {"category": x_field, "measure": y_field, "series": series_field}
                counts = {"category": len(labels), "measure": 1, "series": len(series_names)}
            elif len(series) == 1 and (
                all(
                    series[0]["values"][position] >= series[0]["values"][position + 1]
                    for position in range(len(series[0]["values"]) - 1)
                )
            ):
                visual_id = "ranked_bar"
                mappings = {"category": x_field, "measure": y_field}
                counts = {"category": len(labels), "measure": 1}
            fallback_category = (
                "category"
                if all(isinstance(value, str) for value in labels)
                else None
            )
            if fallback_category is None:
                continue
            candidate_types[x_field] = _field_type(x_field, known_types, fallback_category) or ""
            candidate_types[y_field] = _field_type(y_field, known_types, "number") or ""
            if isinstance(series_field, str):
                candidate_types[series_field] = _field_type(series_field, known_types, "category") or ""
        elif chart_type == "line" and isinstance(x_field, str) and isinstance(y_field, str):
            x_values = data.get("x_values", labels)
            if (
                not isinstance(x_values, list)
                or len(x_values) < 3
                or len(x_values) != len(labels)
                or not _date_values(x_values)
                or any(not isinstance(label, str) or not label for label in labels)
                or len(set(labels)) != len(labels)
            ):
                continue
            visual_id = "line_chart"
            mappings = {"time": x_field, "measure": y_field}
            counts = {"time": len(x_values), "measure": 1}
            if isinstance(series_field, str):
                mappings["series"] = series_field
                counts["series"] = len(series_names)
                candidate_types[series_field] = _field_type(series_field, known_types, "category") or ""
            candidate_types[x_field] = _field_type(x_field, known_types, "date") or ""
            candidate_types[y_field] = _field_type(y_field, known_types, "number") or ""
        elif chart_type == "donut" and isinstance(x_field, str) and isinstance(y_field, str):
            if (
                len(series) != 1
                or not 2 <= len(labels) <= 6
                or any(not isinstance(label, str) or not label for label in labels)
                or len(set(labels)) != len(labels)
                or any(value < 0 for value in values)
                or sum(values) <= 0
            ):
                continue
            visual_id = "donut_chart"
            mappings = {"category": x_field, "measure": y_field}
            counts = {"category": len(labels), "measure": 1}
            candidate_types[x_field] = _field_type(x_field, known_types, "category") or ""
            candidate_types[y_field] = _field_type(y_field, known_types, "number") or ""
        elif chart_type in {"stacked_bar", "bar"} and isinstance(x_field, str) and isinstance(y_field, str):
            if not 2 <= len(labels) <= 30 or not 2 <= len(series_names) <= 12 or not isinstance(series_field, str):
                continue
            visual_id = "stacked_bar"
            mappings = {"category": x_field, "measure": y_field, "series": series_field}
            counts = {"category": len(labels), "measure": 1, "series": len(series_names)}
            candidate_types[x_field] = _field_type(x_field, known_types, "category") or ""
            candidate_types[y_field] = _field_type(y_field, known_types, "number") or ""
            candidate_types[series_field] = _field_type(series_field, known_types, "category") or ""
        elif chart_type == "histogram" and isinstance(x_field, str):
            if (
                len(series) != 1
                or not 3 <= len(labels) <= 100
                or any(not isinstance(label, str) or not label for label in labels)
                or len(set(labels)) != len(labels)
            ):
                continue
            visual_id = "histogram"
            mappings = {"measure": x_field}
            counts = {"measure": 1, "bins": len(labels)}
            inferred = known_types.get(x_field)
            if inferred not in {"integer", "number"}:
                continue
            candidate_types[x_field] = inferred
        elif chart_type == "scatter":
            points = data.get("points")
            scatter_limits = next(
                (
                    row.get("data_limits", {}).get("points", {})
                    for row in load_visualization_registry()["visualizations"]
                    if row["id"] == "scatter_plot"
                ),
                {},
            )
            max_points = scatter_limits.get("max")
            if (
                not isinstance(points, list)
                or len(points) < 2
                or (type(max_points) is int and len(points) > max_points)
            ):
                continue
            if any(
                not isinstance(point, dict)
                or any(
                    isinstance(point.get(axis), bool)
                    or not isinstance(point.get(axis), (int, float))
                    or not math.isfinite(point[axis])
                    for axis in ("x", "y")
                )
                for point in points
            ):
                continue
            if not isinstance(x_field, str) or not isinstance(y_field, str):
                continue
            visual_id = "scatter_plot"
            mappings = {"x_measure": x_field, "y_measure": y_field}
            counts = {"x_measure": 1, "y_measure": 1}
            candidate_types[x_field] = _field_type(x_field, known_types, "number") or ""
            candidate_types[y_field] = _field_type(y_field, known_types, "number") or ""
        elif chart_type == "heatmap" and isinstance(x_field, str) and isinstance(y_field, str) and isinstance(series_field, str):
            if (
                not 2 <= len(labels) <= 50
                or not 2 <= len(series_names) <= 50
                or any(not isinstance(label, str) or not label for label in labels)
                or len(set(labels)) != len(labels)
            ):
                continue
            visual_id = "heatmap"
            mappings = {"x": x_field, "y": series_field, "measure": y_field}
            counts = {"x": len(labels), "y": len(series_names), "measure": 1}
            candidate_types[x_field] = _field_type(x_field, known_types, "category") or ""
            candidate_types[series_field] = _field_type(series_field, known_types, "category") or ""
            candidate_types[y_field] = _field_type(y_field, known_types, "number") or ""

        if visual_id is None or visual_id not in renderers:
            continue
        if any(not value for value in candidate_types.values() if value is not None):
            continue
        try:
            specification = _make_specification(
                chart,
                visual_id,
                mappings,
                candidate_types,
                counts,
            )
        except VisualizationContractError:
            continue
        component_id = f"chart-{index}"
        try:
            result_reference = _result_reference(
                index,
                verified_provenance,
                chart,
            )
        except (TypeError, ValueError, UnicodeError, OverflowError):
            continue
        candidates.append(
            {
                "component_id": component_id,
                "result_reference": result_reference,
                "visualization_id": visual_id,
                "renderer": renderers[visual_id],
                "specification": specification,
                "field_types": candidate_types,
                "cardinalities": counts,
                "chart_index": index,
                "provenance": copy.deepcopy(verified_provenance),
                "chart": copy.deepcopy(chart),
            }
        )
        if len(candidates) == 8:
            break
    return candidates


def infer_engine_field_types(data: dict[str, Any]) -> dict[str, str]:
    field_types: dict[str, str] = {}
    source_objects = [data]
    nested_result = data.get("result")
    if isinstance(nested_result, dict):
        source_objects.append(nested_result)
    for source in source_objects:
        available_fields = source.get("available_fields")
        if isinstance(available_fields, list):
            for item in available_fields:
                if (
                    isinstance(item, dict)
                    and isinstance(item.get("name"), str)
                    and item.get("type") in {
                        "string",
                        "category",
                        "boolean",
                        "integer",
                        "number",
                        "date",
                        "datetime",
                    }
                ):
                    field_types[item["name"]] = item["type"]
        dimensions = source.get("dimensions")
        if isinstance(dimensions, list):
            for item in dimensions:
                if not isinstance(item, dict):
                    continue
                for key in ("alias", "name", "column", "field"):
                    field = item.get(key)
                    if isinstance(field, str) and field:
                        field_types.setdefault(field, "category")
        metrics = source.get("metrics")
        if isinstance(metrics, list):
            for item in metrics:
                if not isinstance(item, dict):
                    continue
                field_type = "integer" if item.get("operation") == "count" else "number"
                for key in ("alias", "name", "column", "field"):
                    field = item.get(key)
                    if isinstance(field, str) and field:
                        field_types.setdefault(field, field_type)
    return field_types


def _assert_grid(layout: list[dict[str, Any]], component_count: int) -> None:
    if not isinstance(layout, list) or type(component_count) is not int or component_count < 1:
        raise VisualizationContractError(
            "layout_invalid",
            "The dashboard layout or component count is invalid.",
            category="layout",
        )
    seen: set[int] = set()
    for item in layout:
        if not isinstance(item, dict):
            raise VisualizationContractError(
                "layout_invalid",
                "Dashboard layout items must be objects.",
                category="layout",
            )
        if any(
            type(item.get(field)) is not int
            for field in ("chart_index", "x", "y", "width", "height")
        ):
            raise VisualizationContractError(
                "layout_invalid",
                "Dashboard layout values must be integers.",
            )
        index = item["chart_index"]
        if index < 0 or index >= component_count:
            raise VisualizationContractError(
                "layout_reference_invalid",
                "The dashboard layout references a missing chart.",
                category="layout",
            )
        if (
            index in seen
            or item["x"] < 0
            or item["x"] > 11
            or item["y"] < 0
            or item["y"] > 1000
            or item["width"] < 1
            or item["width"] > 12
            or item["height"] < 1
            or item["height"] > 30
            or item["x"] + item["width"] > 12
        ):
            raise VisualizationContractError(
                "layout_invalid",
                "The dashboard layout contains duplicate or out-of-bounds positions.",
            )
        seen.add(index)
    for position, left in enumerate(layout):
        for right in layout[position + 1 :]:
            overlaps = (
                left["x"] < right["x"] + right["width"]
                and right["x"] < left["x"] + left["width"]
                and left["y"] < right["y"] + right["height"]
                and right["y"] < left["y"] + left["height"]
            )
            if overlaps:
                raise VisualizationContractError(
                    "layout_overlap",
                    "Dashboard chart positions must not overlap.",
                )


def validate_generation_plan(
    plan: dict[str, Any],
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    errors = sorted(
        _plan_validator().iter_errors(plan),
        key=lambda error: (list(error.path), error.message),
    )
    if errors:
        raise VisualizationContractError(
            "plan_schema_invalid",
            f"The visualization plan is invalid: {errors[0].message}",
            category="contract",
        )
    if plan.get("mode") != "generate":
        raise VisualizationContractError(
            "plan_mode_invalid",
            "A generation request must return a generation plan.",
            category="contract",
        )
    candidate_map = {item["component_id"]: item for item in candidates}
    renderers = _renderer_map()
    seen_components: set[str] = set()
    seen_results: set[str] = set()
    for component in plan["components"]:
        component_id = component["component_id"]
        candidate = candidate_map.get(component_id)
        result_reference = component["result_reference"]
        if (
            candidate is None
            or component_id in seen_components
            or result_reference in seen_results
        ):
            raise VisualizationContractError(
                "candidate_reference_invalid",
                "The plan references an unavailable or repeated chart candidate.",
                component_id=component_id,
            )
        seen_components.add(component_id)
        seen_results.add(result_reference)
        if result_reference != candidate["result_reference"]:
            raise VisualizationContractError(
                "result_reference_invalid",
                "The plan references a different analytics result.",
                category="provenance",
                component_id=component_id,
            )
        provenance = candidate.get("provenance")
        if (
            not isinstance(provenance, dict)
            or provenance.get("status") != "verified"
            or _result_reference(
                candidate["chart_index"],
                provenance,
                candidate["chart"],
            )
            != candidate["result_reference"]
        ):
            raise VisualizationContractError(
                "provenance_invalid",
                "The chart candidate is not bound to a verified source result.",
                category="provenance",
                component_id=component_id,
            )
        if (
            candidate.get("renderer") != renderers.get(candidate.get("visualization_id"))
            or renderers.get(component["specification"].get("visualization_id"))
            != candidate.get("renderer")
        ):
            raise VisualizationContractError(
                "renderer_unavailable",
                "The plan requests a renderer that is not registered for this result.",
                component_id=component_id,
            )
        specification = component["specification"]
        if specification.get("visualization_id") != candidate["visualization_id"]:
            raise VisualizationContractError(
                "renderer_unavailable",
                "The plan requests a chart type that is not supported for this result.",
                component_id=component_id,
            )
        title = specification.get("layout", {}).get("title")
        if title is not None and (
            not isinstance(title, str)
            or not title.strip()
            or len(title) > 120
        ):
            raise VisualizationContractError(
                "chart_title_invalid",
                "Chart titles must contain 1 to 120 characters.",
                category="presentation",
                component_id=component_id,
            )
        proposed = copy.deepcopy(specification)
        original = copy.deepcopy(candidate["specification"])
        proposed_title = proposed.get("layout", {}).get("title")
        original["layout"]["title"] = proposed_title
        if proposed != original:
            raise VisualizationContractError(
                "mapping_or_configuration_changed",
                "The plan may only select verified charts and set their titles.",
                category="field_semantics",
                component_id=component_id,
            )
        validate_visualization_spec(
            specification,
            candidate["field_types"],
            candidate["cardinalities"],
        )
    if not plan["components"]:
        raise VisualizationContractError(
            "plan_components_invalid",
            "A generation plan must select at least one verified component.",
            category="contract",
        )
    candidate_provenance = {
        json.dumps(
            item.get("provenance"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        for item in candidates
    }
    if len(candidate_provenance) > 1:
        raise VisualizationContractError(
            "provenance_invalid",
            "The chart candidates do not share one verified source identity.",
            category="provenance",
        )
    _assert_grid(plan["layout"], len(plan["components"]))
    sanitized_unsupported = _sanitize_unsupported_requests(plan["unsupported_requests"])
    return {
        **copy.deepcopy(plan),
        "unsupported_requests": sanitized_unsupported,
    }


def _sanitize_unsupported_requests(
    unsupported_requests: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    registry_ids = {
        row["id"]
        for row in load_visualization_registry()["visualizations"]
    }
    return [
        {
            "reason_code": item["reason_code"],
            "message": _REASON_MESSAGES[item["reason_code"]],
            **(
                {"requested_visualization_id": item["requested_visualization_id"]}
                if item.get("requested_visualization_id") in registry_ids
                else {}
            ),
        }
        for item in unsupported_requests
    ]


def validate_generation_plan_partial(
    plan: dict[str, Any],
    candidates: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    errors = sorted(
        _plan_validator().iter_errors(plan),
        key=lambda error: (list(error.path), error.message),
    )
    layout_invalid = any(
        error.path and error.path[0] == "layout"
        for error in errors
    )
    if layout_invalid:
        schema_candidate = copy.deepcopy(plan)
        schema_candidate["layout"] = []
        errors = sorted(
            _plan_validator().iter_errors(schema_candidate),
            key=lambda error: (list(error.path), error.message),
        )
    else:
        schema_candidate = plan
    if errors:
        raise VisualizationContractError(
            "plan_schema_invalid",
            f"The visualization plan is invalid: {errors[0].message}",
            category="contract",
        )
    if plan.get("mode") != "generate":
        raise VisualizationContractError(
            "plan_mode_invalid",
            "A generation request must return a generation plan.",
            category="contract",
        )

    valid_components: list[tuple[int, dict[str, Any]]] = []
    issues: list[dict[str, Any]] = []
    if layout_invalid:
        issues.append(
            VisualizationContractError(
                "layout_invalid",
                "The proposed layout was rejected; verified charts remain available.",
                category="layout",
            ).as_dict()
        )
    seen_components: set[str] = set()
    seen_results: set[str] = set()
    for index, component in enumerate(plan["components"]):
        component_id = component["component_id"]
        result_reference = component["result_reference"]
        if component_id in seen_components or result_reference in seen_results:
            issues.append(
                VisualizationContractError(
                    "candidate_reference_invalid",
                    "The plan contains a repeated chart or result reference.",
                    component_id=component_id,
                ).as_dict()
            )
            continue
        seen_components.add(component_id)
        seen_results.add(result_reference)
        single_plan = {
            **copy.deepcopy(schema_candidate),
            "components": [copy.deepcopy(component)],
            "layout": [],
        }
        try:
            validated_component_plan = validate_generation_plan(
                single_plan,
                candidates,
            )
        except VisualizationContractError as error:
            issues.append(error.as_dict())
            continue
        valid_components.append((index, validated_component_plan["components"][0]))

    if not valid_components:
        raise VisualizationContractError(
            "plan_components_invalid",
            "No proposed component matched a verified deterministic result.",
            category="field_semantics",
        )

    old_to_new = {
        item[0]: new_index
        for new_index, item in enumerate(valid_components)
    }
    layout: list[dict[str, Any]] = []
    if not layout_invalid:
        for item in plan["layout"]:
            chart_index = item["chart_index"]
            if chart_index >= len(plan["components"]):
                layout_invalid = True
                break
            if chart_index in old_to_new:
                layout.append({**item, "chart_index": old_to_new[chart_index]})
    if not layout_invalid:
        try:
            _assert_grid(layout, len(valid_components))
        except VisualizationContractError:
            layout_invalid = True
    if layout_invalid and not any(
        issue["code"] == "layout_invalid" for issue in issues
    ):
        layout = []
        issues.append(
            VisualizationContractError(
                "layout_invalid",
                "The dashboard layout was rejected; verified charts remain available.",
                category="layout",
            ).as_dict()
        )

    isolated_plan = {
        **copy.deepcopy(schema_candidate),
        "components": [item[1] for item in valid_components],
        "layout": layout,
    }
    return validate_generation_plan(isolated_plan, candidates), issues


def adapt_visualization_plan(
    plan: dict[str, Any],
    candidates: list[dict[str, Any]],
    baseline_charts: list[dict[str, Any]],
    *,
    issues: list[dict[str, Any]] | None = None,
) -> VisualizationAdapterResult:
    if not isinstance(baseline_charts, list):
        raise VisualizationContractError(
            "adapter_input_invalid",
            "The deterministic chart result is unavailable.",
            category="adapter",
        )
    validated_plan = validate_generation_plan(plan, candidates)
    candidate_map = {item["component_id"]: item for item in candidates}
    adapted: list[dict[str, Any]] = []
    component_references: list[dict[str, Any]] = []
    selected_indexes: set[int] = set()
    for component in validated_plan["components"]:
        candidate = candidate_map[component["component_id"]]
        chart = copy.deepcopy(candidate["chart"])
        title = component["specification"]["layout"].get("title")
        if isinstance(title, str) and title.strip():
            chart["title"] = title
        selected_indexes.add(candidate["chart_index"])
        component_references.append(
            {
                "chart_index": len(adapted),
                "component_id": component["component_id"],
                "result_reference": component["result_reference"],
            }
        )
        adapted.append(chart)
    adapted.extend(
        copy.deepcopy(chart)
        for index, chart in enumerate(baseline_charts)
        if index not in selected_indexes
    )
    provenance = copy.deepcopy(candidates[0]["provenance"])
    issue_list = copy.deepcopy(issues or [])
    return VisualizationAdapterResult(
        charts=adapted,
        layout=copy.deepcopy(validated_plan["layout"]),
        component_references=component_references,
        provenance=provenance,
        unsupported_requests=copy.deepcopy(validated_plan["unsupported_requests"]),
        issues=issue_list,
        status="partial" if issue_list else "adapted",
    )


def adapt_plan_to_charts(
    validated_plan: dict[str, Any],
    candidates: list[dict[str, Any]],
    baseline_charts: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    result = adapt_visualization_plan(
        validated_plan,
        candidates,
        baseline_charts,
    )
    return result.charts, result.layout


def apply_validated_plan_to_charts(
    plan: dict[str, Any],
    charts: list[dict[str, Any]],
    field_types: dict[str, str] | None = None,
    provenance: dict[str, Any] | None = None,
) -> VisualizationAdapterResult:
    candidates = build_visualization_candidates(charts, field_types, provenance)
    return adapt_visualization_plan(plan, candidates, charts)


def canonical_revision(snapshot: dict[str, Any]) -> str:
    try:
        encoded = json.dumps(
            snapshot,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, OverflowError) as error:
        raise VisualizationContractError(
            "revision_snapshot_invalid",
            "The current dashboard could not be safely fingerprinted.",
        ) from error
    return hashlib.sha256(encoded).hexdigest()


def validate_edit_proposals(
    plan: dict[str, Any],
    current_snapshot: dict[str, Any],
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    errors = sorted(
        _plan_validator().iter_errors(plan),
        key=lambda error: (list(error.path), error.message),
    )
    if errors:
        raise VisualizationContractError(
            "edit_schema_invalid",
            f"The edit proposal is invalid: {errors[0].message}",
        )
    if plan.get("mode") != "edit":
        raise VisualizationContractError(
            "edit_mode_invalid",
            "An edit request must return edit proposals.",
        )
    allowed_snapshot_keys = {
        "components",
        "layout",
        "verified_metric_references",
        "kpi_references",
        "presentation",
        "provenance",
    }
    if not set(current_snapshot) <= allowed_snapshot_keys:
        raise VisualizationContractError(
            "snapshot_invalid",
            "The edit snapshot contains fields outside the visualization contract.",
        )
    for key in ("verified_metric_references", "kpi_references"):
        references = current_snapshot.get(key, [])
        if not isinstance(references, list) or any(
            not isinstance(reference, str) or not reference
            for reference in references
        ):
            raise VisualizationContractError(
                "snapshot_invalid",
                "The edit snapshot contains invalid metric references.",
            )
    presentation = current_snapshot.get("presentation", {})
    if not isinstance(presentation, dict) or set(presentation) - {
        "title",
        "chart_color",
        "background_color",
        "label_color",
        "muted_label_color",
    } or any(
        not isinstance(value, str) or len(value) > 120
        for value in presentation.values()
    ):
        raise VisualizationContractError(
            "snapshot_invalid",
            "The edit snapshot contains unsupported presentation settings.",
        )
    if (
        ("title" in presentation and not presentation["title"].strip())
        or any(
            key != "title"
            and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value)
            for key, value in presentation.items()
        )
    ):
        raise VisualizationContractError(
            "snapshot_invalid",
            "The edit snapshot contains invalid presentation values.",
        )
    if not set(current_snapshot.get("kpi_references", [])) <= set(
        current_snapshot.get("verified_metric_references", [])
    ):
        raise VisualizationContractError(
            "snapshot_invalid",
            "The edit snapshot contains an unverified KPI reference.",
            category="provenance",
        )
    snapshot_provenance = normalize_result_provenance(
        current_snapshot.get("provenance")
    )
    if snapshot_provenance.get("status") != "verified":
        raise VisualizationContractError(
            "provenance_invalid",
            "The edit snapshot is not bound to a verified source result.",
            category="provenance",
        )
    revision = canonical_revision(current_snapshot)
    if plan.get("base_revision") != revision:
        raise VisualizationContractError(
            "stale_revision",
            "The dashboard changed while this edit was being prepared.",
        )

    proposed = copy.deepcopy(current_snapshot)
    components = proposed.get("components")
    if not isinstance(components, list):
        raise VisualizationContractError(
            "snapshot_invalid",
            "The current dashboard has no valid component list.",
        )
    candidate_map = {item["component_id"]: item for item in candidates}
    candidate_by_result = {
        item["result_reference"]: item
        for item in candidates
    }
    if any(
        item.get("provenance") != snapshot_provenance
        for item in candidates
    ):
        raise VisualizationContractError(
            "provenance_invalid",
            "The edit candidates do not match the current dashboard source.",
            category="provenance",
        )
    component_ids = [
        item.get("component_id") for item in components if isinstance(item, dict)
    ]
    if (
        len(component_ids) != len(components)
        or any(not isinstance(component_id, str) or not component_id for component_id in component_ids)
        or len(component_ids) != len(set(component_ids))
    ):
        raise VisualizationContractError(
            "snapshot_invalid",
            "The current dashboard contains an unavailable or repeated chart.",
        )
    if not components or len(components) > 8:
        raise VisualizationContractError(
            "snapshot_invalid",
            "A dashboard must contain between one and eight charts.",
        )
    for component in components:
        if set(component) != {"component_id", "result_reference", "specification"}:
            raise VisualizationContractError(
                "snapshot_invalid",
                "The current dashboard chart contains fields outside the visualization contract.",
            )
        candidate = candidate_by_result.get(component.get("result_reference"))
        specification = component.get("specification")
        if (
            candidate is None
            or not isinstance(specification, dict)
        ):
            raise VisualizationContractError(
                "snapshot_invalid",
                "The current dashboard chart no longer matches its verified result.",
            )
        current_specification = copy.deepcopy(specification)
        candidate_specification = copy.deepcopy(candidate["specification"])
        candidate_specification["layout"]["title"] = (
            current_specification.get("layout", {}).get("title")
            if isinstance(current_specification.get("layout"), dict)
            else None
        )
        if current_specification != candidate_specification:
            raise VisualizationContractError(
                "snapshot_invalid",
                "The current dashboard chart contains unsupported manual changes.",
            )
        validate_visualization_spec(
            current_specification,
            candidate["field_types"],
            candidate["cardinalities"],
        )
    current_layout = proposed.get("layout", [])
    layout_fields = {"chart_index", "x", "y", "width", "height"}
    if not isinstance(current_layout, list) or any(
        not isinstance(item, dict)
        or set(item) != layout_fields
        or any(type(item[field]) is not int for field in layout_fields)
        for item in current_layout
    ):
        raise VisualizationContractError(
            "snapshot_invalid",
            "The current dashboard layout is invalid.",
        )
    _assert_grid(current_layout, len(components))

    def find_component(component_id: str) -> dict[str, Any]:
        for current in components:
            if current.get("component_id") == component_id:
                return current
        raise VisualizationContractError("component_missing", "An edit references a missing chart.")

    for operation in plan["edit_proposals"]:
        name = operation["operation"]
        if name == "set_chart_type":
            current = find_component(operation["component_id"])
            candidate = candidate_by_result.get(current["result_reference"])
            if (
                candidate is None
                or operation["visualization_id"] != candidate["visualization_id"]
                or operation["visualization_id"]
                == current["specification"]["visualization_id"]
            ):
                raise VisualizationContractError(
                    "renderer_unavailable",
                    "The verified result has no supported alternative renderer.",
                )
            current["specification"]["visualization_id"] = operation["visualization_id"]
        elif name == "set_field_mappings":
            current = find_component(operation["component_id"])
            candidate = candidate_by_result.get(current["result_reference"])
            if candidate is None or operation["data_mappings"] != candidate["specification"]["data_mappings"]:
                raise VisualizationContractError(
                    "analytics_recalculation_required",
                    _REASON_MESSAGES["analytics_recalculation_required"],
                )
            current["specification"]["data_mappings"] = copy.deepcopy(operation["data_mappings"])
        elif name == "set_chart_text":
            current = find_component(operation["component_id"])
            if "labels" in operation:
                raise VisualizationContractError(
                    "renderer_unavailable",
                    "The active renderer does not support custom axis-label overrides.",
                )
            title = operation["title"]
            if not title.strip():
                raise VisualizationContractError(
                    "chart_title_invalid",
                    "Chart titles must contain at least one visible character.",
                    category="presentation",
                    component_id=operation["component_id"],
                )
            current["specification"]["layout"]["title"] = title
        elif name == "set_layout":
            current = find_component(operation["component_id"])
            component_index = components.index(current)
            layout = [
                item for item in proposed.get("layout", [])
                if item["chart_index"] != component_index
            ]
            layout.append(
                {
                    "chart_index": component_index,
                    "x": operation["x"],
                    "y": operation["y"],
                    "width": operation["width"],
                    "height": operation["height"],
                }
            )
            proposed["layout"] = layout
        elif name == "add_component":
            component = copy.deepcopy(operation["component"])
            candidate = candidate_map.get(component["component_id"])
            if candidate is None or component["result_reference"] != candidate["result_reference"]:
                raise VisualizationContractError(
                    "candidate_reference_invalid",
                    "A new chart must reference an available deterministic result.",
                )
            validated = validate_generation_plan(
                {
                    "contract_name": "insightos.dashboard_visualization_plan",
                    "contract_version": 1,
                    "mode": "generate",
                    "base_revision": None,
                    "components": [component],
                    "layout": [],
                    "unsupported_requests": [],
                    "edit_proposals": [],
                },
                [candidate],
            )
            if any(item["component_id"] == component["component_id"] for item in components):
                raise VisualizationContractError("component_duplicate", "A chart ID already exists.")
            components.append(validated["components"][0])
        elif name == "remove_component":
            current = find_component(operation["component_id"])
            component_index = components.index(current)
            components.remove(current)
            proposed["layout"] = [
                {
                    **item,
                    "chart_index": (
                        item["chart_index"] - 1
                        if item["chart_index"] > component_index
                        else item["chart_index"]
                    ),
                }
                for item in proposed.get("layout", [])
                if item["chart_index"] != component_index
            ]
            if not components:
                raise VisualizationContractError("dashboard_empty", "A dashboard must retain a chart.")
        elif name == "duplicate_component":
            source = copy.deepcopy(find_component(operation["source_component_id"]))
            if any(item["component_id"] == operation["component_id"] for item in components):
                raise VisualizationContractError("component_duplicate", "A chart ID already exists.")
            source["component_id"] = operation["component_id"]
            components.append(source)
        elif name == "reorder_components":
            ids = [item["component_id"] for item in components]
            if set(operation["component_ids"]) != set(ids) or len(operation["component_ids"]) != len(ids):
                raise VisualizationContractError(
                    "reorder_invalid",
                    "A reorder must include each current chart exactly once.",
                )
            by_id = {item["component_id"]: item for item in components}
            components[:] = [by_id[component_id] for component_id in operation["component_ids"]]
            proposed["layout"] = [
                {
                    **item,
                    "chart_index": operation["component_ids"].index(
                        ids[item["chart_index"]]
                    ),
                }
                for item in proposed.get("layout", [])
            ]
        elif name == "select_kpis":
            available = set(proposed.get("verified_metric_references", []))
            if not set(operation["metric_references"]) <= available:
                raise VisualizationContractError(
                    "metric_reference_invalid",
                    "A KPI proposal references an unverified metric.",
                )
            proposed["kpi_references"] = list(operation["metric_references"])
        elif name == "update_presentation":
            title = operation["settings"].get("title")
            if title is not None and not title.strip():
                raise VisualizationContractError(
                    "presentation_invalid",
                    "Dashboard titles must contain at least one visible character.",
                    category="presentation",
                )
            proposed["presentation"] = {
                **proposed.get("presentation", {}),
                **operation["settings"],
            }
        if len(components) > 8:
            raise VisualizationContractError(
                "component_limit_exceeded",
                "A dashboard cannot contain more than eight charts.",
            )
        _assert_grid(proposed.get("layout", []), len(components))

    return {
        "base_revision": revision,
        "requires_user_approval": True,
        "proposed_snapshot": proposed,
    }
