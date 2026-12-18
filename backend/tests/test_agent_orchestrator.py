import unittest
from copy import deepcopy
from datetime import date

import pyarrow as pa
from app.agent.config import AgentSettings
from app.agent.contracts import ToolResult
from app.agent.runtime import execute_agent_request
from app.agent.tools import ToolRegistry
from app.multi_dataset_analytics import (
    AnalyticsSource,
    JoinKey,
    JoinStep,
    Metric,
    execute_join_aggregation,
    execute_single_source_analysis,
)
from tests.test_agent_inspection_handoff import inspection_inputs, schema_record
from app.agent.inspection_handoff import build_inspection_handoff
from app.provenance import canonical_sha256


class FakeRegistry(ToolRegistry):
    def __init__(self, handoff, files=None, fail_first=None, analysis_table=None, tamper_analysis=False):
        super().__init__(definitions=())
        self.handoff = handoff
        self.analysis_table = analysis_table
        self.tamper_analysis = tamper_analysis
        self.files = files or [
            {
                "id": handoff["file_id"],
                "dataset_id": handoff["dataset_id"],
                "filename": "accounts.csv",
                "status": "Ready",
            }
        ]
        self.fail_first = fail_first
        self.calls = []

    def provider_schemas(self):
        return (
            {"function": {"name": "list_files"}},
            {"function": {"name": "get_inspection_handoff"}},
        )

    def execute(self, name, raw_arguments, *, context=None):
        self.calls.append((name, raw_arguments, context))
        if self.fail_first == name and sum(call[0] == name for call in self.calls) == 1:
            result = ToolResult(
                status="failed",
                summary="Temporary read failure.",
                error_code="tool_execution_failed",
            )
        elif name == "list_files":
            result = ToolResult(
                status="succeeded",
                summary="Found dataset files.",
                data=self.files,
            )
        elif name == "get_inspection_handoff":
            result = ToolResult(
                status="succeeded",
                summary="Retrieved inspection handoff.",
                data=self.handoff,
            )
        elif name == "analyze_multiple_datasets" and self.analysis_table is not None:
            sources = [
                AnalyticsSource(
                    alias=source["alias"],
                    dataset_id=source["dataset_id"],
                    file_id=source["file_id"],
                    table_index=source["table_index"],
                    table=self.analysis_table,
                    checksum=self.handoff["source_sha256"],
                )
                for source in raw_arguments["sources"]
            ]
            joins = [
                JoinStep(
                    left=JoinKey(
                        step["left_key"]["alias"],
                        step["left_key"]["column"],
                    ),
                    right=JoinKey(
                        step["right_key"]["alias"],
                        step["right_key"]["column"],
                    ),
                    join_type=step["join_type"],
                    allow_many_to_many=step.get("allow_many_to_many", False),
                )
                for step in raw_arguments["joins"]
            ]
            dimensions = [
                JoinKey(item["alias"], item["column"])
                for item in raw_arguments["dimensions"]
            ]
            metrics = [
                Metric(
                    name=item["name"],
                    operation=item["operation"],
                    column=(
                        JoinKey(item["column"]["alias"], item["column"]["column"])
                        if item.get("column")
                        else None
                    ),
                )
                for item in raw_arguments["metrics"]
            ]
            analysis = execute_join_aggregation(
                sources,
                joins,
                dimensions,
                metrics,
            )
            result = ToolResult(
                status="succeeded",
                summary="Deterministic grouped analytics completed.",
                data=analysis,
                references=(
                    {
                        "type": "multi_dataset_execution",
                        "sha256": analysis["execution_fingerprint"],
                    },
                ),
            )
        elif name == "analyze_single_source" and self.analysis_table is not None:
            source = raw_arguments["source"]
            analysis = execute_single_source_analysis(
                AnalyticsSource(
                    alias=source["alias"], dataset_id=source["dataset_id"],
                    file_id=source["file_id"], table_index=source["table_index"],
                    table=self.analysis_table,
                    checksum=self.handoff["source_sha256"],
                ),
                raw_arguments["operation"],
                column=raw_arguments["column"],
                limit=raw_arguments["limit"],
            )
            if self.tamper_analysis:
                analysis["input_sources"][0]["file_id"] += 1
            result = ToolResult(
                status="succeeded", summary="Deterministic single-source analytics completed.",
                data=analysis,
            )
        else:
            raise AssertionError(f"Unexpected tool: {name}")
        return "{}", result, name


class UnexpectedProvider:
    def complete(self, _request):
        raise AssertionError("A deterministic inspection must not call the model.")


def build_handoff(dataset_id=7):
    file_record, profile, quality, operations = inspection_inputs()
    handoff = build_inspection_handoff(
        file_record=file_record,
        profile_response=profile,
        quality_response=quality,
        schema_analysis=schema_record(),
        preprocessing_operations=operations,
    )
    if dataset_id != handoff["dataset_id"]:
        def remap_dataset_ids(value):
            if isinstance(value, dict):
                return {
                    key: (
                        dataset_id
                        if key == "dataset_id" and item == handoff["dataset_id"]
                        else remap_dataset_ids(item)
                    )
                    for key, item in value.items()
                }
            if isinstance(value, list):
                return [remap_dataset_ids(item) for item in value]
            return value

        handoff = remap_dataset_ids(handoff)
        handoff["handoff_id"] = canonical_sha256(
            {key: value for key, value in handoff.items() if key != "handoff_id"}
        )
    return handoff


def build_grouped_analytics_handoff():
    file_record, profile, _quality, _operations = inspection_inputs()
    profile["profile_result"]["tables"][0].update(
        {
            "column_count": 3,
            "columns": [
                {
                    "name": "payment_status",
                    "position": 0,
                    "physical_types": ["string"],
                    "missing_value_count": 0,
                    "empty_value_count": 0,
                    "distinct_value_count": 2,
                    "distinct_count_exact": True,
                },
                {
                    "name": "price",
                    "position": 1,
                    "physical_types": ["integer"],
                    "missing_value_count": 0,
                    "empty_value_count": 0,
                    "distinct_value_count": 3,
                    "distinct_count_exact": True,
                },
                {
                    "name": "course_name",
                    "position": 2,
                    "physical_types": ["string"],
                    "missing_value_count": 0,
                    "empty_value_count": 0,
                    "distinct_value_count": 2,
                    "distinct_count_exact": True,
                },
            ],
        }
    )
    unavailable_quality = {
        "dataset_id": 7,
        "file_id": 11,
        "status": "NotStarted",
        "report_is_current": False,
        "quality_report": None,
    }
    return build_inspection_handoff(
        file_record=file_record,
        profile_response=profile,
        quality_response=unavailable_quality,
        schema_analysis=None,
        preprocessing_operations=[],
    )


def no_model_settings():
    return AgentSettings(
        provider="none",
        base_url=None,
        model=None,
        api_key=None,
        timeout_seconds=1,
        max_output_tokens=64,
        max_model_turns=2,
        max_tool_calls=2,
        max_history_messages=2,
    )


class OrchestratorTests(unittest.TestCase):
    def test_new_single_source_questions_use_pinned_deterministic_tool(self):
        table = pa.table({
            "payment_status": ["captured", "failed", "captured"],
            "price": [100, 200, 300],
            "course_name": ["Python", "SQL", "Python"],
        })
        cases = (
            ("Give me an overview of this dataset.", "3 rows and 3 columns"),
            ("What is the total price?", "Sum of price: 600"),
            ("Calculate the average price.", "Average of price: 200"),
            ("What is the minimum price?", "Minimum of price: 100"),
            ("What is the maximum price?", "Maximum of price: 300"),
            ("Show the top two payment_status values.", "captured: 2"),
            ("Which payment statuses occur most frequently?", "captured: 2"),
            ("Show missing-value percentages.", "price: 0 (0.00%)"),
            ("Show duplicate-row count and percentage.", "0 duplicate rows"),
        )
        for prompt, expected in cases:
            with self.subTest(prompt=prompt):
                registry = FakeRegistry(build_grouped_analytics_handoff(), analysis_table=table)
                outcome = execute_agent_request(
                    user_message=prompt, history=[],
                    context={"dataset_id": 7, "file_id": 11, "owner_user_id": 1},
                    settings=no_model_settings(), provider=UnexpectedProvider(), registry=registry,
                )
                self.assertEqual(outcome.status, "completed", outcome.assistant_text)
                self.assertIn(expected, outcome.assistant_text)
                self.assertEqual([call[0] for call in registry.calls], [
                    "list_files", "get_inspection_handoff", "analyze_single_source",
                ])
                self.assertEqual(registry.calls[-1][1]["source"]["file_id"], 11)
                self.assertEqual(outcome.telemetry, ())

    def test_single_source_file_mismatch_and_ambiguous_column_fail_closed(self):
        table = pa.table({
            "payment_status": ["captured", "failed", "captured"],
            "price": [100, 200, 300],
            "course_name": ["Python", "SQL", "Python"],
        })
        registry = FakeRegistry(build_grouped_analytics_handoff(), analysis_table=table)
        outcome = execute_agent_request(
            user_message="What is the total price?", history=[],
            context={"dataset_id": 7, "file_id": 12, "owner_user_id": 1},
            settings=no_model_settings(), provider=UnexpectedProvider(), registry=registry,
        )
        self.assertEqual(outcome.error_code, "dataset_scope_mismatch")
        self.assertFalse(any(call[0] == "analyze_single_source" for call in registry.calls))
        registry = FakeRegistry(build_grouped_analytics_handoff(), analysis_table=table)
        outcome = execute_agent_request(
            user_message="What is the total price and payment_status?", history=[],
            context={"dataset_id": 7, "file_id": 11, "owner_user_id": 1},
            settings=no_model_settings(), provider=UnexpectedProvider(), registry=registry,
        )
        self.assertEqual(outcome.status, "blocked")
        self.assertFalse(any(call[0] == "analyze_single_source" for call in registry.calls))

    def test_single_source_invalid_provenance_withholds_result(self):
        table = pa.table({
            "payment_status": ["captured", "failed", "captured"],
            "price": [100, 200, 300],
            "course_name": ["Python", "SQL", "Python"],
        })
        registry = FakeRegistry(
            build_grouped_analytics_handoff(),
            analysis_table=table,
            tamper_analysis=True,
        )
        outcome = execute_agent_request(
            user_message="What is the total price?", history=[],
            context={"dataset_id": 7, "file_id": 11, "owner_user_id": 1},
            settings=no_model_settings(), provider=UnexpectedProvider(), registry=registry,
        )
        self.assertEqual(outcome.error_code, "single_source_result_invalid")
        self.assertNotIn("600", outcome.assistant_text)

    def test_verified_date_column_routes_range_and_monthly_count(self):
        handoff = build_grouped_analytics_handoff()
        handoff["tables"][0]["columns"][0].update({
            "name": "payment_date", "physical_types": ["date32"],
            "missing_value_count": 1,
        })
        handoff["handoff_id"] = canonical_sha256({
            key: value for key, value in handoff.items() if key != "handoff_id"
        })
        table = pa.table({
            "payment_date": pa.array([
                date(2024, 2, 1), None, date(2024, 1, 3),
            ], type=pa.date32()),
            "price": [100, 200, 300],
            "course_name": ["Python", "SQL", "Python"],
        })
        for prompt, expected in (
            ("What is the date range of payment_date?", "2024-01-03 to 2024-02-01"),
            ("How many records per month by payment_date?", "2024-01: 1; 2024-02: 1"),
        ):
            with self.subTest(prompt=prompt):
                registry = FakeRegistry(handoff, analysis_table=table)
                outcome = execute_agent_request(
                    user_message=prompt, history=[],
                    context={"dataset_id": 7, "file_id": 11, "owner_user_id": 1},
                    settings=no_model_settings(), provider=UnexpectedProvider(), registry=registry,
                )
                self.assertEqual(outcome.status, "completed", outcome.assistant_text)
                self.assertIn(expected, outcome.assistant_text)

    def test_acceptance_grouped_questions_use_deterministic_single_source_analytics(self):
        table = pa.table(
            {
                "payment_status": ["captured", "failed", "captured"],
                "price": [100, 200, 300],
                "course_name": ["Python", "SQL", "Python"],
            }
        )
        cases = (
            (
                "How many rows have each payment_status?",
                ("captured: 2", "failed: 1"),
            ),
            (
                "What is the sum of price for each course_name across all rows?",
                ("Python: 400", "SQL: 200"),
            ),
        )
        for prompt, expected in cases:
            with self.subTest(prompt=prompt):
                registry = FakeRegistry(
                    build_grouped_analytics_handoff(),
                    analysis_table=table,
                )
                outcome = execute_agent_request(
                    user_message=prompt,
                    history=[],
                    context={"dataset_id": 7, "file_id": 11, "owner_user_id": 1},
                    settings=no_model_settings(),
                    provider=UnexpectedProvider(),
                    registry=registry,
                )

                self.assertEqual(outcome.status, "completed")
                for value in expected:
                    self.assertIn(value, outcome.assistant_text)
                self.assertEqual(
                    [call[0] for call in registry.calls],
                    [
                        "list_files",
                        "get_inspection_handoff",
                        "analyze_multiple_datasets",
                    ],
                )
                analysis_call = registry.calls[-1]
                self.assertEqual(len(analysis_call[1]["sources"]), 1)
                self.assertEqual(analysis_call[1]["joins"], [])
                self.assertEqual(analysis_call[2]["file_id"], 11)
                self.assertEqual(analysis_call[2]["user_message"], prompt)
                trace = next(
                    item
                    for item in outcome.structured_results
                    if item["tool"] == "orchestration_trace"
                )
                source_identity = trace["data"]["source_identity"]
                self.assertEqual(
                    {
                        key: source_identity[key]
                        for key in ("dataset_id", "file_id", "source_fingerprint")
                    },
                    {
                        "dataset_id": 7,
                        "file_id": 11,
                        "source_fingerprint": registry.handoff["source_sha256"],
                    },
                )
                result = next(
                    item
                    for item in outcome.structured_results
                    if item["tool"] == "analyze_multiple_datasets"
                )
                self.assertEqual(result["status"], "succeeded")
                self.assertEqual(
                    result["data"]["input_sources"][0]["source_sha256"],
                    registry.handoff["source_sha256"],
                )
                self.assertRegex(
                    source_identity["execution_fingerprint"],
                    r"^[a-f0-9]{64}$",
                )
                self.assertEqual(
                    source_identity["execution_fingerprint"],
                    result["data"]["execution_fingerprint"],
                )
                self.assertEqual(outcome.telemetry, ())

    def test_empty_grouped_aggregation_is_reported_without_failure(self):
        handoff = build_grouped_analytics_handoff()
        handoff["tables"][0]["row_count"] = 0
        handoff["handoff_id"] = canonical_sha256(
            {key: value for key, value in handoff.items() if key != "handoff_id"}
        )
        registry = FakeRegistry(
            handoff,
            analysis_table=pa.table(
                {
                    "payment_status": pa.array([], type=pa.string()),
                    "price": pa.array([], type=pa.int64()),
                    "course_name": pa.array([], type=pa.string()),
                }
            ),
        )

        outcome = execute_agent_request(
            user_message="How many rows have each payment_status?",
            history=[],
            context={"dataset_id": 7, "file_id": 11, "owner_user_id": 1},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )

        self.assertEqual(outcome.status, "completed", outcome.assistant_text)
        self.assertIn("across 0 rows: no groups were present", outcome.assistant_text)

    def test_ambiguous_or_unsupported_grouped_requests_do_not_return_values(self):
        for prompt, expected_status in (
            ("How many rows have each payment_status and course_name?", "blocked"),
            ("What is the average price by course_name?", "blocked"),
        ):
            with self.subTest(prompt=prompt):
                registry = FakeRegistry(
                    build_grouped_analytics_handoff(),
                    analysis_table=pa.table(
                        {
                            "payment_status": ["captured"],
                            "price": [100],
                            "course_name": ["Python"],
                        }
                    ),
                )
                outcome = execute_agent_request(
                    user_message=prompt,
                    history=[],
                    context={"dataset_id": 7, "file_id": 11, "owner_user_id": 1},
                    settings=no_model_settings(),
                    provider=UnexpectedProvider(),
                    registry=registry,
                )
                self.assertEqual(outcome.status, expected_status)
                self.assertFalse(
                    any(
                        item["tool"] == "analyze_multiple_datasets"
                        and item["status"] == "succeeded"
                        for item in outcome.structured_results
                    )
                )
                self.assertNotIn("Python: 100", outcome.assistant_text)
                self.assertEqual(outcome.telemetry, ())

    def test_standalone_description_and_possessive_row_count_use_verified_profile(self):
        for prompt in ("Describe my dataset.", "How many rows are in my dataset?"):
            with self.subTest(prompt=prompt):
                registry = FakeRegistry(build_handoff())
                outcome = execute_agent_request(
                    user_message=prompt,
                    history=[],
                    context={"dataset_id": 7},
                    settings=no_model_settings(),
                    provider=UnexpectedProvider(),
                    registry=registry,
                )
                self.assertEqual(outcome.status, "completed")
                self.assertIn("has 3 rows", outcome.assistant_text)
                if prompt.startswith("Describe"):
                    self.assertIn("has 2 columns", outcome.assistant_text)
                self.assertEqual([call[0] for call in registry.calls], ["list_files", "get_inspection_handoff"])
                self.assertEqual(outcome.telemetry, ())

    def test_inspection_runs_typed_bounded_handoffs_and_validates_claims_without_model(self):
        registry = FakeRegistry(build_handoff())
        outcome = execute_agent_request(
            user_message="How many rows and columns are in this dataset?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )

        self.assertEqual(outcome.status, "completed")
        self.assertIn("has 3 rows", outcome.assistant_text)
        self.assertIn("has 2 columns", outcome.assistant_text)
        self.assertEqual(
            [call[0] for call in registry.calls],
            ["list_files", "get_inspection_handoff"],
        )
        trace = next(
            result["data"]
            for result in outcome.structured_results
            if result["tool"] == "orchestration_trace"
        )
        self.assertEqual(trace["outcome"], "completed")
        self.assertEqual(trace["max_steps"], 6)
        self.assertEqual(
            [stage["role"] for stage in trace["stages"] if stage["role"] != "data_intelligence"],
            [
                "planner_coordinator",
                "analytics_modelling",
                "verification",
                "insights_visualization",
            ],
        )
        self.assertTrue(all(stage["contract_version"] == 1 for stage in trace["stages"]))
        self.assertEqual(len(trace["task_id"]), 32)

    def test_given_dataset_row_count_question_does_not_infer_a_column(self):
        registry = FakeRegistry(build_handoff())
        outcome = execute_agent_request(
            user_message="How many rows and columns in the given dataset?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )

        self.assertEqual(outcome.status, "completed")
        self.assertIn("has 3 rows", outcome.assistant_text)
        self.assertIn("has 2 columns", outcome.assistant_text)
        self.assertNotIn("given", outcome.assistant_text)
        self.assertEqual(
            [call[0] for call in registry.calls],
            ["list_files", "get_inspection_handoff"],
        )

    def test_about_data_summary_uses_verified_profile_without_model(self):
        registry = FakeRegistry(build_handoff())
        outcome = execute_agent_request(
            user_message="Summarize about the data",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )

        self.assertEqual(outcome.status, "completed")
        self.assertIn("has 3 rows", outcome.assistant_text)
        self.assertIn("has 2 columns", outcome.assistant_text)
        self.assertIn("observed physical types", outcome.assistant_text)
        self.assertIn("missing values", outcome.assistant_text)
        self.assertEqual(
            [call[0] for call in registry.calls],
            ["list_files", "get_inspection_handoff"],
        )

    def test_missing_dataset_context_is_blocked_before_tool_execution(self):
        registry = FakeRegistry(build_handoff())
        outcome = execute_agent_request(
            user_message="How many rows are in this dataset?",
            history=[],
            context=None,
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )
        self.assertEqual(outcome.status, "blocked")
        self.assertEqual(outcome.error_code, "dataset_context_required")
        self.assertIn("Select a dataset", outcome.assistant_text)
        self.assertEqual(registry.calls, [])

    def test_multiple_ready_files_block_ambiguous_inspection(self):
        registry = FakeRegistry(
            build_handoff(),
            files=[
                {"id": 11, "status": "Ready"},
                {"id": 12, "status": "Ready"},
            ],
        )
        outcome = execute_agent_request(
            user_message="How many rows are in this dataset?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )
        self.assertEqual(outcome.status, "blocked")
        self.assertEqual(outcome.error_code, "file_selection_required")
        self.assertEqual([call[0] for call in registry.calls], ["list_files"])

    def test_read_only_tool_retries_once_then_completes(self):
        registry = FakeRegistry(build_handoff(), fail_first="list_files")
        outcome = execute_agent_request(
            user_message="How many rows are in this dataset?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(
            [call[0] for call in registry.calls],
            ["list_files", "list_files", "get_inspection_handoff"],
        )
        trace = next(
            result["data"]
            for result in outcome.structured_results
            if result["tool"] == "orchestration_trace"
        )
        self.assertEqual(trace["stages"][1]["retry_count"], 1)

    def test_unregistered_analytics_returns_explicit_unsupported_status(self):
        registry = FakeRegistry(build_handoff())
        outcome = execute_agent_request(
            user_message="What is the total sales amount?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )
        self.assertEqual(outcome.status, "blocked")
        self.assertEqual(outcome.error_code, "single_source_clarification_required")
        self.assertIn("unambiguous column", outcome.assistant_text)
        self.assertEqual([call[0] for call in registry.calls], ["list_files", "get_inspection_handoff"])

    def test_unknown_column_is_reported_from_the_inspected_schema(self):
        registry = FakeRegistry(build_handoff())
        outcome = execute_agent_request(
            user_message="How many missing values are in the made_up_field column?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )
        self.assertEqual(outcome.status, "unsupported")
        self.assertEqual(outcome.error_code, "unknown_column")
        self.assertIn("made_up_field", outcome.assistant_text)
        self.assertIn("account_id, balance", outcome.assistant_text)

    def test_specific_column_request_only_reports_that_column(self):
        registry = FakeRegistry(build_handoff())
        outcome = execute_agent_request(
            user_message="How many missing values are in the balance column?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )
        self.assertEqual(outcome.status, "completed")
        self.assertIn("Column balance", outcome.assistant_text)
        self.assertIn("has 1 missing values", outcome.assistant_text)
        self.assertNotIn("account_id", outcome.assistant_text)

    def test_duplicate_count_is_reported_but_semantic_invalid_values_are_unsupported(self):
        registry = FakeRegistry(build_handoff())
        outcome = execute_agent_request(
            user_message="Which columns contain duplicate or invalid values?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )
        self.assertEqual(outcome.status, "partial")
        self.assertIn("has 1 exact duplicate rows", outcome.assistant_text)
        self.assertIn("invalid-value detection is not supported", outcome.assistant_text)

    def test_tampered_handoff_cannot_produce_a_successful_claim(self):
        handoff = deepcopy(build_handoff())
        handoff["tables"][0]["row_count"] = 999
        registry = FakeRegistry(handoff)
        outcome = execute_agent_request(
            user_message="How many rows are in this dataset?",
            history=[],
            context={"dataset_id": 7},
            settings=no_model_settings(),
            provider=UnexpectedProvider(),
            registry=registry,
        )
        self.assertEqual(outcome.status, "partial")
        self.assertEqual(outcome.error_code, "inspection_handoff_identity_invalid")
        self.assertNotIn("999", outcome.assistant_text)


if __name__ == "__main__":
    unittest.main()
