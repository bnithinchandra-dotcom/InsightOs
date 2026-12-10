from types import SimpleNamespace
import unittest

import pyarrow as pa

from app.agent.automatic_dashboard import build_dashboard_report


class AutomaticDashboardReportTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
