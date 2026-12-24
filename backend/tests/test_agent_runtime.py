import json
import os
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx2

from app.agent.config import AgentSettings, get_agent_settings, resolve_task_budget
from app.agent.contracts import (
    ModelIdentity,
    ModelRequest,
    ModelResponse,
    ProviderCapabilities,
    ProviderHealth,
    ProviderError,
    ProviderMessage,
    ToolCall,
    ToolResult,
    UsageMetadata,
)
from app.agent.model_router import AgentModelRouter
from app.agent.providers import OllamaProvider, create_provider
from app.agent.runtime import (
    SYSTEM_INSTRUCTIONS,
    _bounded_history,
    _orchestrator_system_instructions,
    execute_agent_request,
    public_outcome_metadata,
    resume_interrupted_specialist_graph,
)
from app.agent.tools import StrictArguments, ToolDefinition, ToolRegistry


def settings(provider="ollama", model="qwen3:8b", api_key=None):
    return AgentSettings(
        provider=provider,
        base_url="http://provider.invalid",
        model=model,
        api_key=api_key,
        timeout_seconds=1,
        max_output_tokens=64,
        max_model_turns=3,
        max_tool_calls=2,
        max_history_messages=4,
    )


class FakeHttpResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.is_success = 200 <= status_code < 300
        self.body = (
            payload
            if isinstance(payload, bytes)
            else json.dumps(payload).encode("utf-8")
        )

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def iter_bytes(self):
        yield self.body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def aiter_bytes(self):
        for chunk in self.iter_bytes():
            yield chunk


class FakeHttpClient:
    def __init__(self, response, **_kwargs):
        self.response = response
        self.request = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def stream(self, method, url, json=None, headers=None):
        self.request = (method, url, json, headers)
        return self.response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


class EmptyArguments(StrictArguments):
    pass


class SequenceProvider:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def complete(self, request):
        self.requests.append(request)
        return next(self.responses)


class AgentProviderTests(unittest.TestCase):
    def test_short_plain_chat_bounds_context_without_discarding_history(self):
        for previous, prompt, expected_context in (
            ("", "Explain the difference in one sentence.", 8_192),
            ("A previous short answer.", "Explain the difference in one sentence.", 8_192),
            ("x" * 7_000, "Explain the difference in one sentence.", 32_768),
            ("A previous short answer.", "Compare the approaches.", 49_152),
        ):
            with self.subTest(context_limit=expected_context):
                reply = {"decision": "answer", "response": "The approaches have different trade-offs."}
                if previous:
                    reply.update(intent="Compare the approaches", plan=[], tool_calls=[],
                                 handoff_request=None, clarification_questions=[])
                provider = SequenceProvider([ModelResponse(
                    ProviderMessage(role="assistant", content=json.dumps(reply)),
                    finish_reason="stop",
                )])
                outcome = execute_agent_request(
                    user_message=prompt,
                    history=[{"role": "assistant", "content": previous}] if previous else [],
                    context={"orchestration_contract_version": 1},
                    settings=settings(),
                    provider=provider,
                )
                self.assertEqual(outcome.status, "completed")
                self.assertEqual(len(provider.requests), 1)
                request = provider.requests[0]
                self.assertEqual(request.context_token_limit, expected_context)
                if previous:
                    self.assertEqual(request.messages[-2].content, previous)
                    self.assertIn("intent", request.response_format["properties"])
                else:
                    self.assertEqual(set(request.response_format["properties"]),
                                     {"decision", "response", "clarification_questions"})
                self.assertEqual(request.tools, ())

    def test_plain_chat_still_rejects_unverified_execution_claims(self):
        def reply(text):
            return ModelResponse(ProviderMessage(role="assistant", content=json.dumps({
                "decision": "answer", "response": text,
            })), finish_reason="stop")

        provider = SequenceProvider([
            reply("I ran the analysis and verified 100 rows in your dataset."),
            reply("I can explain how to check the number of rows."),
        ])
        outcome = execute_agent_request(
            user_message="Explain an example.",
            history=[],
            context={"orchestration_contract_version": 1},
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(outcome.assistant_text, "I can explain how to check the number of rows.")

    def test_invalid_reasoning_configuration_is_rejected(self):
        with patch.dict(
            os.environ,
            {"INSIGHTOS_OLLAMA_THINK": "sometimes"},
            clear=True,
        ):
            with self.assertRaises(ProviderError) as raised:
                get_agent_settings()
        self.assertEqual(raised.exception.code, "provider_configuration_invalid")

    def test_removed_openai_compatible_provider_is_rejected(self):
        with patch.dict(
            os.environ,
            {"INSIGHTOS_LLM_PROVIDER": "openai_compatible"},
            clear=True,
        ):
            with self.assertRaises(ProviderError) as raised:
                get_agent_settings()
        self.assertEqual(raised.exception.code, "provider_configuration_invalid")

    def test_explicit_qwen_configuration_selects_ollama_without_an_api_key(self):
        with patch.dict(
            os.environ,
            {
                "INSIGHTOS_LLM_PROVIDER": "ollama",
                "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
                "OLLAMA_MODEL": "qwen3:4b-instruct",
            },
            clear=True,
        ):
            selected = get_agent_settings()

        self.assertEqual(selected.provider, "ollama")
        self.assertEqual(selected.model, "qwen3:4b-instruct")
        self.assertIsNone(selected.api_key)
        self.assertIsInstance(create_provider(selected), OllamaProvider)

    def test_system_instructions_define_finance_and_execution_evidence_rules(self):
        self.assertIn("Answer general questions and standalone arithmetic directly", SYSTEM_INSTRUCTIONS)
        self.assertIn("profit equals revenue minus expenses, not an outflow", SYSTEM_INSTRUCTIONS)
        self.assertIn("If revenue is missing or zero", SYSTEM_INSTRUCTIONS)
        self.assertIn("Check date parsing and numeric values", SYSTEM_INSTRUCTIONS)
        self.assertIn("Group valid records by calendar month", SYSTEM_INSTRUCTIONS)
        self.assertIn("Zero revenue makes margin mathematically undefined", SYSTEM_INSTRUCTIONS)
        self.assertIn("Flag negative revenue for validation or business-policy review", SYSTEM_INSTRUCTIONS)
        self.assertIn("do not automatically classify it as invalid or exclude it without that policy", SYSTEM_INSTRUCTIONS)
        self.assertIn("defer its treatment until the applicable policy is known", SYSTEM_INSTRUCTIONS)
        self.assertIn("Do not claim division by a negative number is mathematically undefined", SYSTEM_INSTRUCTIONS)
        self.assertIn("actual columns cannot be confirmed", SYSTEM_INSTRUCTIONS)
        self.assertIn("customer count, churn count, and time period separately", SYSTEM_INSTRUCTIONS)
        self.assertIn("ask a concise clarification", SYSTEM_INSTRUCTIONS)
        self.assertIn("only when the corresponding tool result is present", SYSTEM_INSTRUCTIONS)

    def test_orchestrator_uses_versioned_model_specific_bi_guidance(self):
        instructions = _orchestrator_system_instructions("qwen3:8b")
        self.assertIn("Prefer persisted verified outputs", instructions)
        self.assertIn("Senior analyst: separate evidence", instructions)
        self.assertIn("only the approved deterministic InsightOS tools", instructions)

    def test_default_registry_only_advertises_read_only_tools(self):
        registry = ToolRegistry()
        names = {
            tool["function"]["name"]
            for tool in registry.provider_schemas()
        }
        self.assertEqual(
            names,
            {
                "list_projects",
                "list_datasets",
                "list_files",
                "get_profile",
                "get_quality_report",
                "get_inspection_handoff",
                "get_eda_result",
                "list_eda_results",
                "list_schema_analyses",
                "get_schema_analysis",
            },
        )
        analytics_names = {
            tool["function"]["name"]
            for tool in registry.provider_schemas(
                context={
                    "dataset_id": 1,
                    "user_message": "Recommend join keys across my datasets.",
                }
            )
        }
        self.assertIn("recommend_multi_dataset_joins", analytics_names)
        self.assertIn("analyze_multiple_datasets", analytics_names)
        self.assertIn("generate_evidence_report", analytics_names)
        self.assertIn("generate_eda_evidence_report", analytics_names)
        for name in ("run_eda", "analyze_schema"):
            output, result, _label = registry.execute(name, {})
            self.assertEqual(result.status, "failed")
            self.assertEqual(result.error_code, "unknown_tool")
            self.assertNotIn('"status":"succeeded"', output)
        output, result, _label = registry.execute("run_quality_analysis", {})
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "engine_execution_not_authorized")
        self.assertNotIn('"status":"succeeded"', output)

    def test_ollama_response_and_usage_are_parsed(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Ready."},
                "done_reason": "stop",
                "prompt_eval_count": 4,
                "eval_count": 2,
            })
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            response = OllamaProvider(settings()).complete(
                ModelRequest("fixture-model", (), (), 32)
            )
        self.assertEqual(response.message.content, "Ready.")
        self.assertEqual(response.usage, UsageMetadata(4, 2))
        self.assertEqual(client.request[1], "http://provider.invalid/api/chat")
        self.assertNotIn("think", client.request[2])

    def test_ollama_records_request_telemetry(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Ready."},
                "done_reason": "stop",
                "prompt_eval_count": 5,
                "eval_count": 7,
            })
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            response = OllamaProvider(settings()).complete(
                ModelRequest("fixture-model", (), (), 32)
            )
        self.assertIsNotNone(response.telemetry)
        self.assertEqual(response.telemetry.provider, "ollama")
        self.assertEqual(response.telemetry.model, "fixture-model")
        self.assertEqual(response.telemetry.input_tokens, 5)
        self.assertEqual(response.telemetry.output_tokens, 7)
        self.assertEqual(response.telemetry.finish_reason, "stop")

    def test_ollama_missing_provider_metrics_remain_unavailable(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Ready."},
                "done_reason": "stop",
            })
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            response = OllamaProvider(settings()).complete(
                ModelRequest("fixture-model", (), (), 32)
            )
        self.assertEqual(response.usage, UsageMetadata())
        self.assertIsNone(response.telemetry.input_tokens)
        self.assertIsNone(response.telemetry.output_tokens)
        self.assertIsNone(response.telemetry.tokens_per_second)

    def test_task_budget_resolution_and_num_ctx_are_explicitly_configurable(self):
        with patch.dict(
            os.environ,
            {
                "INSIGHTOS_LLM_TASK_CATEGORY": "analytical",
                "INSIGHTOS_OLLAMA_NUM_CTX": "4096",
                "INSIGHTOS_LLM_LIVE_TEST_PROFILE": "true",
            },
            clear=True,
        ):
            profile = resolve_task_budget("analytical")
            live_profile = resolve_task_budget("analytical", allow_live_test=True)
            configured = get_agent_settings()
        self.assertEqual(profile.max_output_tokens, 4096)
        self.assertEqual(live_profile.name, "live_test")
        self.assertEqual(live_profile.max_output_tokens, 4096)
        self.assertEqual(configured.num_ctx, 4096)

    def test_ollama_context_and_reasoning_are_profile_bounded(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Reasoned."},
                "done_reason": "stop",
                "prompt_eval_count": 4,
                "eval_count": 2,
                "load_duration": 1_000_000,
                "prompt_eval_duration": 2_000_000,
                "eval_duration": 500_000_000,
            })
        )
        configured = settings()
        configured = replace(
            configured,
            max_output_tokens=16_384,
            num_ctx=65_536,
            reasoning_enabled=True,
        )
        router = AgentModelRouter(
            settings=configured,
            provider=OllamaProvider(configured),
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            completion = router.complete(
                "orchestrator",
                ModelRequest(
                    "ignored",
                    (ProviderMessage(role="user", content="complex"),),
                    (),
                    16_384,
                    task_category="complex_reasoning",
                    reasoning_enabled=True,
                    is_final=True,
                ),
            )
        self.assertIs(client.request[2]["think"], True)
        self.assertEqual(client.request[2]["options"]["num_ctx"], 49_152)
        self.assertEqual(
            completion.response.telemetry.model_load_duration_ms,
            1.0,
        )
        self.assertEqual(
            completion.response.telemetry.generation_duration_ms,
            500.0,
        )
        self.assertEqual(completion.response.telemetry.tokens_per_second, 4.0)

    def test_request_context_limit_is_forwarded_without_global_num_ctx(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Ready."},
                "done_reason": "stop",
            })
        )
        configured = settings()
        self.assertIsNone(configured.num_ctx)

        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            OllamaProvider(configured).complete(
                ModelRequest(
                    "qwen3:8b",
                    (ProviderMessage(role="user", content="bounded"),),
                    (),
                    32,
                    context_token_limit=16_384,
                )
            )

        self.assertEqual(client.request[2]["options"]["num_ctx"], 16_384)

    def test_ollama_uses_role_routed_model_for_generation(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Ready."},
                "done_reason": "stop",
            })
        )
        router = AgentModelRouter(
            settings=settings(model="qwen3:8b"),
            provider=OllamaProvider(settings(model="qwen3:8b")),
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            with patch.dict(
                os.environ,
                {"INSIGHTOS_LLM_MODEL_DATA_INTELLIGENCE": "qwen3:4b"},
            ):
                router.complete(
                    "data_intelligence",
                    ModelRequest("ignored", (), (), 32),
                )

        self.assertEqual(client.request[2]["model"], "qwen3:4b")

    def test_ollama_default_model_fallback_reaches_generation_payload(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Ready."},
                "done_reason": "stop",
            })
        )
        configured = settings(model="qwen3:8b")
        router = AgentModelRouter(
            settings=configured,
            provider=OllamaProvider(configured),
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            with patch.dict(
                os.environ,
                {"INSIGHTOS_LLM_MODEL_DATA_INTELLIGENCE": ""},
            ):
                selected = router.complete(
                    "data_intelligence",
                    ModelRequest("ignored", (), (), 32),
                )

        self.assertEqual(selected.model, "qwen3:8b")
        self.assertEqual(client.request[2]["model"], "qwen3:8b")

    def test_ollama_disables_thinking_for_qwen3_models(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "10 + 10 = 20."},
                "done_reason": "stop",
            })
        )
        qwen_settings = settings(model="qwen3:0.6b")
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            OllamaProvider(qwen_settings).complete(
                ModelRequest("qwen3:0.6b", (), (), 32)
            )

        self.assertIs(client.request[2]["think"], False)

    def test_ollama_empty_and_thinking_only_responses_are_rejected(self):
        responses = (
            {"message": {"role": "assistant", "content": ""}},
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "thinking": "private reasoning",
                },
            },
        )
        for payload in responses:
            with self.subTest(has_thinking="thinking" in payload["message"]):
                client = FakeHttpClient(FakeHttpResponse(payload))
                with patch(
                    "app.agent.providers.httpx2.AsyncClient",
                    return_value=client,
                ), self.assertRaises(ProviderError) as raised:
                    OllamaProvider(settings()).complete(
                        ModelRequest("fixture-model", (), (), 32)
                    )
                self.assertEqual(
                    raised.exception.code,
                    "provider_response_invalid",
                )
                self.assertNotIn("private reasoning", raised.exception.message)

    def test_ollama_thinking_is_preserved_separately_from_user_facing_text(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {
                    "role": "assistant",
                    "content": "20",
                    "thinking": "private reasoning",
                },
                "done_reason": "stop",
            })
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            response = OllamaProvider(settings()).complete(
                ModelRequest("fixture-model", (), (), 32)
            )

        self.assertEqual(response.message.content, "20")
        self.assertEqual(response.message.thinking, "private reasoning")

    def test_ollama_generation_errors_and_missing_models_have_distinct_codes(self):
        failures = (
            (
                FakeHttpResponse({"error": "private model loading detail"}),
                "provider_inference_failed",
            ),
            (
                FakeHttpResponse(b'{"error":"private not found"}', status_code=404),
                "provider_model_unavailable",
            ),
            (
                FakeHttpResponse(b'{"error":"private memory detail"}', status_code=500),
                "provider_inference_failed",
            ),
        )
        for response, expected_code in failures:
            with self.subTest(expected_code=expected_code):
                client = FakeHttpClient(response)
                with patch(
                    "app.agent.providers.httpx2.AsyncClient",
                    return_value=client,
                ), self.assertRaises(ProviderError) as raised:
                    OllamaProvider(settings()).complete(
                        ModelRequest("fixture-model", (), (), 32)
                    )
                self.assertEqual(raised.exception.code, expected_code)
                self.assertNotIn("private", raised.exception.message)

    def test_ollama_tool_call_is_parsed(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{
                        "function": {
                            "name": "list_projects",
                            "arguments": {},
                        },
                    }],
                },
                "done_reason": "tool_calls",
            })
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            response = OllamaProvider(settings()).complete(
                ModelRequest(
                    "fixture-model",
                    (),
                    ({"type": "function", "function": {"name": "list_projects"}},),
                    32,
                )
            )
        self.assertEqual(response.message.tool_calls[0].name, "list_projects")
        self.assertEqual(response.finish_reason, "tool_calls")

    def test_ollama_tool_exchange_uses_native_argument_objects(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Done."},
                "done_reason": "stop",
            })
        )
        messages = (
            ProviderMessage(
                role="assistant",
                content="",
                tool_calls=(
                    ToolCall("call-1", "list_projects", {"limit": 5}),
                ),
            ),
            ProviderMessage(
                role="tool",
                content='{"status":"succeeded"}',
                tool_call_id="call-1",
                name="list_projects",
            ),
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            OllamaProvider(settings()).complete(
                ModelRequest("fixture-model", messages, (), 32)
            )

        self.assertEqual(
            client.request[2]["messages"],
            [
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{
                        "function": {
                            "name": "list_projects",
                            "arguments": {"limit": 5},
                        },
                    }],
                },
                {"role": "tool", "content": '{"status":"succeeded"}'},
            ],
        )

    def test_ollama_json_mode_is_forwarded_to_provider(self):
        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": '{"ok":true}'},
                "done_reason": "stop",
            })
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            OllamaProvider(settings()).complete(
                ModelRequest(
                    "fixture-model",
                    (),
                    (),
                    32,
                    response_format="json",
                )
            )
        self.assertEqual(client.request[2]["format"], "json")

    def test_ollama_generation_uses_task_timeout(self):
        import asyncio

        client = FakeHttpClient(
            FakeHttpResponse({
                "message": {"role": "assistant", "content": "Ready."},
                "done_reason": "stop",
            })
        )
        with patch(
            "app.agent.providers.httpx2.AsyncClient",
            return_value=client,
        ), patch("app.agent.providers.asyncio.timeout", wraps=asyncio.timeout) as deadline:
            OllamaProvider(settings()).complete(
                ModelRequest(
                    "fixture-model",
                    (),
                    (),
                    32,
                    timeout_seconds=7.0,
                )
            )
        self.assertGreater(deadline.call_args.args[0], 6.5)
        self.assertLessEqual(deadline.call_args.args[0], 7.0)

    def test_ollama_health_requires_configured_model_in_runtime_model_list(self):
        available_client = FakeHttpClient(
            FakeHttpResponse({
                "models": [{
                    "name": "qwen3:8b",
                    "digest": "fixture-digest",
                }],
            })
        )
        version_client = FakeHttpClient(
            FakeHttpResponse({"version": "0.13.0"})
        )
        with patch(
            "app.agent.providers.httpx2.AsyncClient",
            side_effect=[available_client, version_client],
        ):
            health = OllamaProvider(settings()).check_health()
        self.assertEqual(
            health,
            ProviderHealth(
                status="healthy",
                runtime_version="0.13.0",
                model_identity=ModelIdentity(
                    provider="ollama",
                    model="qwen3:8b",
                    digest="fixture-digest",
                ),
                capabilities=OllamaProvider.capabilities,
            ),
        )
        self.assertEqual(available_client.request[:2], ("GET", "http://provider.invalid/api/tags"))
        self.assertEqual(version_client.request[:2], ("GET", "http://provider.invalid/api/version"))

        missing_client = FakeHttpClient(FakeHttpResponse({"models": []}))
        with patch(
            "app.agent.providers.httpx2.AsyncClient",
            return_value=missing_client,
        ):
            health = OllamaProvider(settings()).check_health()
        self.assertEqual(health.status, "unavailable")

    def test_provider_rejects_unsupported_requested_capabilities(self):
        provider = OllamaProvider(settings())
        provider.capabilities = ProviderCapabilities(
            text_generation="supported",
            tool_calling="unsupported",
            structured_output="unsupported",
            streaming="unsupported",
            local_inference="supported",
        )
        with patch("app.agent.providers.httpx2.AsyncClient") as client:
            with self.assertRaises(ProviderError) as tool_error:
                provider.complete(
                    ModelRequest("fixture-model", (), ({"function": {}},), 32)
                )
            with self.assertRaises(ProviderError) as json_error:
                provider.complete(
                    ModelRequest(
                        "fixture-model",
                        (),
                        (),
                        32,
                        response_format="json",
                    )
                )
        self.assertEqual(tool_error.exception.code, "provider_capability_unsupported")
        self.assertEqual(json_error.exception.code, "provider_capability_unsupported")
        client.assert_not_called()

    def test_provider_sanitizes_timeout_and_connection_failures(self):
        failures = (
            (httpx2.TimeoutException("private timeout"), "provider_timeout"),
            (httpx2.ConnectError("private address"), "provider_unavailable"),
        )
        for exception, expected_code in failures:
            with self.subTest(expected_code=expected_code):
                with patch(
                    "app.agent.providers.httpx2.AsyncClient",
                    side_effect=exception,
                ):
                    with self.assertRaises(ProviderError) as raised:
                        OllamaProvider(settings()).complete(
                            ModelRequest("fixture-model", (), (), 32)
                        )
                self.assertEqual(raised.exception.code, expected_code)
                self.assertNotIn("private", raised.exception.message)

    def test_provider_rejects_malformed_json_responses(self):
        client = FakeHttpClient(FakeHttpResponse(b"not JSON"))
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            with self.assertRaises(ProviderError) as raised:
                OllamaProvider(settings()).complete(
                    ModelRequest("fixture-model", (), (), 32)
                )
        self.assertEqual(raised.exception.code, "provider_response_invalid")

    def test_provider_error_does_not_include_raw_payload_or_credentials(self):
        client = FakeHttpClient(
            FakeHttpResponse({"secret": "provider response"}, status_code=401)
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            with self.assertRaises(ProviderError) as raised:
                OllamaProvider(settings()).complete(
                    ModelRequest("fixture-model", (), (), 32)
                )
        self.assertEqual(raised.exception.code, "provider_authentication_failed")
        self.assertNotIn("fixture-secret", raised.exception.message)
        self.assertNotIn("provider response", raised.exception.message)

    def test_provider_rejects_oversized_response_before_parsing(self):
        client = FakeHttpClient(
            FakeHttpResponse(b" " * (1024 * 1024 + 1))
        )
        with patch("app.agent.providers.httpx2.AsyncClient", return_value=client):
            with self.assertRaises(ProviderError) as raised:
                OllamaProvider(settings()).complete(
                    ModelRequest("fixture-model", (), (), 32)
                )
        self.assertEqual(raised.exception.code, "provider_response_too_large")

    def test_runtime_returns_final_answer_without_tools(self):
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(role="assistant", content="Here is the summary."),
                finish_reason="stop",
            )
        ])
        outcome = execute_agent_request(
            user_message="Explain a short story",
            history=[],
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(outcome.assistant_text, "Here is the summary.")
        self.assertEqual(outcome.activities, ())

    def test_multi_dataset_recommendation_runs_through_workflow_scheduler(self):
        arguments = {
            "sources": [
                {"alias": "selected", "dataset_id": 1, "file_id": 11},
                {"alias": "other", "dataset_id": 2, "file_id": 22},
            ]
        }
        analysis_arguments = {
            **arguments,
            "joins": [
                {
                    "left_key": {"alias": "selected", "column": "id"},
                    "right_key": {"alias": "other", "column": "id"},
                    "join_type": "inner",
                    "allow_many_to_many": False,
                }
            ],
            "dimensions": [{"alias": "selected", "column": "id"}],
            "metrics": [{"name": "rows", "operation": "count", "column": None}],
        }
        provider = SequenceProvider(
            [
                ModelResponse(
                    ProviderMessage(
                        role="assistant",
                        content="",
                        tool_calls=(
                            ToolCall(
                                "recommendation-call",
                                "recommend_multi_dataset_joins",
                                arguments,
                            ),
                        ),
                    ),
                    finish_reason="tool_calls",
                ),
                ModelResponse(
                    ProviderMessage(
                        role="assistant",
                        content="",
                        tool_calls=(
                            ToolCall(
                                "analysis-call",
                                "analyze_multiple_datasets",
                                analysis_arguments,
                            ),
                        ),
                    ),
                    finish_reason="tool_calls",
                ),
                ModelResponse(
                    ProviderMessage(
                        role="assistant",
                        content="I found candidate keys. Review the evidence before approving a join.",
                    ),
                    finish_reason="stop",
                ),
            ]
        )
        scheduled = []

        def scheduler(name, tool_arguments, execute, **kwargs):
            scheduled.append((name, tool_arguments, kwargs))
            raw, result, label = execute()
            return raw, result, label, "workflow-task-1"

        from app.main import MultiDatasetRecommendationRequest
        from app.main import MultiDatasetAnalysisRequest

        fake_main = SimpleNamespace(
            MultiDatasetRecommendationRequest=MultiDatasetRecommendationRequest,
            MultiDatasetAnalysisRequest=MultiDatasetAnalysisRequest,
            recommend_multi_dataset_relationships=lambda request, *, owner: {
                "recommendations": [
                    {
                        "left": {"alias": "selected", "column": "id"},
                        "right": {"alias": "other", "column": "id"},
                        "confidence": 0.9,
                    }
                ]
            },
            analyze_multiple_datasets=lambda request, *, owner: {
                "input_sources": [
                    {
                        "alias": "selected",
                        "dataset_id": 1,
                        "file_id": 11,
                        "table_index": 0,
                        "source_sha256": "a" * 64,
                    },
                    {
                        "alias": "other",
                        "dataset_id": 2,
                        "file_id": 22,
                        "table_index": 0,
                        "source_sha256": "b" * 64,
                    },
                ],
                "execution_fingerprint": "c" * 64,
                "joined_row_count": 2,
                "results": [{"selected.id": 1, "rows": 1}],
            },
        )
        with patch("app.agent.tools._main", return_value=fake_main):
            outcome = execute_agent_request(
                user_message="Recommend join keys between my selected datasets.",
                history=[],
                context={"dataset_id": 1, "owner_user_id": 1},
                settings=settings(),
                provider=provider,
                workflow_scheduler=scheduler,
            )

        self.assertIn(outcome.status, {"completed", "partial"})
        self.assertEqual(
            [item[0] for item in scheduled],
            [
                "recommend_multi_dataset_joins",
                "analyze_multiple_datasets",
            ],
        )
        self.assertTrue(all(item[2]["idempotent"] for item in scheduled))
        self.assertEqual(
            [activity.status for activity in outcome.activities],
            ["succeeded", "succeeded"],
        )

    def test_evidence_report_runs_through_workflow_scheduler(self):
        report_arguments = {
            "sources": [
                {"alias": "selected", "dataset_id": 1, "file_id": 11},
                {"alias": "other", "dataset_id": 2, "file_id": 22},
            ],
            "joins": [
                {
                    "left_key": {"alias": "selected", "column": "id"},
                    "right_key": {"alias": "other", "column": "id"},
                    "join_type": "inner",
                }
            ],
            "dimensions": [{"alias": "selected", "column": "id"}],
            "metrics": [{"name": "rows", "operation": "count"}],
            "charts": [
                {
                    "title": "Rows by id",
                    "chart_type": "bar",
                    "x_field": "selected.id",
                    "y_field": "rows",
                }
            ],
        }
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(
                    role="assistant",
                    content="",
                    tool_calls=(
                        ToolCall(
                            "report-call",
                            "generate_evidence_report",
                            report_arguments,
                        ),
                    ),
                ),
                finish_reason="tool_calls",
            ),
            ModelResponse(
                ProviderMessage(role="assistant", content="The report is ready."),
                finish_reason="stop",
            ),
        ])
        scheduled = []

        def scheduler(name, tool_arguments, execute, **kwargs):
            scheduled.append((name, tool_arguments, kwargs))
            raw, result, label = execute()
            return raw, result, label, "report-task-1"

        from app.main import MultiDatasetReportRequest

        fake_main = SimpleNamespace(
            MultiDatasetReportRequest=MultiDatasetReportRequest,
            generate_analytics_report=lambda request, *, owner: {
                "findings": [{"kind": "measured_fact", "supporting_metric": {"value": 1}}],
                "charts": [{"title": "Rows by id", "data": {"labels": ["1"]}}],
                "input_sources": [
                    {
                        "alias": "selected",
                        "dataset_id": 1,
                        "file_id": 11,
                        "table_index": 0,
                        "source_sha256": "a" * 64,
                    },
                    {
                        "alias": "other",
                        "dataset_id": 2,
                        "file_id": 22,
                        "table_index": 0,
                        "source_sha256": "b" * 64,
                    },
                ],
            },
        )
        with patch("app.agent.tools._main", return_value=fake_main):
            outcome = execute_agent_request(
                user_message="Create an evidence-backed dashboard report.",
                history=[],
                context={"dataset_id": 1, "owner_user_id": 1},
                settings=settings(),
                provider=provider,
                workflow_scheduler=scheduler,
            )

        self.assertIn(outcome.status, {"completed", "partial"})
        self.assertEqual([item[0] for item in scheduled], ["generate_evidence_report"])
        self.assertTrue(scheduled[0][2]["idempotent"])
        self.assertEqual([activity.status for activity in outcome.activities], ["succeeded"])

    def test_invalid_report_join_returns_feedback_without_another_generation(self):
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(role="assistant", content="", tool_calls=(
                    ToolCall("report", "generate_evidence_report", {}),
                )),
                finish_reason="tool_calls",
            ),
        ])

        def failed_join(name, arguments, execute, **kwargs):
            return "", ToolResult(
                status="failed",
                summary="Join steps must add sources in the selected order.",
                error_code="invalid_join_order",
            ), "Report", "failed-report"

        outcome = execute_agent_request(
            user_message="Create an evidence-backed dashboard report.",
            history=[],
            context={"dataset_id": 1, "owner_user_id": 1},
            settings=settings(),
            provider=provider,
            workflow_scheduler=failed_join,
        )
        self.assertEqual(outcome.status, "blocked")
        self.assertEqual(outcome.error_code, "invalid_join_order")
        self.assertIn("matching columns", outcome.assistant_text)
        self.assertEqual(len(provider.requests), 1)

    def test_data_response_without_structured_claims_is_not_presented(self):
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(
                    role="assistant",
                    content="The dataset contains 999 rows.",
                ),
                finish_reason="stop",
            )
        ])
        outcome = execute_agent_request(
            user_message="Summarize my data",
            history=[],
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "partial")
        self.assertIn("couldn't validate", outcome.assistant_text)
        self.assertNotIn("999", outcome.assistant_text)
        self.assertEqual(
            outcome.structured_results[-1]["data"]["claims"][0]["reason_code"],
            "claim_envelope_invalid",
        )

    def test_runtime_passes_arithmetic_prompt_to_deterministic_evaluator(self):
        provider = SequenceProvider([])
        outcome = execute_agent_request(
            user_message="10+10",
            history=[],
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(outcome.assistant_text, "10 + 10 = 20")
        self.assertEqual(len(provider.requests), 0)

    def test_runtime_arithmetic_regression_terse_expression_returns_398_and_readable(self):
        provider = SequenceProvider([])
        outcome = execute_agent_request(
            user_message="301+90+07=",
            history=[],
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(outcome.assistant_text, "301 + 90 + 7 = 398")
        self.assertFalse(outcome.assistant_text.strip().startswith("{"), "User-facing answer must be readable text, not raw JSON")
        self.assertNotIn("claims", outcome.assistant_text)
        self.assertEqual(len(provider.requests), 0)

    def test_runtime_arithmetic_regression_natural_language_returns_398_and_readable(self):
        provider = SequenceProvider([])
        outcome = execute_agent_request(
            user_message="What is 301 + 90 + 7?",
            history=[],
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(outcome.assistant_text, "301 + 90 + 7 = 398")
        self.assertFalse(outcome.assistant_text.strip().startswith("{"), "User-facing answer must be readable text, not raw JSON")
        self.assertNotIn("claims", outcome.assistant_text)
        self.assertEqual(len(provider.requests), 0)

    def test_runtime_rejects_empty_responses_without_claiming_success(self):
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(
                    role="assistant",
                    content="",
                    thinking="private reasoning",
                ),
                finish_reason="stop",
            )
        ])
        outcome = execute_agent_request(
            user_message="Hello, how are you?",
            history=[],
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "failed")
        self.assertEqual(outcome.error_code, "provider_response_invalid")
        self.assertIn("returned an empty response", outcome.assistant_text)
        self.assertNotIn("private reasoning", outcome.assistant_text)
        self.assertEqual(len(provider.requests), 1)

    def test_runtime_classifies_invalid_provider_response_as_failed(self):
        class InvalidResponseProvider:
            def complete(self, _request):
                raise ProviderError(
                    "provider_response_invalid",
                    "The configured model returned an empty response.",
                )

        outcome = execute_agent_request(
            user_message="Hello, how are you?",
            history=[],
            settings=settings(),
            provider=InvalidResponseProvider(),
        )

        self.assertEqual(outcome.status, "failed")
        self.assertEqual(outcome.error_code, "provider_response_invalid")
        self.assertIn("returned an empty response", outcome.assistant_text)

    def test_runtime_continues_truncated_conversation_once(self):
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(role="assistant", content="The answer is"),
                finish_reason="length",
                usage=UsageMetadata(input_tokens=3, output_tokens=5),
            ),
            ModelResponse(
                ProviderMessage(role="assistant", content="complete."),
                finish_reason="stop",
                usage=UsageMetadata(input_tokens=7, output_tokens=2),
            ),
        ])
        outcome = execute_agent_request(
            user_message="Summarize the result",
            history=[],
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "completed")
        self.assertIsNone(outcome.error_code)
        self.assertEqual(outcome.assistant_text, "The answer is\ncomplete.")
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(outcome.usage.input_tokens, 10)
        self.assertEqual(outcome.usage.output_tokens, 7)

    def test_runtime_reports_incomplete_after_one_failed_continuation(self):
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(role="assistant", content="Partial."),
                finish_reason="length",
            ),
            ModelResponse(
                ProviderMessage(role="assistant", content="Still unfinished."),
                finish_reason="length",
            ),
        ])
        outcome = execute_agent_request(
            user_message="Summarize the result",
            history=[],
            settings=settings(),
            provider=provider,
        )
        self.assertEqual(outcome.status, "partial")
        self.assertEqual(outcome.error_code, "response_truncated")
        self.assertIn("Partial.", outcome.assistant_text)
        self.assertIn("Still unfinished.", outcome.assistant_text)
        self.assertEqual(len(provider.requests), 2)

    def test_legacy_unverified_history_is_fail_closed_at_provider_boundary(self):
        selected, truncated = _bounded_history(
            [
                {"role": "user", "content": "potentially ambiguous legacy prompt"},
                {"role": "assistant", "content": "potentially ambiguous legacy reply"},
            ],
            settings(),
            history_class="legacy_unverified",
        )
        self.assertEqual(selected, ())
        self.assertTrue(truncated)

    def test_marked_legacy_stream_test_reply_and_prompt_are_excluded_from_history(self):
        selected, truncated = _bounded_history(
            [
                {"role": "user", "content": "ordinary prompt"},
                {"role": "assistant", "content": "ordinary answer"},
                {"role": "user", "content": "legacy stream test prompt"},
                {
                    "role": "assistant",
                    "content": "legacy stream test answer",
                    "metadata": {"stream_test": True},
                },
                {"role": "user", "content": "ordinary follow-up"},
            ],
            settings(),
        )
        contents = [message.content for message in selected]
        self.assertTrue(
            "ordinary prompt" in contents or "ordinary answer" in contents,
            contents,
        )
        self.assertIn("ordinary follow-up", contents)
        self.assertNotIn("legacy stream test prompt", contents)
        self.assertNotIn("legacy stream test answer", contents)
        self.assertTrue(truncated)

    def test_history_selection_is_bounded_and_reports_truncation(self):
        selected, truncated = _bounded_history(
            [
                {"role": "user", "content": "old"},
                {"role": "assistant", "content": "middle"},
                {"role": "user", "content": "latest"},
            ],
            settings(),
            max_messages=2,
        )
        self.assertEqual([item.content for item in selected], ["middle", "latest"])
        self.assertTrue(truncated)

    def test_most_recent_history_is_never_silently_byte_truncated(self):
        with self.assertRaises(ProviderError) as raised:
            _bounded_history(
                [{"role": "user", "content": "x" * (96 * 1024 + 1)}],
                settings(),
            )
        self.assertEqual(raised.exception.code, "agent_context_too_large")

    def test_context_truncation_is_in_request_telemetry_without_prompt_content(self):
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(role="assistant", content="Safe answer."),
                finish_reason="stop",
                usage=UsageMetadata(input_tokens=14, output_tokens=3),
            )
        ])
        outcome = execute_agent_request(
            user_message="What is this?",
            history=[
                {"role": "user", "content": f"private-{index}"}
                for index in range(6)
            ],
            settings=settings(),
            provider=provider,
        )
        self.assertTrue(outcome.telemetry[0].context_truncation)
        metadata = public_outcome_metadata(outcome)
        serialized = json.dumps(metadata)
        self.assertIn('"input_tokens": 14', serialized)
        self.assertNotIn("private-", serialized)

    def _run_list_projects_tool(
        self,
        projects,
        *,
        user_message="List projects",
        context=None,
        final_text,
    ):
        executed = []

        def list_projects(_args):
            executed.append(True)
            return ToolResult(
                status="succeeded",
                summary=f"Found {len(projects)} project(s).",
                data=projects,
            )

        registry = ToolRegistry((
            ToolDefinition(
                name="list_projects",
                label="Finding projects",
                description="List projects.",
                arguments_model=EmptyArguments,
                execute=list_projects,
            ),
        ))
        provider = SequenceProvider([
            ModelResponse(
                ProviderMessage(
                    role="assistant",
                    content="",
                    tool_calls=(ToolCall("call-1", "list_projects", {}),),
                ),
                finish_reason="tool_calls",
            ),
            ModelResponse(
                ProviderMessage(role="assistant", content=final_text),
                finish_reason="stop",
            ),
        ])
        outcome = execute_agent_request(
            user_message=user_message,
            history=[],
            settings=settings(),
            provider=provider,
            registry=registry,
            context=context,
        )

        self.assertEqual(len(executed), 1)
        self.assertEqual(len(outcome.activities), 1)
        self.assertEqual(outcome.activities[0].tool_name, "list_projects")
        self.assertEqual(outcome.activities[0].status, "succeeded")
        self.assertEqual(
            outcome.structured_results[0]["data"],
            projects,
        )
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(provider.requests[1].messages[-1].role, "tool")
        return outcome, provider

    def test_runtime_finalizes_successful_project_listing_once(self):
        projects = [
            {"id": 1, "name": "Project One"},
            {"id": 2, "name": "Project Two"},
        ]
        outcome, provider = self._run_list_projects_tool(
            projects,
            final_text="The available projects are Project One and Project Two.",
        )

        self.assertEqual(outcome.status, "completed")
        self.assertEqual(
            outcome.assistant_text,
            "The available projects are Project One and Project Two.",
        )
        self.assertIsNone(provider.requests[1].response_format)
        self.assertFalse(
            any(
                result.get("tool") == "claim_validator"
                for result in outcome.structured_results
            )
        )

    def test_runtime_finalizes_empty_project_listing_truthfully(self):
        outcome, _provider = self._run_list_projects_tool(
            [],
            final_text="There are no projects available.",
        )

        self.assertEqual(outcome.status, "completed")
        self.assertEqual(
            outcome.assistant_text,
            "There are no projects available.",
        )

    def test_dataset_numerical_claim_after_read_only_tool_still_requires_evidence(self):
        outcome, provider = self._run_list_projects_tool(
            [{"id": 1, "name": "Project One"}],
            user_message="How many rows are in the selected dataset?",
            context={"dataset_id": 1},
            final_text="The selected dataset has 999 rows.",
        )

        self.assertEqual(outcome.status, "partial")
        self.assertEqual(outcome.error_code, "claim_validation_incomplete")
        self.assertIn("couldn't validate", outcome.assistant_text)
        self.assertNotIn("999", outcome.assistant_text)
        self.assertEqual(provider.requests[0].response_format, "json")
        self.assertEqual(provider.requests[1].response_format, "json")
        self.assertEqual(outcome.structured_results[-1]["tool"], "claim_validator")
        self.assertEqual(
            outcome.structured_results[-1]["data"]["claims"][0]["reason_code"],
            "claim_envelope_invalid",
        )

    def test_no_provider_returns_explicit_unavailable_outcome(self):
        outcome = execute_agent_request(
            user_message="Hello",
            history=[],
            settings=AgentSettings(
                provider="none",
                base_url=None,
                model=None,
                api_key=None,
                timeout_seconds=1,
                max_output_tokens=32,
                max_model_turns=1,
                max_tool_calls=1,
                max_history_messages=1,
            ),
        )
        self.assertEqual(outcome.status, "provider_unavailable")
        self.assertEqual(outcome.error_code, "provider_not_configured")

    def test_account_model_cooldown_is_reported_instead_of_generic_evidence_error(self):
        class CooldownContext:
            def __enter__(self):
                raise ProviderError(
                    "account_model_cooldown",
                    "Your account reached 24,000 model tokens. AI generation will be "
                    "available in about 1 minute. Data tools are still available.",
                )

            def __exit__(self, *_args):
                return False

        with patch(
            "app.agent.model_router.account_generation",
            return_value=CooldownContext(),
        ):
            outcome = execute_agent_request(
                user_message="What conclusion can you draw from this dataset?",
                history=[],
                context={"dataset_id": 7},
                account_owner_id=1,
                settings=settings(),
                provider=SequenceProvider([]),
            )

        self.assertEqual(outcome.status, "provider_unavailable")
        self.assertEqual(outcome.error_code, "account_model_cooldown")
        self.assertIn("24,000 model tokens", outcome.assistant_text)
        self.assertIn("Data tools are still available", outcome.assistant_text)


def test_engine_request_runs_through_specialist_graph_once():
    workflow_id = "a" * 32
    dataset_id = 17
    file_id = 23
    checkpointer = object()
    provider = SequenceProvider(
        [
            ModelResponse(
                ProviderMessage(
                    role="assistant",
                    content="",
                    tool_calls=(
                        ToolCall(
                            "engine-call",
                            "run_eda_analysis",
                            {"dataset_id": dataset_id, "file_id": file_id},
                        ),
                    ),
                ),
                finish_reason="tool_calls",
            )
        ]
    )

    class EngineRegistry:
        def provider_schemas(self, *, context=None):
            return ({"function": {"name": "run_eda_analysis"}},)

        def is_engine_operation(self, name):
            return name == "run_eda_analysis"

    graph_state = {
        "workflow_id": workflow_id,
        "execution_status": "completed",
        "source_inspection": {
            "dataset_id": dataset_id,
            "file_id": file_id,
            "source_fingerprint": "source-v1",
        },
        "data_intelligence_result": {"summary": "Selected-file evidence verified."},
        "data_intelligence_model": "data-model",
        "analytics_decision": {"summary": "The requested operation was approved."},
        "analytics_model": "analytics-model",
        "engine_task_reference": "engine:task",
        "engine_result": {
            "status": "succeeded",
            "summary": "EDA completed.",
            "data": {
                "status": "Completed",
                "result": {
                    "analysis_type": "univariate",
                    "rows_analyzed": 4,
                    "source": {
                        "dataset_id": dataset_id,
                        "file_id": file_id,
                    },
                    "analyzed_columns": ["amount"],
                },
            },
            "warnings": [],
            "references": [],
            "limitations": [],
            "error_code": None,
        },
        "presentation_result": {
            "status": "completed",
            "summary": "The analysis is ready to review.",
            "evidence_references": [],
        },
        "presentation_model": "presentation-model",
    }

    class Graph:
        def __init__(self):
            self.invocations = []

        def invoke(self, state, config):
            self.invocations.append((state, config))
            return graph_state

    graph = Graph()
    trace = {
        "tool": "orchestration_trace",
        "status": "completed",
        "summary": "The verified analytics workflow completed.",
        "data": {
            "source_identity": {
                "dataset_id": dataset_id,
                "file_id": file_id,
                "source_fingerprint": "source-v1",
            },
            "models": {},
            "stages": [],
            "execution_plan": [],
            "outcome": "completed",
        },
    }

    with patch(
        "app.agent.runtime.build_specialist_graph",
        return_value=graph,
    ) as build_graph, patch(
        "app.agent.runtime.build_engine_workflow_trace",
        return_value=(trace, True),
    ):
        outcome = execute_agent_request(
            user_message="Run EDA on the selected file.",
            history=[],
            context={
                "workflow_id": workflow_id,
                "owner_user_id": 5,
                "dataset_id": dataset_id,
            },
            settings=settings(),
            provider=provider,
            registry=EngineRegistry(),
            workflow_scheduler=lambda *_args, **_kwargs: None,
            checkpointer=checkpointer,
        )

    build_graph.assert_called_once()
    assert build_graph.call_args.kwargs["checkpointer"] is checkpointer
    assert len(graph.invocations) == 1
    graph_input, graph_config = graph.invocations[0]
    assert graph_input["workflow_id"] == workflow_id
    assert graph_input["owner_id"] == 5
    assert graph_input["source_scope"] == {
        "dataset_id": dataset_id,
        "file_id": file_id,
    }
    assert graph_config["configurable"]["thread_id"] == workflow_id
    assert outcome.status == "completed"
    assert outcome.assistant_text.endswith("The analysis is ready to review.")
    assert sum(
        result["tool"] == "agent3_insights_visualization"
        for result in outcome.structured_results
    ) == 1


def test_interrupted_specialist_graph_resumes_only_matching_owned_checkpoint():
    workflow_id = "b" * 32
    owner_user_id = 5
    dataset_id = 17
    checkpointer = object()
    snapshot = SimpleNamespace(
        values={
            "workflow_id": workflow_id,
            "owner_id": owner_user_id,
            "dataset_id": dataset_id,
            "source_scope": {"dataset_id": dataset_id, "file_id": 23},
            "arguments": {"dataset_id": dataset_id, "file_id": 23},
            "engine_task_reference": "engine:task",
            "engine_result_reference": "engine:task",
            "engine_result": {"status": "succeeded"},
        },
        next=("presentation_specialist",),
        tasks=(SimpleNamespace(interrupts=("presentation",)),),
    )

    class Graph:
        def __init__(self):
            self.invoke_calls = []

        def get_state(self, config):
            assert config["configurable"]["thread_id"] == workflow_id
            return snapshot

        def invoke(self, command, config):
            self.invoke_calls.append((command, config))
            return {"execution_status": "completed"}

    graph = Graph()
    with patch(
        "app.agent.runtime.get_agent_settings",
        return_value=settings(),
    ), patch(
        "app.agent.runtime.create_provider",
        return_value=object(),
    ), patch(
        "app.agent.runtime.AgentModelRouter",
        return_value=object(),
    ), patch(
        "app.agent.runtime.build_specialist_graph",
        return_value=graph,
    ):
        resumed = resume_interrupted_specialist_graph(
            workflow_id=workflow_id,
            owner_user_id=owner_user_id,
            dataset_id=dataset_id,
            context={},
            workflow_scheduler=lambda *_args, **_kwargs: None,
            checkpointer=checkpointer,
            completed_engine_task_references={"engine:task"},
        )

    assert resumed == {"execution_status": "completed"}
    assert len(graph.invoke_calls) == 1
    command, config = graph.invoke_calls[0]
    assert command.resume == "continue"
    assert config["configurable"]["thread_id"] == workflow_id


def test_interrupted_specialist_graph_rejects_checkpoint_owner_mismatch():
    workflow_id = "c" * 32
    snapshot = SimpleNamespace(
        values={
            "workflow_id": workflow_id,
            "owner_id": 6,
            "dataset_id": 17,
            "source_scope": {"dataset_id": 17, "file_id": 23},
            "arguments": {"dataset_id": 17, "file_id": 23},
            "engine_task_reference": "engine:task",
            "engine_result_reference": "engine:task",
            "engine_result": {"status": "succeeded"},
        },
        next=("presentation_specialist",),
        tasks=(SimpleNamespace(interrupts=("presentation",)),),
    )
    graph = SimpleNamespace(
        get_state=lambda _config: snapshot,
        invoke=Mock(),
    )
    with patch(
        "app.agent.runtime.get_agent_settings",
        return_value=settings(),
    ), patch(
        "app.agent.runtime.create_provider",
        return_value=object(),
    ), patch(
        "app.agent.runtime.AgentModelRouter",
        return_value=object(),
    ), patch(
        "app.agent.runtime.build_specialist_graph",
        return_value=graph,
    ):
        with unittest.TestCase().assertRaises(ValueError):
            resume_interrupted_specialist_graph(
                workflow_id=workflow_id,
                owner_user_id=5,
                dataset_id=17,
                context={},
                workflow_scheduler=lambda *_args, **_kwargs: None,
                checkpointer=object(),
                completed_engine_task_references={"engine:task"},
            )
    graph.invoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
