from contextlib import contextmanager
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pyarrow as pa

from app.agent.automatic_dashboard import (
    _dashboard_field_types,
    apply_dashboard_instructions,
    automatic_chat_dashboard,
    build_dashboard_report,
)
from app.agent.visualization_contract import build_visualization_candidates
from app.agent.visualization_planner import VisualizationPlanOutput
from app.auth import Principal


class AutomaticDashboardReportTests(unittest.TestCase):
    def test_preserves_explicit_dashboard_title_axes_and_values(self):
        table = pa.table({
            "Region": ["North", "South", "North"],
            "Category": ["A", "B", "A"],
            "Quantity": [3, 5, 2],
            "Total Price": [10, 20, 30],
        })
        report = {"metrics": [{"label": "Orders", "value": 3}], "charts": []}
        title = apply_dashboard_instructions(report,
            "Create and save an executive dashboard titled Phase 3A.4 Chat Acceptance from the selected file. "
            "Show total Quantity and total Total Price, with a bar chart of total Quantity by Region "
            "and a bar chart of total Total Price by Category.", table)
        self.assertEqual(title, "Phase 3A.4 Chat Acceptance")
        self.assertEqual([(chart["x_field"], chart["source_measure"], chart["aggregation"])
                          for chart in report["charts"]],
                         [("Region", "Quantity", "sum"), ("Category", "Total Price", "sum")])
        self.assertEqual([c["data"]["series"][0]["values"] for c in report["charts"]], [[5, 5], [40, 20]])
        self.assertEqual([m["value"] for m in report["metrics"]], [3, 10, 60])

    def test_rejects_unresolvable_or_unsupported_explicit_charts(self):
        table = pa.table({"Region": ["North", "South"], "Quantity": [2, 4]})
        for prompt in (
            "Build a dashboard with a bar chart of total Quantity by Department.",
            "Build a dashboard with a bar chart of total Region by Quantity.",
            "Build a dashboard with a line chart of total Quantity by Region.",
            "Build a dashboard with a bar chart of total Quantity by Region where Quantity > 2.",
        ):
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                apply_dashboard_instructions({"metrics": [], "charts": []}, prompt, table)

    def test_builds_five_commerce_kpis_and_five_distinct_charts(self):
        source = SimpleNamespace(
            table=pa.table({
                "customer id": ["C1", "C2", "C1", "C3"],
                "Region": ["North", "South", "North", "West"],
                "Product Name": ["Laptop", "Mouse", "Laptop", "Watch"],
                "Category": ["Electronics", "Accessories", "Electronics", "Wearables"],
                "Quantity": [2, 1, 3, 2],
                "Total Price": [200, 30, 300, 80],
                "Shipping Status": ["Delivered", "In Transit", "Returned", "Unknown"],
                "Order Date": [
                    "2024-01-03",
                    "2024-01-15",
                    "2024-02-02",
                    "2024-02-14",
                ],
            }),
            dataset_id=27,
            file_id=27,
            table_index=0,
            checksum="a" * 64,
            artifact_sha256="b" * 64,
        )

        report = build_dashboard_report(source)

        self.assertEqual(len(report["metrics"]), 5)
        self.assertEqual(
            [metric["label"] for metric in report["metrics"]],
            ["Total revenue", "Orders", "Unique customers", "Units sold", "Average order value"],
        )
        self.assertEqual(
            [metric["value"] for metric in report["metrics"]],
            [610, 4, 3, 8, 152.5],
        )
        self.assertEqual(len(report["charts"]), 5)
        self.assertEqual(
            {chart["chart_type"] for chart in report["charts"]},
            {"line", "horizontal_bar", "bar", "donut", "histogram"},
        )
        self.assertEqual(
            report["provenance"]["dataset_id"],
            27,
        )
        self.assertEqual(report["provenance"]["file_id"], 27)

    def test_selects_data_supported_charts_and_excludes_identifier_columns(self):
        source = SimpleNamespace(
            table=pa.table({
                "month": ["2026-01-01", "2026-01-15", "2026-02-01", "2026-02-15", "2026-03-01"],
                "region": ["North", "South", "North", "South", "North"],
                "channel": ["Web", "Store", "Web", "Store", "Web"],
                "sales": [10, 20, 30, 40, 50],
                "units": [1, 2, 1, 3, 2],
                "sales_target": [100, 100, 100, 100, 100],
                "email": ["private@example.invalid"] * 5,
            }),
            dataset_id=1,
            file_id=2,
            table_index=0,
            checksum="a" * 64,
            artifact_sha256="b" * 64,
        )

        report = build_dashboard_report(source)
        chart_types = [chart["chart_type"] for chart in report["charts"]]

        self.assertIn("line", chart_types)
        self.assertIn("horizontal_bar", chart_types)
        self.assertIn("donut", chart_types)
        self.assertIn("histogram", chart_types)
        self.assertIn("scatter", chart_types)
        self.assertIn("heatmap", chart_types)
        self.assertEqual(report["metrics"][0], {"label": "Rows", "value": 5})
        latest_month = next(metric for metric in report["metrics"] if metric["label"] == "Latest month sales")
        self.assertEqual(latest_month["sparkline"], [30.0, 70.0, 50.0])
        self.assertAlmostEqual(latest_month["comparison_percent"], -28.5714285714)
        target_progress = next(metric for metric in report["metrics"] if metric["label"] == "sales target progress")
        self.assertEqual(target_progress["target_value"], 100)
        self.assertEqual(target_progress["progress_percent"], 150)
        self.assertNotIn("private@example.invalid", str(report))
        self.assertNotIn("email", str(report))

    def test_chat_dashboard_uses_validated_planner_and_preserves_deterministic_values(self):
        source = SimpleNamespace(
            table=pa.table({
                "region": ["North", "South", "North", "South"],
                "channel": ["Web", "Store", "Web", "Store"],
                "sales": [10, 20, 30, 40],
                "units": [1, 2, 1, 3],
            }),
            dataset_id=1,
            file_id=2,
            table_index=0,
            checksum="a" * 64,
            artifact_sha256="b" * 64,
        )
        report = build_dashboard_report(source)
        provenance = {
            "dataset_id": source.dataset_id,
            "file_id": source.file_id,
            "source_fingerprint": source.checksum,
            "result_type": "automatic_dashboard",
            "result_identity": "c" * 32,
        }
        candidates = build_visualization_candidates(
            report["charts"],
            _dashboard_field_types(source.table),
            provenance,
        )
        self.assertTrue(candidates)
        candidate = candidates[0]
        plan = {
            "contract_name": "insightos.dashboard_visualization_plan",
            "contract_version": 1,
            "mode": "generate",
            "base_revision": None,
            "components": [{
                "component_id": candidate["component_id"],
                "result_reference": candidate["result_reference"],
                "specification": {
                    **candidate["specification"],
                    "layout": {
                        **candidate["specification"]["layout"],
                        "title": "Validated planner title",
                    },
                },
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

        @contextmanager
        def session_factory():
            yield object()

        from app import main
        from app.agent import automatic_dashboard, visualization_planner

        original_charts = report["charts"]
        with (
            patch.object(automatic_dashboard, "visualization_planner_enabled", return_value=True),
            patch.object(automatic_dashboard, "create_dashboard_planner_router", return_value=object()),
            patch.object(main, "_load_multi_dataset_sources", return_value=[source]),
            patch.object(
                visualization_planner,
                "_invoke",
                return_value=(VisualizationPlanOutput(plan), "planner-model"),
            ),
        ):
            outcome = automatic_chat_dashboard(
                "Create a dashboard from this dataset",
                1,
                2,
                owner=Principal(1),
                session_factory=session_factory,
                dashboard_id="c" * 32,
                conversation_id=11,
            )

        self.assertIsNotNone(outcome)
        dashboard = outcome.structured_results[0]["data"]
        self.assertEqual(dashboard["visualization_planning"]["status"], "validated")
        self.assertEqual(dashboard["charts"][0]["title"], "Validated planner title")
        self.assertEqual(
            dashboard["charts"][0]["data"],
            original_charts[candidate["chart_index"]]["data"],
        )
        self.assertEqual(dashboard["layout"], plan["layout"])


if __name__ == "__main__":
    unittest.main()
