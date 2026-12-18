from __future__ import annotations

import copy

import pytest

from app.agent.visualization_contract import (
    VisualizationContractError,
    adapt_visualization_plan,
    adapt_plan_to_charts,
    build_visualization_candidates,
    canonical_revision,
    normalize_result_provenance,
    provenance_matches_result,
    validate_edit_proposals,
    validate_generation_plan,
    validate_generation_plan_partial,
)

TEST_PROVENANCE = {
    "dataset_id": 1,
    "file_id": 2,
    "source_fingerprint": "a" * 64,
    "result_type": "test_result",
    "result_identity": "test-workflow",
}


def chart_result():
    return {
        "title": "Revenue by region",
        "chart_type": "horizontal_bar",
        "x_field": "region",
        "y_field": "revenue",
        "data": {
            "labels": ["North", "South"],
            "series": [{"name": "revenue", "values": [20, 10]}],
        },
    }


def build_candidates(charts, field_types):
    return build_visualization_candidates(charts, field_types, TEST_PROVENANCE)


def renderer_cases():
    return [
        (
            {
                **chart_result(),
                "data": {
                    "labels": ["North", "South"],
                    "series": [{"name": "revenue", "values": [20, 10]}],
                },
            },
            {"region": "string", "revenue": "number"},
            "ranked_bar",
            "horizontal_bar",
        ),
        (
            {
                "title": "Revenue by channel",
                "chart_type": "bar",
                "x_field": "region",
                "y_field": "revenue",
                "series_field": "channel",
                "data": {
                    "labels": ["North", "South"],
                    "series": [
                        {"name": "Retail", "values": [20, 10]},
                        {"name": "Online", "values": [12, 8]},
                    ],
                },
            },
            {"region": "category", "revenue": "number", "channel": "category"},
            "grouped_bar",
            "bar",
        ),
        (
            {
                "title": "Revenue trend",
                "chart_type": "line",
                "x_field": "month",
                "y_field": "revenue",
                "data": {
                    "labels": ["Jan", "Feb", "Mar"],
                    "x_values": ["2026-01", "2026-02", "2026-03"],
                    "series": [{"name": "revenue", "values": [10, 12, 15]}],
                },
            },
            {"month": "datetime", "revenue": "number"},
            "line_chart",
            "line",
        ),
        (
            {
                "title": "Revenue mix",
                "chart_type": "donut",
                "x_field": "region",
                "y_field": "revenue",
                "data": {
                    "labels": ["North", "South"],
                    "series": [{"name": "revenue", "values": [20, 10]}],
                },
            },
            {"region": "category", "revenue": "number"},
            "donut_chart",
            "donut",
        ),
        (
            {
                "title": "Revenue by region and channel",
                "chart_type": "stacked_bar",
                "x_field": "region",
                "y_field": "revenue",
                "series_field": "channel",
                "data": {
                    "labels": ["North", "South"],
                    "series": [
                        {"name": "Retail", "values": [20, 10]},
                        {"name": "Online", "values": [12, 8]},
                    ],
                },
            },
            {"region": "category", "revenue": "number", "channel": "category"},
            "stacked_bar",
            "stacked_bar",
        ),
        (
            {
                "title": "Value distribution",
                "chart_type": "histogram",
                "x_field": "value",
                "y_field": "frequency",
                "data": {
                    "labels": ["0-10", "10-20", "20-30"],
                    "series": [{"name": "Frequency", "values": [4, 2, 1]}],
                },
            },
            {"value": "number"},
            "histogram",
            "histogram",
        ),
        (
            {
                "title": "Value relationship",
                "chart_type": "scatter",
                "x_field": "weight",
                "y_field": "revenue",
                "data": {
                    "points": [
                        {"x": 1.0, "y": 2.0},
                        {"x": 2.0, "y": 3.0},
                    ],
                },
            },
            {"weight": "number", "revenue": "number"},
            "scatter_plot",
            "scatter",
        ),
        (
            {
                "title": "Revenue heatmap",
                "chart_type": "heatmap",
                "x_field": "month",
                "y_field": "revenue",
                "series_field": "region",
                "data": {
                    "labels": ["Jan", "Feb"],
                    "series": [
                        {"name": "North", "values": [20, 15]},
                        {"name": "South", "values": [10, 8]},
                    ],
                },
            },
            {"month": "category", "region": "category", "revenue": "number"},
            "heatmap",
            "heatmap",
        ),
    ]


def generation_plan(candidate):
    return {
        "contract_name": "insightos.dashboard_visualization_plan",
        "contract_version": 1,
        "mode": "generate",
        "base_revision": None,
        "components": [
            {
                "component_id": candidate["component_id"],
                "result_reference": candidate["result_reference"],
                "specification": copy.deepcopy(candidate["specification"]),
            }
        ],
        "layout": [
            {
                "chart_index": 0,
                "x": 0,
                "y": 0,
                "width": 6,
                "height": 6,
            }
        ],
        "unsupported_requests": [],
        "edit_proposals": [],
    }


def edit_plan(snapshot, operation):
    return {
        "contract_name": "insightos.dashboard_visualization_plan",
        "contract_version": 1,
        "mode": "edit",
        "base_revision": canonical_revision(snapshot),
        "components": [],
        "layout": [],
        "unsupported_requests": [],
        "edit_proposals": [operation],
    }


def test_generation_plan_adapts_only_title_and_preserves_chart_values():
    baseline = [chart_result()]
    candidates = build_candidates(
        baseline,
        {"region": "string", "revenue": "number"},
    )
    assert len(candidates) == 1
    plan = generation_plan(candidates[0])
    plan["components"][0]["specification"]["layout"]["title"] = "Regional revenue"

    validated = validate_generation_plan(plan, candidates)
    charts, layout = adapt_plan_to_charts(validated, candidates, baseline)

    assert charts[0]["title"] == "Regional revenue"
    assert charts[0]["data"] == baseline[0]["data"]
    assert layout == plan["layout"]


def test_generation_rejects_mapping_changes_and_unavailable_renderers():
    baseline = [chart_result()]
    candidates = build_candidates(
        baseline,
        {"region": "string", "revenue": "number"},
    )

    changed_mapping = generation_plan(candidates[0])
    changed_mapping["components"][0]["specification"]["data_mappings"]["category"] = "invented"
    with pytest.raises(VisualizationContractError, match="only select verified charts"):
        validate_generation_plan(changed_mapping, candidates)

    changed_renderer = generation_plan(candidates[0])
    changed_renderer["components"][0]["specification"]["visualization_id"] = "area_chart"
    with pytest.raises(VisualizationContractError, match="renderer"):
        validate_generation_plan(changed_renderer, candidates)


def test_generation_rejects_overlapping_layout():
    baseline = [chart_result(), chart_result()]
    candidates = build_candidates(
        baseline,
        {"region": "string", "revenue": "number"},
    )
    plan = generation_plan(candidates[0])
    second = copy.deepcopy(plan["components"][0])
    second["component_id"] = candidates[1]["component_id"]
    second["result_reference"] = candidates[1]["result_reference"]
    plan["components"].append(second)
    plan["layout"].append(
        {
            "chart_index": 1,
            "x": 3,
            "y": 2,
            "width": 6,
            "height": 6,
        }
    )

    with pytest.raises(VisualizationContractError, match="must not overlap"):
        validate_generation_plan(plan, candidates)


def test_edit_proposal_requires_current_revision_and_user_approval():
    charts = [chart_result()]
    candidates = build_candidates(
        charts,
        {"region": "string", "revenue": "number"},
    )
    snapshot = {
        "components": [
            {
                "component_id": candidates[0]["component_id"],
                "result_reference": candidates[0]["result_reference"],
                "specification": copy.deepcopy(candidates[0]["specification"]),
            }
        ],
        "layout": [],
        "provenance": {
            key: value
            for key, value in TEST_PROVENANCE.items()
        },
    }
    plan = edit_plan(
        snapshot,
        {
            "operation": "set_chart_text",
            "component_id": "chart-0",
            "title": "Regional revenue",
        },
    )

    proposal = validate_edit_proposals(plan, snapshot, candidates)

    assert proposal["requires_user_approval"] is True
    assert proposal["proposed_snapshot"]["components"][0]["specification"]["layout"]["title"] == "Regional revenue"
    assert snapshot["components"][0]["specification"]["layout"]["title"] == "Revenue by region"

    changed_snapshot = copy.deepcopy(snapshot)
    changed_snapshot["components"][0]["specification"]["layout"]["title"] = "Manual edit"
    with pytest.raises(VisualizationContractError, match="changed while"):
        validate_edit_proposals(plan, changed_snapshot, candidates)


def test_edit_proposal_rejects_blank_chart_titles():
    candidates = build_candidates(
        [chart_result()],
        {"region": "string", "revenue": "number"},
    )
    snapshot = {
        "components": [{
            "component_id": candidates[0]["component_id"],
            "result_reference": candidates[0]["result_reference"],
            "specification": copy.deepcopy(candidates[0]["specification"]),
        }],
        "layout": [],
        "provenance": TEST_PROVENANCE,
    }

    with pytest.raises(VisualizationContractError, match="visible character"):
        validate_edit_proposals(
            edit_plan(snapshot, {
                "operation": "set_chart_text",
                "component_id": candidates[0]["component_id"],
                "title": "   ",
            }),
            snapshot,
            candidates,
        )


def test_edit_mapping_change_requires_deterministic_recalculation():
    charts = [chart_result()]
    candidates = build_candidates(
        charts,
        {"region": "string", "revenue": "number"},
    )
    snapshot = {
        "components": [
            {
                "component_id": candidates[0]["component_id"],
                "result_reference": candidates[0]["result_reference"],
                "specification": copy.deepcopy(candidates[0]["specification"]),
            }
        ],
        "layout": [],
        "provenance": {
            key: value
            for key, value in TEST_PROVENANCE.items()
        },
    }
    plan = edit_plan(
        snapshot,
        {
            "operation": "set_field_mappings",
            "component_id": "chart-0",
            "data_mappings": {"category": "region", "measure": "new_revenue"},
        },
    )

    with pytest.raises(VisualizationContractError, match="new deterministic analytics result"):
        validate_edit_proposals(plan, snapshot, candidates)


def test_edit_snapshot_rejects_fields_outside_visualization_contract():
    charts = [chart_result()]
    candidates = build_candidates(
        charts,
        {"region": "string", "revenue": "number"},
    )
    snapshot = {
        "components": [
            {
                "component_id": candidates[0]["component_id"],
                "result_reference": candidates[0]["result_reference"],
                "specification": copy.deepcopy(candidates[0]["specification"]),
            }
        ],
        "layout": [],
        "provenance": {
            key: value
            for key, value in TEST_PROVENANCE.items()
        },
        "raw_data": {"private": "must not enter an edit snapshot"},
    }
    plan = edit_plan(
        snapshot,
        {
            "operation": "set_chart_text",
            "component_id": "chart-0",
            "title": "Regional revenue",
        },
    )

    with pytest.raises(VisualizationContractError, match="outside the visualization contract"):
        validate_edit_proposals(plan, snapshot, candidates)


def test_duplicate_chart_can_be_edited_by_its_new_component_id():
    charts = [chart_result()]
    candidates = build_candidates(
        charts,
        {"region": "string", "revenue": "number"},
    )
    snapshot = {
        "components": [
            {
                "component_id": candidates[0]["component_id"],
                "result_reference": candidates[0]["result_reference"],
                "specification": copy.deepcopy(candidates[0]["specification"]),
            }
        ],
        "layout": [],
        "provenance": {
            key: value
            for key, value in TEST_PROVENANCE.items()
        },
    }
    plan = edit_plan(
        snapshot,
        {
            "operation": "duplicate_component",
            "source_component_id": "chart-0",
            "component_id": "chart-1",
        },
    )
    plan["edit_proposals"].append(
        {
            "operation": "set_chart_text",
            "component_id": "chart-1",
            "title": "Regional revenue copy",
        }
    )

    proposal = validate_edit_proposals(plan, snapshot, candidates)

    assert proposal["proposed_snapshot"]["components"][1]["component_id"] == "chart-1"
    assert proposal["proposed_snapshot"]["components"][1]["specification"]["layout"]["title"] == "Regional revenue copy"


def test_candidate_builder_excludes_unsupported_or_malformed_chart_types():
    charts = [
        {
            **chart_result(),
            "chart_type": "treemap",
        },
        {
            **chart_result(),
            "data": {
                "labels": ["North", "South"],
                "series": [{"name": "revenue", "values": [20, float("nan")]}],
            },
        },
    ]

    assert build_candidates(
        charts,
        {"region": "string", "revenue": "number"},
    ) == []


def test_all_supported_renderers_adapt_with_exact_data_and_verified_references():
    for chart, field_types, visualization_id, renderer in renderer_cases():
        candidates = build_candidates([chart], field_types)

        assert len(candidates) == 1
        candidate = candidates[0]
        assert candidate["visualization_id"] == visualization_id
        assert candidate["renderer"] == renderer
        assert candidate["result_reference"].startswith("result-")
        plan = generation_plan(candidate)
        plan["components"][0]["specification"]["layout"]["title"] = "Verified title"

        adapted = adapt_visualization_plan(
            validate_generation_plan(plan, candidates),
            candidates,
            [chart],
        )

        assert adapted.status == "adapted"
        assert adapted.charts[0]["chart_type"] == chart["chart_type"]
        assert adapted.charts[0]["data"] == chart["data"]
        assert adapted.charts[0]["title"] == "Verified title"
        assert adapted.provenance["status"] == "verified"
        assert adapted.component_references == [{
            "chart_index": 0,
            "component_id": candidate["component_id"],
            "result_reference": candidate["result_reference"],
        }]


def test_candidate_builder_requires_verified_field_types_and_valid_chart_shapes():
    line, line_types, _, _ = renderer_cases()[2]
    unordered_line = copy.deepcopy(line)
    unordered_line["data"]["x_values"] = ["2026-03", "2026-02", "2026-01"]
    duplicate_category = chart_result()
    duplicate_category["data"]["labels"] = ["North", "North"]
    zero_donut, donut_types, _, _ = renderer_cases()[3]
    zero_donut["data"]["series"][0]["values"] = [0, 0]
    bad_histogram, histogram_types, _, _ = renderer_cases()[5]
    bad_histogram["data"]["labels"] = [f"bin-{index}" for index in range(101)]
    bad_histogram["data"]["series"][0]["values"] = [1] * 101

    assert build_visualization_candidates([line], {}) == []
    assert build_candidates([unordered_line], line_types) == []
    assert build_candidates(
        [duplicate_category],
        {"region": "string", "revenue": "number"},
    ) == []
    assert build_candidates([zero_donut], donut_types) == []
    assert build_candidates([bad_histogram], histogram_types) == []


def test_result_reference_binds_chart_data_and_verified_source_identity():
    chart, field_types, _, _ = renderer_cases()[0]
    original = build_candidates([chart], field_types)
    plan = generation_plan(original[0])

    changed_chart = copy.deepcopy(chart)
    changed_chart["data"]["series"][0]["values"][0] += 1
    changed_source = {
        **TEST_PROVENANCE,
        "source_fingerprint": "b" * 64,
    }
    changed_candidates = build_visualization_candidates(
        [changed_chart],
        field_types,
        changed_source,
    )

    assert original[0]["result_reference"] != changed_candidates[0]["result_reference"]
    with pytest.raises(VisualizationContractError, match="different analytics result"):
        validate_generation_plan(plan, changed_candidates)


def test_result_provenance_comparison_normalizes_valid_fingerprint_case():
    provenance = normalize_result_provenance(TEST_PROVENANCE)

    assert provenance_matches_result(
        provenance,
        {
            **TEST_PROVENANCE,
            "source_fingerprint": TEST_PROVENANCE["source_fingerprint"].upper(),
        },
    )
    assert not provenance_matches_result(
        provenance,
        {**TEST_PROVENANCE, "dataset_id": 3},
    )
    assert not provenance_matches_result(
        provenance,
        {**TEST_PROVENANCE, "source_fingerprint": "invalid"},
    )


def test_partial_plan_keeps_valid_chart_and_restores_invalid_chart_deterministically():
    chart = chart_result()
    baseline = [chart, {**copy.deepcopy(chart), "title": "Second chart"}]
    candidates = build_candidates(
        baseline,
        {"region": "string", "revenue": "number"},
    )
    plan = generation_plan(candidates[0])
    second_component = copy.deepcopy(plan["components"][0])
    second_component["component_id"] = candidates[1]["component_id"]
    second_component["result_reference"] = candidates[1]["result_reference"]
    second_component["specification"] = copy.deepcopy(candidates[1]["specification"])
    second_component["specification"]["visualization_id"] = "unsupported_renderer"
    plan["components"].append(second_component)
    plan["layout"][0]["width"] = 6
    plan["layout"].append({
        "chart_index": 1,
        "x": 6,
        "y": 0,
        "width": 6,
        "height": 6,
    })

    validated, issues = validate_generation_plan_partial(plan, candidates)
    adapted = adapt_visualization_plan(
        validated,
        candidates,
        baseline,
        issues=issues,
    )

    assert len(issues) == 1
    assert issues[0]["category"] == "renderer"
    assert adapted.status == "partial"
    assert adapted.layout == plan["layout"][:1]
    assert adapted.charts[0]["title"] == baseline[0]["title"]
    assert adapted.charts[1] == baseline[1]


def test_partial_plan_keeps_verified_charts_when_layout_fails_schema_validation():
    baseline = [chart_result(), {**chart_result(), "title": "Second chart"}]
    candidates = build_candidates(
        baseline,
        {"region": "string", "revenue": "number"},
    )
    plan = generation_plan(candidates[0])
    second_component = copy.deepcopy(plan["components"][0])
    second_component.update(
        component_id=candidates[1]["component_id"],
        result_reference=candidates[1]["result_reference"],
        specification=copy.deepcopy(candidates[1]["specification"]),
    )
    plan["components"].append(second_component)
    plan["layout"][0]["x"] = -1

    validated, issues = validate_generation_plan_partial(plan, candidates)
    adapted = adapt_visualization_plan(
        validated,
        candidates,
        baseline,
        issues=issues,
    )

    assert len(adapted.charts) == 2
    assert [chart["data"] for chart in adapted.charts] == [
        chart["data"] for chart in baseline
    ]
    assert adapted.layout == []
    assert adapted.status == "partial"
    assert issues[0]["code"] == "layout_invalid"


def test_partial_plan_keeps_verified_charts_when_layout_overlaps():
    baseline = [chart_result(), {**chart_result(), "title": "Second chart"}]
    candidates = build_candidates(
        baseline,
        {"region": "string", "revenue": "number"},
    )
    plan = generation_plan(candidates[0])
    second_component = copy.deepcopy(plan["components"][0])
    second_component.update(
        component_id=candidates[1]["component_id"],
        result_reference=candidates[1]["result_reference"],
        specification=copy.deepcopy(candidates[1]["specification"]),
    )
    plan["components"].append(second_component)
    plan["layout"].append({
        "chart_index": 1,
        "x": 3,
        "y": 2,
        "width": 6,
        "height": 6,
    })

    validated, issues = validate_generation_plan_partial(plan, candidates)
    adapted = adapt_visualization_plan(
        validated,
        candidates,
        baseline,
        issues=issues,
    )

    assert len(adapted.charts) == 2
    assert adapted.layout == []
    assert adapted.status == "partial"
    assert issues[0]["code"] == "layout_invalid"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("contract_name", "wrong.contract"),
        ("contract_version", 2),
    ],
)
def test_generation_rejects_wrong_contract_identity(field, value):
    candidates = build_candidates(
        [chart_result()],
        {"region": "string", "revenue": "number"},
    )
    plan = generation_plan(candidates[0])
    plan[field] = value

    with pytest.raises(VisualizationContractError):
        validate_generation_plan(plan, candidates)


def test_layout_rejects_negative_chart_indexes_even_for_edit_snapshots():
    candidates = build_candidates(
        [chart_result()],
        {"region": "string", "revenue": "number"},
    )
    snapshot = {
        "components": [{
            "component_id": candidates[0]["component_id"],
            "result_reference": candidates[0]["result_reference"],
            "specification": copy.deepcopy(candidates[0]["specification"]),
        }],
        "layout": [{
            "chart_index": -1,
            "x": 0,
            "y": 0,
            "width": 6,
            "height": 6,
        }],
        "provenance": {
            key: value
            for key, value in TEST_PROVENANCE.items()
        },
    }
    plan = edit_plan(snapshot, {
        "operation": "set_chart_text",
        "component_id": "chart-0",
        "title": "Regional revenue",
    })

    with pytest.raises(VisualizationContractError, match="layout"):
        validate_edit_proposals(plan, snapshot, candidates)
