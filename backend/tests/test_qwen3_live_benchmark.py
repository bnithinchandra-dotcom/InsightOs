import json
import shutil
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch


from app.agent.contracts import ModelResponse, ProviderMessage
from app.agent.model_router import RoutedCompletion
from scripts.benchmarks import qwen3_live_benchmark
from scripts.benchmarks.qwen3_live_benchmark import (
    FIXTURE_PATH,
    MODEL_TARGETS,
    DEFAULT_MODEL_TARGET,
    _apply_quality_scores,
    _mark_truncated_result,
    _memory_pressure_is_severe,
    _new_case_result,
    _number_tokens,
    _ollama_loaded_models,
    _only_model_is_loaded,
    _parse_linux_memory,
    _performance_summary,
    _percentile,
    _valid_measurement,
    _required_free_gb,
    _role_recommendations,
    _route_completion,
    _run_handoff,
    _workloads_for_model,
    _validate_workload,
)


@contextmanager
def benchmark_temp_directory():
    # Inherit the workspace ACL on Windows instead of requesting a new
    # private ACL through tempfile's mode-0700 directory creation.
    path = Path(__file__).resolve().parents[1] / f".benchmark-test-{uuid.uuid4().hex}"
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path)


class Qwen3LiveBenchmarkTests(unittest.TestCase):
    def test_numeric_claims_are_normalized(self):
        self.assertEqual(
            _number_tokens({"text": "$12,000 and 25%"}),
            {"12000", "25"},
        )

    def test_model_memory_estimate_is_advisory_for_load_planning(self):
        model = {"size_bytes": 5 * 1024**3}
        self.assertEqual(_required_free_gb(model, already_loaded=False), 7.0)
        self.assertEqual(_required_free_gb(model, already_loaded=True), 0.5)

    def test_linux_memory_metrics_respect_container_limits(self):
        memory = _parse_linux_memory(
            "MemTotal:       1048576 kB\nMemAvailable:    786432 kB\n",
            cgroup_limit_bytes=512 * 1024**2,
            cgroup_current_bytes=256 * 1024**2,
        )
        self.assertEqual(memory["total_gb"], 0.5)
        self.assertEqual(memory["free_gb"], 0.25)
        self.assertEqual(memory["memory_load_percent"], 50.0)
        self.assertIsNone(_parse_linux_memory("MemFree: invalid kB\n"))

    def test_commit_and_pagefile_pressure_are_treated_as_severe(self):
        self.assertTrue(
            _memory_pressure_is_severe(
                {"free_gb": 2.0, "memory_load_percent": 93, "committed_gb": 35.0, "commit_limit_gb": 36.0}
            )
        )
        self.assertTrue(
            _memory_pressure_is_severe(
                {"free_gb": 2.0, "memory_load_percent": 93, "pagefile_usage_percent": 96.0}
            )
        )
        self.assertFalse(
            _memory_pressure_is_severe(
                {"free_gb": 2.0, "memory_load_percent": 93, "committed_gb": 12.0, "commit_limit_gb": 36.0}
            )
        )

    def test_telemetry_check_records_three_snapshots(self):
        snapshot = {
            "physical_memory": {"total_kb": 16384, "available_kb": 4096},
            "committed_memory": {"committed_bytes": 1, "commit_limit_bytes": 2},
            "pagefile": {"current_usage_mb": 100, "allocated_mb": 200},
            "availability": {"windows_metrics": True},
        }
        with benchmark_temp_directory() as tmpdir:
            with patch.object(qwen3_live_benchmark, "RESULTS_ROOT", Path(tmpdir)):
                with patch.object(
                    qwen3_live_benchmark,
                    "_windows_telemetry_snapshot",
                    side_effect=[snapshot, snapshot, snapshot],
                ):
                    output_dir = qwen3_live_benchmark._run_telemetry_check()
                    report = json.loads((output_dir / "telemetry_diagnostic.json").read_text(encoding="utf-8"))
                    self.assertEqual(len(report["snapshots"]), 3)
                    self.assertIn("validations", report)

    def test_benchmark_selects_exactly_one_model_by_default(self):
        self.assertEqual(DEFAULT_MODEL_TARGET, "qwen3:8b")
        self.assertEqual(
            MODEL_TARGETS,
            ("qwen3:8b", "qwen3:4b-instruct", "qwen3:4b", "qwen3:0.6b"),
        )

    def test_model_residency_check_rejects_multiple_models(self):
        self.assertTrue(_only_model_is_loaded("qwen3:8b", [{"name": "qwen3:8b"}]))
        self.assertFalse(
            _only_model_is_loaded(
                "qwen3:8b",
                [{"name": "qwen3:8b"}, {"name": "qwen3:0.6b"}],
            )
        )

    def test_baseline_and_optimized_prompts_are_comparable_on_one_model(self):
        router = Mock()
        router.complete.side_effect = lambda role, request: RoutedCompletion(
            role=role,
            model=request.model,
            response=ModelResponse(
                message=ProviderMessage(role="assistant", content='{"ok":true}'),
                finish_reason="stop",
            ),
        )
        options = {
            "model": "qwen3:8b",
            "role": "analytics_modelling",
            "category": "routing",
            "prompt": "Return a JSON object.",
        }
        _route_completion(router, **options, prompt_variant="baseline")
        _route_completion(router, **options, prompt_variant="optimized")
        baseline_request = router.complete.call_args_list[0].args[1]
        optimized_request = router.complete.call_args_list[1].args[1]
        self.assertEqual(baseline_request.model, optimized_request.model)
        self.assertEqual(baseline_request.max_output_tokens, optimized_request.max_output_tokens)
        self.assertFalse(baseline_request.reasoning_enabled)
        self.assertFalse(optimized_request.reasoning_enabled)
        self.assertNotEqual(
            baseline_request.messages[0].content,
            optimized_request.messages[0].content,
        )
        self.assertIn(
            "Approve only the exact requested",
            optimized_request.messages[0].content,
        )
        self.assertIn(
            "Senior analyst",
            optimized_request.messages[0].content,
        )

    def test_mocked_specialist_workflow_validates_under_both_prompt_variants(self):
        responses = {
            "data_intelligence": {
                "contract_version": 1,
                "status": "completed",
                "observed_fields": ["month", "revenue", "expenses"],
            },
            "analytics_modelling": {
                "contract_version": 1,
                "status": "approved",
                "summary": "Approved the requested deterministic quality operation.",
            },
            "insights_visualization": {
                "contract_version": 1,
                "status": "completed",
                "summary": "The synthetic engine result is presented with its limitation.",
            },
        }
        fixture = next(
            item
            for item in json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["workloads"]
            if item["id"] == "specialist_handoff"
        )
        prompt_contents = {}

        class ScriptedRouter:
            def __init__(self):
                self.requests = []

            def model_for(self, role):
                return "qwen3:8b"

            def complete(self, role, request):
                self.requests.append(request)
                response = ModelResponse(
                    message=ProviderMessage(
                        role="assistant",
                        content=json.dumps(responses[role]),
                    ),
                    finish_reason="stop",
                )
                return RoutedCompletion(
                    role=role,
                    model="qwen3:8b",
                    response=response,
                )

        for variant in ("baseline", "optimized"):
            router = ScriptedRouter()
            workflow, handoff = _run_handoff(
                router,
                workflow_id=uuid.uuid4().hex,
                prompt_variant=variant,
            )
            result = _validate_workload(
                fixture,
                json.dumps(workflow),
                handoff_valid=handoff["valid"],
            )
            self.assertTrue(handoff["valid"])
            self.assertFalse(handoff["engine_executed"])
            self.assertTrue(result["json_valid"])
            self.assertTrue(result["schema_valid"])
            self.assertTrue(result["hallucination_control"])
            prompt_contents[variant] = router.requests[0].messages[0].content

        self.assertNotEqual(prompt_contents["baseline"], prompt_contents["optimized"])

    def test_workloads_are_filtered_by_registered_role_eligibility(self):
        fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        eligible, skipped = _workloads_for_model(
            fixtures["workloads"],
            "qwen3:0.6b",
        )
        self.assertEqual(
            {workload["id"] for workload in eligible},
            {"business_summary", "structured_presentation"},
        )
        self.assertNotIn("specialist_handoff", {item["id"] for item in eligible})
        self.assertIn("specialist_handoff", {item["id"] for item in skipped})

    def test_memory_abort_uses_severe_pressure_not_model_estimate(self):
        self.assertFalse(
            _memory_pressure_is_severe(
                {"free_gb": 1.2, "memory_load_percent": 92}
            )
        )
        self.assertTrue(
            _memory_pressure_is_severe(
                {"free_gb": 0.4, "memory_load_percent": 96}
            )
        )
        self.assertTrue(
            _memory_pressure_is_severe(
                {"free_gb": 2.0, "memory_load_percent": 98}
            )
        )

    def test_memory_admission_requires_valid_available_ram_and_headroom(self):
        admit = qwen3_live_benchmark._memory_admission_error
        for memory in (None, {}, {"free_gb": True}, {"free_gb": float("nan")}, {"free_gb": 5.9}):
            with self.subTest(memory=memory):
                self.assertIsNotNone(admit(memory, 6.0))
        self.assertIsNotNone(admit({"free_gb": 7.0, "commit_headroom_gb": 0.5}, 6.0))
        self.assertIsNone(admit({"free_gb": 6.0}, 6.0))

    def test_memory_floor_cannot_be_lowered_or_disabled(self):
        for floor in (3.9, float("inf"), float("nan"), True):
            with self.subTest(floor=floor), self.assertRaises(ValueError):
                qwen3_live_benchmark.run_benchmark(min_free_ram_gb=floor)

    def test_invalid_measurements_are_not_used_in_summary_calculations(self):
        self.assertIsNone(_valid_measurement(True))
        self.assertIsNone(_valid_measurement(-1))
        self.assertIsNone(_valid_measurement(float("nan")))
        self.assertIsNone(_valid_measurement(float("inf")))
        self.assertEqual(_valid_measurement(0), 0)
        results = [
            {
                "model": "qwen3:8b",
                "workload": "business_summary",
                "status": "completed",
                "measurements": {
                    "request_latency_ms": 10.0,
                    "queue_wait_duration_ms": -5,
                    "retry_delay_duration_ms": float("inf"),
                    "model_calls": True,
                    "system_memory_minimum_during_gb": float("nan"),
                },
            },
            {
                "model": "qwen3:8b",
                "workload": "business_summary",
                "status": "completed",
                "measurements": {
                    "request_latency_ms": 20.0,
                    "queue_wait_duration_ms": 3.0,
                    "retry_delay_duration_ms": 0.0,
                    "model_calls": 1,
                    "system_memory_minimum_during_gb": 4.0,
                },
            },
        ]
        summary = _performance_summary(results)[0]
        self.assertEqual(summary["completed_samples"], 2)
        self.assertEqual(summary["p50_request_latency_ms"], 10.0)
        self.assertEqual(summary["mean_queue_wait_duration_ms"], 3.0)
        self.assertEqual(summary["mean_retry_delay_duration_ms"], 0.0)
        self.assertEqual(summary["model_calls"], 1)
        self.assertEqual(summary["minimum_free_ram_gb"], 4.0)

    def test_percentiles_use_nearest_rank_and_withhold_p95_without_30_samples(self):
        self.assertEqual(_percentile([4.0, 1.0, 3.0, 2.0], 0.50), 2.0)
        fewer_than_30 = [
            {
                "model": "qwen3:8b",
                "workload": "business_summary",
                "status": "completed",
                "measurements": {"request_latency_ms": float(index)},
            }
            for index in range(29)
        ]
        summary = _performance_summary(fewer_than_30)[0]
        self.assertEqual(summary["completed_samples"], 29)
        self.assertIsNone(summary["p95_request_latency_ms"])
        self.assertEqual(summary["p50_request_latency_ms"], 14.0)

    def test_p95_is_reported_after_30_completed_samples(self):
        results = [
            {
                "model": "qwen3:8b",
                "workload": "business_summary",
                "status": "completed",
                "measurements": {
                    "request_latency_ms": float(index + 1),
                    "queue_wait_duration_ms": 2.0,
                    "retry_delay_duration_ms": 0.0,
                    "model_calls": 1,
                    "system_memory_minimum_during_gb": 4.0,
                },
            }
            for index in range(30)
        ]
        summary = _performance_summary(results)[0]
        self.assertEqual(summary["completed_samples"], 30)
        self.assertEqual(summary["p95_request_latency_ms"], 29.0)
        self.assertEqual(summary["mean_queue_wait_duration_ms"], 2.0)
        self.assertEqual(summary["model_calls"], 30)

    def test_benchmark_uses_on_demand_immediate_unload_policy(self):
        memory = {"free_gb": 8.0, "memory_load_percent": 40.0}
        environment = {
            "captured_at": "2026-01-01T00:00:00+00:00",
            "git_commit_sha": None,
            "operating_system": "test",
            "processor_name": "test CPU",
            "processor": "test CPU",
            "logical_cpu_count": 8,
            "system_memory": memory,
            "ollama_version": {"stdout": "test"},
            "ollama_api_initial_state": {
                "available": True,
                "models": [{"tag": "qwen3:8b", "size_bytes": 1}],
                "loaded_models": [],
            },
            "fixtures_sha256": "test",
            "ollama_ps_initial": {"stdout": ""},
            "ollama_processes_initial": [],
        }

        def fake_run(model, workload, repetition, *args):
            result = _new_case_result(model, workload, repetition, "completed")
            result["response"] = {"ok": True}
            result["validation"] = {
                "factual_accuracy": True,
                "schema_valid": True,
                "instruction_following": True,
                "completeness": True,
                "hallucination_control": True,
            }
            result["inference_settings"] = {"timeout_seconds": 10}
            result["measurements"].update(
                {
                    "request_latency_ms": 100.0,
                    "loaded_model_state_after": [],
                    "system_memory_minimum_during_gb": 5.0,
                    "queue_wait_duration_ms": 0.0,
                    "retry_delay_duration_ms": 0.0,
                    "model_calls": 1,
                }
            )
            return result

        with benchmark_temp_directory() as tmpdir:
            with patch.object(qwen3_live_benchmark, "RESULTS_ROOT", Path(tmpdir)):
                with patch.object(
                    qwen3_live_benchmark, "capture_environment", return_value=environment
                ):
                    with patch.object(
                        qwen3_live_benchmark, "_ollama_loaded_models", return_value=[]
                    ):
                        with patch.object(
                            qwen3_live_benchmark, "_read_memory", return_value=memory
                        ):
                            with patch.object(
                                qwen3_live_benchmark,
                                "_powershell_top_processes",
                                return_value=[],
                            ):
                                with patch.object(
                                    qwen3_live_benchmark,
                                    "_powershell_ollama_processes",
                                    return_value=[],
                                ):
                                    with patch.object(
                                        qwen3_live_benchmark,
                                        "_command_output",
                                        return_value={"stdout": "", "available": True},
                                    ):
                                        with patch.object(
                                            qwen3_live_benchmark, "create_provider"
                                        ):
                                            with patch.object(
                                                qwen3_live_benchmark, "AgentModelRouter"
                                            ) as router_type:
                                                with patch.object(
                                                    qwen3_live_benchmark,
                                                    "_run_one",
                                                    side_effect=fake_run,
                                                ):
                                                    output_dir = (
                                                        qwen3_live_benchmark.run_benchmark(
                                                            repetitions=1,
                                                            screening=True,
                                                        )
                                                    )
                                                    payload = json.loads(
                                                        (
                                                            output_dir
                                                            / "benchmark_results.json"
                                                        ).read_text(encoding="utf-8")
                                                    )

        router_kwargs = router_type.call_args.kwargs
        self.assertEqual(router_kwargs["settings"].ollama_keep_alive_seconds, 300)
        self.assertTrue(router_kwargs["manage_model_lifecycle"])
        self.assertTrue(payload["model_ready_for_inference"])
        self.assertFalse(payload["selected_model_resident_before_inference"])
        self.assertEqual(payload["schema_version"], 4)

    @patch(
        "scripts.benchmarks.qwen3_live_benchmark._local_json",
        side_effect=OSError("Ollama is unavailable"),
    )
    def test_unavailable_ollama_inventory_is_not_treated_as_empty(self, local_json):
        with self.assertRaisesRegex(OSError, "Ollama is unavailable"):
            _ollama_loaded_models()
        local_json.assert_called_once_with("/api/ps")

    def test_route_answer_key_rejects_wrong_category(self):
        fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        workload = next(
            item for item in fixtures["workloads"] if item["id"] == "task_classification"
        )
        routes = [dict(item) for item in workload["expected_routes"]]
        routes[0]["task_category"] = "analytical"
        result = _validate_workload(
            workload,
            json.dumps({"routes": routes}),
        )
        self.assertTrue(result["schema_valid"])
        self.assertFalse(result["factual_accuracy"])

    def test_summary_rejects_unsupported_numeric_claim(self):
        workload = {
            "id": "business_summary",
            "required_numbers": [10000],
            "allowed_numbers": [10000],
            "required_terms": ["march"],
        }
        result = _validate_workload(
            workload,
            '{"executive_summary":"March was $10,000 and rose 40%.",'
            '"trends":["March"],"exceptions":["March"],"limitations":"No cause"}',
        )
        self.assertFalse(result["hallucination_control"])
        self.assertIn("unsupported_numeric_claim", result["errors"])

    def test_presentation_rejects_unexpected_schema_field(self):
        workload = {
            "id": "structured_presentation",
            "required_numbers": [100],
            "allowed_numbers": [100],
            "required_terms": ["revenue"],
        }
        result = _validate_workload(
            workload,
            '{"title":"Revenue","summary":"100","highlights":[],"warnings":[],"extra":true}',
        )
        self.assertFalse(result["schema_valid"])

    def test_unrun_role_recommendations_are_insufficient_evidence(self):
        recommendations = _role_recommendations([])
        self.assertTrue(recommendations)
        self.assertTrue(
            all(item["classification"] == "Insufficient evidence" for item in recommendations)
        )

    def test_consistency_requires_repeated_identical_outputs(self):
        results = [
            {
                "model": "qwen3:4b",
                "workload": "task_classification",
                "status": "completed",
                "response": {"routes": []},
                "validation": {"factual_accuracy": True},
                "measurements": {"request_latency_ms": 100, "system_memory_minimum_during_gb": 3},
                "inference_settings": {"timeout_seconds": 20},
                "error": None,
            },
            {
                "model": "qwen3:4b",
                "workload": "task_classification",
                "status": "completed",
                "response": {"routes": []},
                "validation": {"factual_accuracy": True},
                "measurements": {"request_latency_ms": 110, "system_memory_minimum_during_gb": 3},
                "inference_settings": {"timeout_seconds": 20},
                "error": None,
            },
        ]
        _apply_quality_scores(results)
        self.assertTrue(results[0]["validation"]["consistency"])
        self.assertEqual(results[0]["quality_scores"]["latency"], 1.0)
        self.assertEqual(results[0]["quality_scores"]["resource_efficiency"], 1.0)

    def test_truncated_output_cannot_be_scored_as_success(self):
        result = {
            "status": "completed",
            "validation": {
                "schema_valid": True,
                "instruction_following": True,
                "completeness": True,
                "errors": [],
            },
        }
        _mark_truncated_result(result)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error"]["code"], "response_truncated")
        self.assertFalse(result["validation"]["schema_valid"])

    def test_pre_inference_memory_abort_keeps_workload_scores_unrun(self):
        result = _new_case_result(
            "qwen3:8b",
            {"id": "business_summary"},
            1,
            "aborted_memory_pressure",
            "Severe system memory pressure during model loading.",
        )
        _apply_quality_scores([result])
        self.assertIsNone(result["quality_scores"]["resource_efficiency"])
        self.assertIsNone(result["quality_scores"]["latency"])


if __name__ == "__main__":
    unittest.main()
