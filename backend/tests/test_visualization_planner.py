from __future__ import annotations

import copy
import json
import pytest

from app.agent import runtime, specialist_agents, visualization_planner
from app.agent.specialist_agents import PresentationAssessment
from app.agent.specialist_agents import _parse_specialist_json_object
from app.agent.visualization_contract import (
    build_visualization_candidates,
    canonical_revision,
    infer_engine_field_types,
)
from app.agent.visualization_planner import VisualizationPlanOutput
from app.agent.visualization_planner import recover_missing_outer_visualization_wrapper


def test_specialist_parser_accepts_fence_but_rejects_extra_text_and_truncation():
    parsed = _parse_specialist_json_object('```json\n{"contract_version":1}\n```')
    assert parsed == {"contract_version": 1}
    with pytest.raises(ValueError):
        _parse_specialist_json_object('{"contract_version":1} trailing')
    with pytest.raises(ValueError):
        _parse_specialist_json_object('{"contract_version":')


def test_compact_0_6b_wrapper_is_canonicalized_only_for_known_candidate():
    candidate = {
        "component_id": "chart-0",
        "result_reference": "result-1",
        "specification": {
            "visualization_id": "ranked_bar",
            "data_mappings": {"category": "clinic", "measure": "visits"},
            "layout": {"width": 640, "height": 360, "title": "Waiting visits"},
        },
    }
    compact = {
        "contract_name": "InsightOS Dashboard Visualization",
        "contract_version": 1,
        "mode": "visualization",
        "base_revision": "v1",
        "components": [{
            "component_id": "chart-0",
            "result_reference": "result-1",
            "layout": {"title": "Clinic ranking"},
        }],
        "unsupported_requests": [],
        "edit_proposals": [],
    }
    recovered = recover_missing_outer_visualization_wrapper(compact, [candidate])
    assert recovered["contract_name"] == "insightos.dashboard_visualization_plan"
    assert recovered["mode"] == "generate"
    assert recovered["base_revision"] is None
    assert recovered["components"][0]["specification"]["layout"]["title"] == "Clinic ranking"

    unknown = dict(compact)
    unknown["components"] = [{"component_id": "chart-0", "result_reference": "unknown"}]
    assert recover_missing_outer_visualization_wrapper(unknown, [candidate]) == unknown


def test_missing_outer_wrapper_recovers_only_for_matching_candidate():
    candidate = {
        "component_id": "chart-0",
        "result_reference": "result-1",
        "specification": {
            "visualization_id": "ranked_bar",
            "data_mappings": {"category": "clinic", "measure": "visits"},
            "layout": {"width": 640, "height": 360, "title": "Waiting visits"},
        },
    }
    inner = {
        "visualization_id": "ranked_bar",
        "data_mappings": {"category": "clinic", "measure": "visits"},
        "layout": {"width": 640, "height": 360, "title": "Clinic ranking"},
    }
    recovered = recover_missing_outer_visualization_wrapper(inner, [candidate])
    assert recovered["contract_name"] == "insightos.dashboard_visualization_plan"
    assert recovered["components"][0]["result_reference"] == "result-1"
    assert recovered["components"][0]["specification"]["layout"]["title"] == "Clinic ranking"

    invalid = dict(inner)
    invalid["data_mappings"] = {"category": "unknown", "measure": "visits"}
    assert recover_missing_outer_visualization_wrapper(invalid, [candidate]) == invalid


def engine_result():
    return {
        "status": "succeeded",
        "data": {
            "dataset_id": 1,
            "file_id": 2,
            "source_fingerprint": "d" * 64,
            "dimensions": [{"alias": "region", "column": "region"}],
            "metrics": [{"name": "revenue", "operation": "sum", "column": "revenue"}],
            "charts": [{
                "title": "Revenue by region",
                "chart_type": "horizontal_bar",
                "x_field": "region",
                "y_field": "revenue",
                "data": {
                    "labels": ["North", "South"],
                    "series": [{"name": "revenue", "values": [20, 10]}],
                },
            }],
        },
    }


def planned_response(data, workflow_id):
    provenance = {
        "dataset_id": data["dataset_id"],
        "file_id": data["file_id"],
        "source_fingerprint": data["source_fingerprint"],
        "result_type": "agent_engine_result",
        "result_identity": workflow_id,
    }
    candidates = build_visualization_candidates(
        data["charts"],
        infer_engine_field_types(data),
        provenance,
    )
    component = copy.deepcopy(candidates[0])
    component["specification"]["layout"]["title"] = "Regional revenue"
    return {
        "contract_name": "insightos.dashboard_visualization_plan",
        "contract_version": 1,
        "mode": "generate",
        "base_revision": None,
        "components": [{
            "component_id": component["component_id"],
            "result_reference": component["result_reference"],
            "specification": component["specification"],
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


def test_agent_three_plan_adapts_engine_chart_without_recomputing_data(monkeypatch):
    monkeypatch.setenv("INSIGHTOS_DASHBOARD_VISUALIZATION_PLANNER_ENABLED", "true")
    engine = engine_result()
    original_data = copy.deepcopy(engine["data"])
    plan = planned_response(engine["data"], "a" * 32)
    router = object()

    monkeypatch.setattr(
        specialist_agents,
        "_invoke",
        lambda *_args, **_kwargs: (
            PresentationAssessment(
                contract_version=1,
                status="completed",
                summary="The verified chart is ready.",
            ),
            "presentation-model",
        ),
    )
    monkeypatch.setattr(
        visualization_planner,
        "_invoke",
        lambda *_args, **_kwargs: (
            VisualizationPlanOutput(plan),
            "planner-model",
        ),
    )

    presentation, _model_name = specialist_agents.run_presentation(
        router,
        objective="Show revenue by region",
        workflow_id="a" * 32,
        conversation_id=7,
        data_intelligence={"observed_fields": ["region", "revenue"]},
        engine_result=engine,
        allowed_references=[],
    )

    assert presentation.visualization_planning_status == "validated"
    assert presentation.visualization_target == "charts"
    assert presentation.visualization_layout == plan["layout"]
    warnings = runtime._apply_presentation_visualization_plan(
        engine,
        presentation.model_dump(mode="json"),
    )
    assert warnings == []
    assert engine["data"]["charts"][0]["title"] == "Regional revenue"
    assert engine["data"]["charts"][0]["data"] == original_data["charts"][0]["data"]
    assert engine["data"]["dimensions"] == original_data["dimensions"]
    assert engine["data"]["metrics"] == original_data["metrics"]
    assert engine["data"]["layout"] == plan["layout"]


def test_invalid_agent_three_plan_falls_back_to_original_chart(monkeypatch):
    monkeypatch.setenv("INSIGHTOS_DASHBOARD_VISUALIZATION_PLANNER_ENABLED", "true")
    engine = engine_result()
    original_chart = copy.deepcopy(engine["data"]["charts"][0])

    monkeypatch.setattr(
        specialist_agents,
        "_invoke",
        lambda *_args, **_kwargs: (
            PresentationAssessment(
                contract_version=1,
                status="completed",
                summary="The verified chart is ready.",
            ),
            "presentation-model",
        ),
    )
    monkeypatch.setattr(
        visualization_planner,
        "_invoke",
        lambda *_args, **_kwargs: (VisualizationPlanOutput({"mode": "edit"}), "planner-model"),
    )

    presentation, _model_name = specialist_agents.run_presentation(
        object(),
        objective="Show revenue by region",
        workflow_id="b" * 32,
        conversation_id=7,
        data_intelligence={"observed_fields": ["region", "revenue"]},
        engine_result=engine,
        allowed_references=[],
    )

    assert presentation.visualization_planning_status == "fallback"
    assert presentation.visualization_plan is None
    warnings = runtime._apply_presentation_visualization_plan(
        engine,
        presentation.model_dump(mode="json"),
    )
    assert warnings
    assert engine["data"]["charts"][0] == original_chart


def test_edit_planner_receives_only_contract_snapshot_and_safe_engine_context(monkeypatch):
    engine = engine_result()
    provenance = {
        "dataset_id": engine["data"]["dataset_id"],
        "file_id": engine["data"]["file_id"],
        "source_fingerprint": engine["data"]["source_fingerprint"],
        "result_type": "agent_engine_result",
        "result_identity": "c" * 32,
    }
    candidates = build_visualization_candidates(
        engine["data"]["charts"],
        infer_engine_field_types(engine["data"]),
        provenance,
    )
    snapshot = {
        "components": [{
            "component_id": candidates[0]["component_id"],
            "result_reference": candidates[0]["result_reference"],
            "specification": copy.deepcopy(candidates[0]["specification"]),
        }],
        "layout": [],
        "provenance": provenance,
    }
    plan = {
        "contract_name": "insightos.dashboard_visualization_plan",
        "contract_version": 1,
        "mode": "edit",
        "base_revision": canonical_revision(snapshot),
        "components": [],
        "layout": [],
        "unsupported_requests": [],
        "edit_proposals": [{
            "operation": "set_chart_text",
            "component_id": "chart-0",
            "title": "Regional revenue",
        }],
    }
    captured = {}

    def fake_invoke(*_args, **kwargs):
        captured.update(kwargs["context"])
        return VisualizationPlanOutput(plan), "planner-model"

    monkeypatch.setattr(visualization_planner, "_invoke", fake_invoke)
    result = visualization_planner.propose_dashboard_edits(
        router=object(),
        objective="Rename the chart",
        workflow_id="c" * 32,
        conversation_id=7,
        engine_context={
            "status": "succeeded",
            "data": {
                "dataset_id": 1,
                "file_id": 2,
                "source_fingerprint": "d" * 64,
                "result_type": "agent_engine_result",
                "result_identity": "c" * 32,
            },
            "private_rows": [{"customer": "PRIVATE_VALUE"}],
        },
        current_snapshot=snapshot,
        candidates=candidates,
        enabled=True,
    )

    assert result.status == "validated"
    assert captured["engine_result"]["data"] == {
        "dataset_id": 1,
        "file_id": 2,
        "source_fingerprint": "d" * 64,
        "result_type": "agent_engine_result",
        "result_identity": "c" * 32,
    }
    assert "PRIVATE_VALUE" not in json.dumps(captured)
    assert "values" not in json.dumps(captured["verified_candidates"])
