from __future__ import annotations

import logging
import os
import copy
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import RootModel

from app.agent.model_router import AgentModelRouter
from app.agent.specialist_agents import SpecialistAgentError, _invoke
from app.agent.visualization_contract import (
    VisualizationContractError,
    adapt_visualization_plan,
    build_visualization_candidates,
    canonical_revision,
    load_plan_schema,
    normalize_result_provenance,
    validate_edit_proposals,
    validate_generation_plan_partial,
)


logger = logging.getLogger(__name__)


class VisualizationPlanOutput(RootModel[dict[str, Any]]):
    pass


def recover_missing_outer_visualization_wrapper(
    payload: dict[str, Any],
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Recover a complete outer wrapper only when an inner spec matches a supplied candidate."""
    if (
        payload.get("contract_name") == "insightos.dashboard_visualization_plan"
        and payload.get("contract_version") == 1
        and payload.get("mode") == "generate"
        and isinstance(payload.get("components"), list)
        and all(
            isinstance(component, dict)
            and isinstance(component.get("specification"), dict)
            for component in payload["components"]
        )
    ):
        return payload

    components = payload.get("components")
    if isinstance(components, list):
        for component in components:
            if not isinstance(component, dict):
                continue
            result_reference = component.get("result_reference")
            if not isinstance(result_reference, str):
                continue
            for candidate in candidates:
                if candidate.get("result_reference") != result_reference:
                    continue

                complete_specification = copy.deepcopy(candidate["specification"])
                candidate_layout = component.get("layout")
                if isinstance(candidate_layout, dict) and isinstance(candidate_layout.get("title"), str):
                    complete_layout = complete_specification.setdefault("layout", {})
                    if isinstance(complete_layout, dict):
                        complete_layout["title"] = candidate_layout["title"]

                top_layout = payload.get("layout")
                layout = top_layout if isinstance(top_layout, list) and top_layout else [{
                    "chart_index": 0,
                    "x": 0,
                    "y": 0,
                    "width": 12,
                    "height": 6,
                }]
                return {
                    "contract_name": "insightos.dashboard_visualization_plan",
                    "contract_version": 1,
                    "mode": "generate",
                    "base_revision": None,
                    "components": [{
                        "component_id": candidate["component_id"],
                        "result_reference": candidate["result_reference"],
                        "specification": complete_specification,
                    }],
                    "layout": layout,
                    "unsupported_requests": [],
                    "edit_proposals": [],
                }

    if "contract_name" in payload:
        return payload
    if not isinstance(payload.get("visualization_id"), str):
        return payload

    visualization_id = payload["visualization_id"]
    model_mappings = payload.get("data_mappings")
    for candidate in candidates:
        specification = candidate.get("specification")
        if not isinstance(specification, dict):
            continue
        if specification.get("visualization_id") != visualization_id:
            continue
        if model_mappings is not None and model_mappings != specification.get("data_mappings"):
            continue

        complete_specification = copy.deepcopy(specification)
        model_layout = payload.get("layout")
        if isinstance(model_layout, dict) and isinstance(model_layout.get("title"), str):
            complete_layout = complete_specification.setdefault("layout", {})
            if isinstance(complete_layout, dict):
                complete_layout["title"] = model_layout["title"]

        return {
            "contract_name": "insightos.dashboard_visualization_plan",
            "contract_version": 1,
            "mode": "generate",
            "base_revision": None,
            "components": [{
                "component_id": candidate["component_id"],
                "result_reference": candidate["result_reference"],
                "specification": complete_specification,
            }],
            "layout": [{
                "chart_index": 0,
                "x": 0,
                "y": 0,
                "width": 12,
                "height": 6,
            }],
            "unsupported_requests": [],
            "edit_proposals": [],
        }
    return payload


@dataclass(frozen=True)
class DashboardVisualizationPlan:
    status: Literal["disabled", "validated", "partial", "fallback"]
    charts: list[dict[str, Any]]
    layout: list[dict[str, Any]]
    warnings: tuple[str, ...]
    plan: dict[str, Any] | None = None
    model_name: str | None = None
    error_code: str | None = None
    adapter_status: Literal["not_run", "adapted", "partial", "failed"] = "not_run"
    component_references: list[dict[str, Any]] | None = None
    provenance: dict[str, Any] | None = None
    issues: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class DashboardEditProposal:
    status: Literal["disabled", "validated", "fallback"]
    proposal: dict[str, Any] | None = None
    warnings: tuple[str, ...] = ()
    error_code: str | None = None


def visualization_planner_enabled() -> bool:
    value = os.getenv("INSIGHTOS_DASHBOARD_VISUALIZATION_PLANNER_ENABLED", "false")
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"", "0", "false", "no", "off"}:
        return False
    logger.warning("Invalid INSIGHTOS_DASHBOARD_VISUALIZATION_PLANNER_ENABLED value; planner remains disabled.")
    return False


def create_dashboard_planner_router() -> AgentModelRouter:
    from app.agent.config import get_agent_settings
    from app.agent.providers import create_provider

    settings = get_agent_settings()
    return AgentModelRouter(settings=settings, provider=create_provider(settings))


def plan_dashboard_visualizations(
    *,
    router: AgentModelRouter | None,
    objective: str,
    workflow_id: str,
    conversation_id: int | None,
    engine_context: dict[str, Any],
    baseline_charts: list[dict[str, Any]],
    field_types: dict[str, str] | None = None,
    enabled: bool | None = None,
    failure_code: str | None = None,
) -> DashboardVisualizationPlan:
    if enabled is None:
        enabled = visualization_planner_enabled()
    if not enabled:
        return DashboardVisualizationPlan(
            status="disabled",
            charts=baseline_charts,
            layout=[],
            warnings=(),
        )

    try:
        engine_data = engine_context.get("data")
        engine_data = engine_data if isinstance(engine_data, dict) else {}
        provenance = normalize_result_provenance(engine_data)
        if engine_context.get("status") != "succeeded" or provenance.get("status") != "verified":
            raise VisualizationContractError(
                "provenance_invalid",
                "Dashboard planning requires a verified deterministic result and source identity.",
                category="provenance",
            )
        candidates = build_visualization_candidates(
            baseline_charts,
            field_types,
            provenance,
        )
    except (VisualizationContractError, TypeError, ValueError, OverflowError) as error:
        code = getattr(error, "code", "provenance_invalid")
        logger.warning("Visualization planning fell back before model invocation (%s)", code)
        return DashboardVisualizationPlan(
            status="fallback",
            charts=baseline_charts,
            layout=[],
            warnings=("Deterministic charts are shown because the source result could not be verified.",),
            error_code=code,
            adapter_status="not_run",
            issues=[error.as_dict()] if isinstance(error, VisualizationContractError) else [],
        )
    if router is None or not candidates:
        return DashboardVisualizationPlan(
            status="fallback",
            charts=baseline_charts,
            layout=[],
            warnings=("Deterministic charts are shown because AI visualization planning is unavailable.",),
            error_code=failure_code or (
                "provider_not_configured" if router is None else "no_supported_candidates"
            ),
            adapter_status="not_run",
            provenance=provenance,
        )

    try:
        model_output, model_name = _invoke(
            router,
            role="insights_visualization",
            instruction=(
                "You are the InsightOS dashboard visualization planner. Select and order "
                "only the supplied deterministic chart candidates. Copy each selected "
                "candidate component and its specification without changing field mappings, "
                "aggregation, renderer, or configuration. You may change only the chart title "
                "inside specification.layout.title and assign non-overlapping layout positions. "
                "Do not calculate or invent data, metrics, fields, or claims. Return a generation "
                "plan with contract_name, contract_version, mode, base_revision null, components, "
                "layout, unsupported_requests, and edit_proposals. Return the outer plan object, "
                "not only an inner visualization specification. Do not return Markdown fences. "
                "Explain unsupported requests "
                "using only the allowed reason codes."
            ),
            context={
                "workflow_id": workflow_id,
                "conversation_id": conversation_id,
                "objective": objective,
                "engine_result": {
                    "status": "succeeded",
                    "data": {
                        key: provenance[key]
                        for key in (
                            "dataset_id",
                            "file_id",
                            "source_fingerprint",
                            "result_type",
                            "result_identity",
                        )
                    },
                },
                "visualization_candidates": [
                    {
                        "component_id": candidate["component_id"],
                        "result_reference": candidate["result_reference"],
                        "renderer": candidate["renderer"],
                        "specification": candidate["specification"],
                    }
                    for candidate in candidates
                ],
            },
            model=VisualizationPlanOutput,
            output_schema=load_plan_schema(),
            max_output_tokens=4096,
        )
        if not isinstance(model_output, VisualizationPlanOutput):
            raise VisualizationContractError(
                "planner_response_invalid",
                "The planner response did not match its contract.",
            )
        recovered_payload = recover_missing_outer_visualization_wrapper(
            model_output.root,
            candidates,
        )
        validated, issues = validate_generation_plan_partial(
            recovered_payload,
            candidates,
        )
        adapted = adapt_visualization_plan(
            validated,
            candidates,
            baseline_charts,
            issues=issues,
        )
        warnings = tuple(
            item["message"] for item in validated["unsupported_requests"]
        ) + tuple(item["message"] for item in issues)
        return DashboardVisualizationPlan(
            status="partial" if issues else "validated",
            charts=adapted.charts,
            layout=adapted.layout,
            warnings=warnings,
            plan=validated,
            model_name=model_name,
            adapter_status=adapted.status,
            component_references=adapted.component_references,
            provenance=adapted.provenance,
            issues=issues,
        )
    except (
        SpecialistAgentError,
        VisualizationContractError,
        TypeError,
        ValueError,
        OverflowError,
    ) as error:
        code = getattr(error, "code", "visualization_plan_invalid")
        logger.warning("Visualization planner fell back to deterministic charts (%s)", code)
        return DashboardVisualizationPlan(
            status="fallback",
            charts=baseline_charts,
            layout=[],
            warnings=("Deterministic charts are shown because the AI visualization plan could not be validated.",),
            error_code=code,
            adapter_status="failed",
            provenance=provenance,
            issues=[error.as_dict()] if isinstance(error, VisualizationContractError) else [],
        )


def propose_dashboard_edits(
    *,
    router: AgentModelRouter | None,
    objective: str,
    workflow_id: str,
    conversation_id: int | None,
    engine_context: dict[str, Any],
    current_snapshot: dict[str, Any],
    candidates: list[dict[str, Any]],
    enabled: bool | None = None,
) -> DashboardEditProposal:
    if enabled is None:
        enabled = visualization_planner_enabled()
    if not enabled:
        return DashboardEditProposal(status="disabled")
    if router is None:
        return DashboardEditProposal(
            status="fallback",
            warnings=("The edit proposal was not generated because AI planning is unavailable.",),
            error_code="provider_not_configured",
        )

    try:
        engine_data = engine_context.get("data")
        engine_data = engine_data if isinstance(engine_data, dict) else {}
        engine_provenance = normalize_result_provenance(engine_data)
        snapshot_provenance = normalize_result_provenance(
            current_snapshot.get("provenance")
        )
        if (
            engine_context.get("status") != "succeeded"
            or engine_provenance.get("status") != "verified"
            or snapshot_provenance != engine_provenance
            or not candidates
            or any(
                not isinstance(candidate, dict)
                or candidate.get("provenance") != engine_provenance
                for candidate in candidates
            )
        ):
            raise VisualizationContractError(
                "provenance_invalid",
                "The edit request or its candidates do not match the current verified source result.",
                category="provenance",
            )
        revision = canonical_revision(current_snapshot)
        safe_engine_context = {
            "status": engine_context.get("status"),
            "data": {
                key: engine_provenance[key]
                for key in (
                    "dataset_id",
                    "file_id",
                    "source_fingerprint",
                    "result_type",
                    "result_identity",
                )
            },
        }
        safe_snapshot = {
            "components": [
                {
                    key: component[key]
                    for key in ("component_id", "result_reference", "specification")
                    if key in component
                }
                for component in current_snapshot.get("components", [])
                if isinstance(component, dict)
            ],
            "layout": [
                {
                    key: item[key]
                    for key in ("chart_index", "x", "y", "width", "height")
                    if key in item
                }
                for item in current_snapshot.get("layout", [])
                if isinstance(item, dict)
            ],
            "kpi_references": [
                item for item in current_snapshot.get("kpi_references", [])
                if isinstance(item, str)
            ],
            "verified_metric_references": [
                item for item in current_snapshot.get("verified_metric_references", [])
                if isinstance(item, str)
            ],
            "provenance": {
                key: snapshot_provenance[key]
                for key in (
                    "dataset_id",
                    "file_id",
                    "source_fingerprint",
                    "result_type",
                    "result_identity",
                )
            },
            "presentation": (
                {
                    key: value
                    for key, value in current_snapshot["presentation"].items()
                    if key
                    in {
                        "title",
                        "chart_color",
                        "background_color",
                        "label_color",
                        "muted_label_color",
                    }
                    and isinstance(value, str)
                }
                if isinstance(current_snapshot.get("presentation"), dict)
                else {}
            ),
        }

        model_output, _ = _invoke(
            router,
            role="insights_visualization",
            instruction=(
                "You are the InsightOS dashboard edit planner. Return only edit proposals "
                "against the supplied current dashboard. Copy base_revision exactly. Do not "
                "recalculate data, invent metric references, or alter the active dashboard. "
                "Only propose changes supported by the supplied verified components and "
                "renderers. Changes are suggestions requiring explicit user approval."
            ),
            context={
                "workflow_id": workflow_id,
                "conversation_id": conversation_id,
                "objective": objective,
                "engine_result": safe_engine_context,
                "current_snapshot": safe_snapshot,
                "verified_candidates": [
                    {
                        "component_id": candidate["component_id"],
                        "result_reference": candidate["result_reference"],
                        "visualization_id": candidate["visualization_id"],
                        "specification": candidate["specification"],
                    }
                    for candidate in candidates
                ],
                "expected_base_revision": revision,
            },
            model=VisualizationPlanOutput,
            output_schema=load_plan_schema(),
            max_output_tokens=2048,
        )
        if not isinstance(model_output, VisualizationPlanOutput):
            raise VisualizationContractError(
                "edit_response_invalid",
                "The edit response did not match its contract.",
            )
        proposal = validate_edit_proposals(
            model_output.root,
            current_snapshot,
            candidates,
        )
        return DashboardEditProposal(status="validated", proposal=proposal)
    except (
        SpecialistAgentError,
        VisualizationContractError,
        TypeError,
        ValueError,
        OverflowError,
    ) as error:
        code = getattr(error, "code", "visualization_edit_invalid")
        logger.warning("Visualization edit proposal was rejected (%s)", code)
        return DashboardEditProposal(
            status="fallback",
            warnings=("No dashboard changes were made because the edit proposal could not be validated.",),
            error_code=code,
        )
