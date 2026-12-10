import unittest

from app.agent.data_cleaning import (
    _CLEANING_REQUEST,
    _cleaning_steps,
    _resolve_cleaning_table,
)


class CleaningIntentTests(unittest.TestCase):
    def setUp(self):
        self.schema = [
            {"name": "amount", "type": "string"},
            {"name": "event_date", "type": "string"},
        ]

    def test_explicit_type_conversion_creates_a_plan_step(self):
        prompt = "Convert amount to integer"
        self.assertIsNotNone(_CLEANING_REQUEST.search(prompt))
        steps, issue = _cleaning_steps(prompt, self.schema)
        self.assertIsNone(issue)
        self.assertEqual(
            steps,
            [
                {
                    "step_id": "convert-type",
                    "operation_id": "da.type_conversion",
                    "configuration": {
                        "columns": ["amount"],
                        "target_type": "integer",
                    },
                }
            ],
        )

    def test_text_date_conversion_requires_explicit_format(self):
        steps, issue = _cleaning_steps("Convert event_date to date", self.schema)
        self.assertEqual(steps, [])
        self.assertIn("explicit date format", issue)

        steps, issue = _cleaning_steps(
            "Convert event_date to date using format '%d/%m/%Y'",
            self.schema,
        )
        self.assertIsNone(issue)
        self.assertEqual(steps[0]["configuration"]["date_format"], "%d/%m/%Y")

    def test_exact_column_name_is_not_confused_with_a_longer_name(self):
        schema = self.schema + [{"name": "amount_total", "type": "string"}]
        steps, issue = _cleaning_steps("Convert amount to integer", schema)
        self.assertIsNone(issue)
        self.assertEqual(steps[0]["configuration"]["columns"], ["amount"])

    def test_outlier_detection_and_removal_require_explicit_methods(self):
        schema = self.schema + [{"name": "score", "type": "double"}]
        steps, issue = _cleaning_steps(
            "Detect outliers in score using IQR",
            schema,
        )
        self.assertIsNone(issue)
        self.assertEqual(steps[0]["operation_id"], "da.numeric_outlier_detection")
        self.assertEqual(
            steps[0]["configuration"],
            {"columns": ["score"], "method": "iqr"},
        )

        steps, issue = _cleaning_steps(
            "Remove outliers in score using IQR",
            schema,
        )
        self.assertIsNone(issue)
        self.assertEqual(
            steps[0]["configuration"]["strategy"],
            "iqr_remove",
        )

        steps, issue = _cleaning_steps("Detect outliers in score", schema)
        self.assertEqual(steps, [])
        self.assertIn("Specify IQR or Z-score", issue)

    def test_constant_fill_category_mapping_and_column_removal_are_explicit(self):
        schema = [
            {"name": "amount", "type": "double"},
            {"name": "status", "type": "string"},
        ]
        steps, issue = _cleaning_steps(
            "Fill missing in amount with constant 0",
            schema,
        )
        self.assertIsNone(issue)
        self.assertEqual(
            steps[0]["configuration"]["constant_number"],
            0.0,
        )

        steps, issue = _cleaning_steps(
            "Map category status captured=paid, failed=rejected",
            schema,
        )
        self.assertIsNone(issue)
        self.assertEqual(
            steps[0]["operation_id"],
            "ba.category_mapping",
        )
        self.assertEqual(
            steps[0]["configuration"]["mappings"],
            [
                {"from": "captured", "to": "paid"},
                {"from": "failed", "to": "rejected"},
            ],
        )

        steps, issue = _cleaning_steps(
            "Remove column status",
            schema,
        )
        self.assertIsNone(issue)
        self.assertEqual(
            steps[0]["operation_id"],
            "da.column_removal",
        )

    def test_mean_median_and_mode_imputation_require_explicit_supported_columns(self):
        schema = [
            {"name": "amount", "type": "double"},
            {"name": "status", "type": "string"},
            {"name": "active", "type": "bool"},
        ]

        steps, issue = _cleaning_steps("Fill missing in amount with median", schema)
        self.assertIsNone(issue)
        self.assertEqual(steps[0]["configuration"]["strategy"], "median")
        self.assertEqual(steps[0]["configuration"]["columns"], ["amount"])

        steps, issue = _cleaning_steps("Impute missing in amount with mean", schema)
        self.assertIsNone(issue)
        self.assertEqual(steps[0]["configuration"]["strategy"], "mean")

        steps, issue = _cleaning_steps("Fill missing in status with mode", schema)
        self.assertIsNone(issue)
        self.assertEqual(steps[0]["configuration"]["strategy"], "most_frequent")
        self.assertEqual(steps[0]["configuration"]["columns"], ["status"])

        steps, issue = _cleaning_steps("Fill missing in active with mode", schema)
        self.assertIsNone(issue)
        self.assertEqual(steps[0]["configuration"]["strategy"], "most_frequent")
        self.assertEqual(steps[0]["configuration"]["columns"], ["active"])

        steps, issue = _cleaning_steps("Fill missing in status with median", schema)
        self.assertIsNotNone(issue)
        self.assertEqual(steps, [])

        steps, issue = _cleaning_steps("Fill missing with median", schema)
        self.assertIsNotNone(issue)
        self.assertIn("exactly one", issue)

    def test_explicit_and_ambiguous_multi_table_selection_is_fail_closed(self):
        tables = [
            {"table_index": 0, "table_name": "Sales", "schema": []},
            {"table_index": 1, "table_name": "Returns", "schema": []},
            {"table_index": 2, "table_name": "Sales", "schema": []},
        ]

        selected, issue = _resolve_cleaning_table("Clean table index 1", tables)
        self.assertIsNone(issue)
        self.assertEqual(selected["table_index"], 1)

        selected, issue = _resolve_cleaning_table("Clean the Returns table", tables)
        self.assertIsNone(issue)
        self.assertEqual(selected["table_index"], 1)

        selected, issue = _resolve_cleaning_table("Clean the Sales table", tables)
        self.assertIsNone(selected)
        self.assertIn("ambiguous", issue)

        selected, issue = _resolve_cleaning_table("Clean table index 99", tables)
        self.assertIsNone(selected)
        self.assertIn("multiple tables", issue)

        selected, issue = _resolve_cleaning_table("Clean the data", tables)
        self.assertIsNone(selected)
        self.assertIn("Name the exact table", issue)


if __name__ == "__main__":
    unittest.main()
