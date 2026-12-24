from contextlib import nullcontext
import os
from unittest.mock import Mock, patch

import pytest
import pyarrow as pa

from app.agent.config import AgentSettings, EverydayChatSettings, get_everyday_chat_settings
from app.agent.contracts import (
    ModelResponse,
    ProviderError,
    ProviderMessage,
    UsageMetadata,
)
from app.agent.everyday_chat import (
    execute_everyday_chat,
    is_everyday_chat_request,
)
from app.agent.dataset_measurements import simple_measurements, measure


def test_attached_dataset_counts_and_quantity_do_not_reach_everyday_chat():
    question = ("For Dataset1_Cleaned.xlsx, how many rows and columns are in Sheet1? "
                "What is the total Quantity? Use verified dataset evidence and report the three numbers.")
    table = pa.table({"Quantity": [2, 4, 7], "Region": ["North", "South", "North"]})
    assert not is_everyday_chat_request(question, [], dataset_id=27)
    assert simple_measurements(question, table) == {"Rows": 3, "Columns": 2, "Total Quantity": "13"}
    assert simple_measurements("What is the average Quantity?", table.slice(0, 2)) == {"Average Quantity": "3"}
    assert measure(table, "Quantity", "sum", "Region") == {"North": 9, "South": 4}
    with pytest.raises(ValueError, match="requires a numeric column"):
        simple_measurements("What is the total Region?", table)
from app.agent.providers import EverydayChatProvider, resolve_streaming_provider


def _settings(**overrides):
    values = {
        "enabled": True,
        "provider": "ollama",
        "base_url": "http://127.0.0.1:11434",
        "model": "qwen3:1.7b",
        "timeout_seconds": 30,
        "max_output_tokens": 512,
        "context_tokens": 8192,
        "keep_alive_seconds": 180,
    }
    values.update(overrides)
    return EverydayChatSettings(**values)


@pytest.mark.parametrize(
    "prompt",
    (
        "Hello!",
        "What is the capital of Japan?",
        "How do I fix this Python function?",
        "Explain operating systems for my CSE exam.",
        "How do I use the conversation history?",
        "How do I create a chart with matplotlib?",
    ),
)
def test_everyday_intents_take_chat_route(prompt):
    assert is_everyday_chat_request(prompt, [])


@pytest.mark.parametrize("prompt", ["What patterns stand out?", "Which columns matter?", "What is driving the change?", "Are there outliers?"])
def test_scoped_dataset_questions_do_not_reach_everyday_model(prompt):
    assert not is_everyday_chat_request(prompt, [], dataset_id=1)


@pytest.mark.parametrize("prompt", [
    "Perform univariate EDA on Quantity in file 27. Report its missing-value count and descriptive statistics.",
    "Perform exploratory data analysis on this dataset.",
    "Explain every column",
    "Analyze trends",
])
def test_my_data_analysis_requests_do_not_use_toolless_chat(prompt):
    assert not is_everyday_chat_request(prompt, [], dataset_id=27)


@pytest.mark.parametrize("prompt", ["Clean it", "Normalize this", "Summarize my dataset"])
def test_ambiguous_data_operations_require_data_workflow(prompt):
    assert not is_everyday_chat_request(prompt, [])


def test_programming_question_preserves_everyday_route_with_dataset_scope():
    assert is_everyday_chat_request("Which columns can a Python dataframe contain?", [], dataset_id=1)


def test_cleaning_confirmation_cannot_be_dispatched_to_everyday_chat():
    assert not is_everyday_chat_request("Confirm cleaning plan 17 " + "a" * 64, [])


def test_programming_help_about_duplicate_removal_is_everyday_chat():
    assert is_everyday_chat_request("How do I remove duplicate rows in Python?", [], dataset_id=1)


def test_duplicate_row_operation_without_programming_scope_is_not_chat():
    assert not is_everyday_chat_request("Remove duplicate rows from this dataset", [], dataset_id=1)


def test_general_question_stays_on_everyday_route_with_dataset_and_history():
    history = [
        {"role": "user", "content": "Find missing values in the dataset.", "metadata": None},
        {"role": "assistant", "content": "There are missing values.", "metadata": None},
    ]
    assert is_everyday_chat_request(
        "Can you explain what a Python dictionary is?",
        history,
    )


@pytest.mark.parametrize(
    "prompt",
    (
        "Analyze this dataset.",
        "Find missing values.",
        "Calculate correlations.",
        "Detect anomalies in the selected file.",
        "Generate a dashboard.",
        "Explain these analysis results.",
    ),
)
def test_data_dependent_intents_remain_on_existing_analytics_route(prompt):
    assert not is_everyday_chat_request(prompt, [])


def test_result_followup_and_pending_clarification_remain_on_workflow_route():
    history = [
        {
            "role": "assistant",
            "content": "The analysis found a trend.",
            "metadata": {"structured_results": [{"tool": "run_eda_analysis"}]},
        }
    ]
    assert not is_everyday_chat_request("What does this result mean?", history)
    assert not is_everyday_chat_request(
        "What is a Python list?",
        [],
        pending_clarification={"workflow_id": "abc"},
    )


def test_everyday_chat_dispatch_is_tool_free_and_uses_dedicated_model():
    provider = Mock()
    provider.complete.return_value = ModelResponse(
        message=ProviderMessage(role="assistant", content="A Python list is ordered."),
        finish_reason="stop",
        usage=UsageMetadata(input_tokens=12, output_tokens=8),
    )

    with patch("app.agent.model_router.account_generation", return_value=nullcontext()):
        outcome = execute_everyday_chat(
            user_message="What is a Python list?",
            history=[{"role": "user", "content": "Help me study.", "metadata": None}],
            workflow_id="a" * 32,
            account_owner_id=7,
            everyday_settings=_settings(),
            provider=provider,
        )

    request = provider.complete.call_args.args[0]
    assert outcome.status == "completed"
    assert outcome.assistant_text == "A Python list is ordered."
    assert outcome.activities == ()
    assert outcome.structured_results == ()
    assert request.model == "qwen3:1.7b"
    assert request.tools == ()
    assert request.reasoning_enabled is False
    assert [message.content for message in request.messages[-2:]] == [
        "Help me study.",
        "What is a Python list?",
    ]


def test_everyday_invalid_output_gets_one_bounded_repair():
    provider = Mock()
    provider.complete.side_effect = [
        ModelResponse(
            message=ProviderMessage(role="assistant", content=""),
            finish_reason="stop",
        ),
        ModelResponse(
            message=ProviderMessage(role="assistant", content="A concise answer."),
            finish_reason="stop",
        ),
    ]

    with patch("app.agent.model_router.account_generation", return_value=nullcontext()):
        outcome = execute_everyday_chat(
            user_message="Hello!",
            history=[],
            workflow_id="c" * 32,
            account_owner_id=7,
            everyday_settings=_settings(),
            provider=provider,
        )

    assert outcome.status == "completed"
    assert outcome.assistant_text == "A concise answer."
    assert provider.complete.call_count == 2
    assert "previous response was incomplete" in provider.complete.call_args_list[1].args[0].messages[-1].content


def test_unavailable_everyday_model_returns_explicit_error_without_substitution():
    provider = Mock()
    provider.complete.side_effect = ProviderError(
        "provider_model_unavailable",
        "The configured Ollama model is unavailable.",
    )

    with patch("app.agent.model_router.account_generation", return_value=nullcontext()):
        outcome = execute_everyday_chat(
            user_message="Hello!",
            history=[],
            workflow_id="b" * 32,
            account_owner_id=7,
            everyday_settings=_settings(),
            provider=provider,
        )

    assert outcome.status == "provider_unavailable"
    assert outcome.error_code == "provider_model_unavailable"
    assert "unavailable" in outcome.assistant_text
    assert provider.complete.call_count == 1
    assert all(
        call.args[0].model == "qwen3:1.7b"
        for call in provider.complete.call_args_list
    )


@pytest.mark.parametrize("finish_reason,content", [("stop", ""), ("length", "Incomplete answer")])
def test_everyday_repair_exhaustion_never_reports_completion(finish_reason, content):
    provider = Mock()
    provider.complete.return_value = ModelResponse(
        message=ProviderMessage(role="assistant", content=content),
        finish_reason=finish_reason,
    )
    with patch("app.agent.model_router.account_generation", return_value=nullcontext()):
        outcome = execute_everyday_chat(
            user_message="Explain that again.",
            history=[{"role": "user", "content": "What is a Python list?"}],
            workflow_id="d" * 32,
            account_owner_id=7,
            everyday_settings=_settings(),
            provider=provider,
        )
    if content:
        assert outcome.status == "partial"
        assert outcome.assistant_text == content
    else:
        assert outcome.status == "provider_unavailable"
        assert outcome.error_code == "provider_response_invalid"
    assert outcome.structured_results == ()
    assert outcome.activities == ()
    assert provider.complete.call_count == 2
    for call in provider.complete.call_args_list:
        messages = [message.content for message in call.args[0].messages]
        assert "Explain that again." in messages
        assert "What is a Python list?" in messages


def test_everyday_streaming_provider_exposes_existing_ollama_streaming():
    settings = _settings()
    from app.agent.everyday_chat import _provider_settings

    provider = EverydayChatProvider(_provider_settings(settings))
    assert resolve_streaming_provider(provider) is provider


def test_everyday_settings_are_independent_and_bounded():
    with patch.dict(
        os.environ,
        {
            "EVERYDAY_CHAT_ENABLED": "true",
            "EVERYDAY_CHAT_PROVIDER": "ollama",
            "EVERYDAY_CHAT_MODEL": "qwen3:1.7b",
            "EVERYDAY_CHAT_MAX_OUTPUT_TOKENS": "768",
            "EVERYDAY_CHAT_CONTEXT_TOKENS": "6144",
            "EVERYDAY_CHAT_KEEP_ALIVE_SECONDS": "120",
            "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
        },
        clear=True,
    ):
        settings = get_everyday_chat_settings()

    assert settings.enabled is True
    assert settings.model == "qwen3:1.7b"
    assert settings.max_output_tokens == 768
    assert settings.context_tokens == 6144
    assert settings.keep_alive_seconds == 120


def test_provider_status_recognizes_isolated_everyday_ollama():
    from types import SimpleNamespace
    from app.agent import api

    base = AgentSettings(
        provider="none", base_url=None, model=None, api_key=None,
        timeout_seconds=660, max_output_tokens=1200, max_model_turns=4,
        max_tool_calls=6, max_history_messages=40,
    )
    everyday = EverydayChatSettings(
        enabled=True, provider="ollama", base_url="http://127.0.0.1:11434",
        model="qwen3:1.7b", timeout_seconds=390, max_output_tokens=768,
        context_tokens=6144, keep_alive_seconds=180,
    )
    provider = Mock()
    provider.check_health.return_value = SimpleNamespace(status="healthy")

    with patch("app.agent.api.get_agent_settings", return_value=base), patch(
        "app.agent.api.get_everyday_chat_settings", return_value=everyday
    ), patch("app.agent.api.create_provider", return_value=provider):
        status = api._provider_status()

    assert status["provider"] == "ollama"
    assert status["model"] == "qwen3:1.7b"
    assert status["configured_models"]["everyday_chat"] == "qwen3:1.7b"


def test_invalid_everyday_configuration_is_not_silently_ignored():
    with patch.dict(os.environ, {"EVERYDAY_CHAT_ENABLED": "sometimes"}, clear=True):
        with pytest.raises(ProviderError) as error:
            get_everyday_chat_settings()
    assert error.value.code == "provider_configuration_invalid"


@pytest.mark.parametrize(
    "prompt",
    (
        "summarize the sales dataset",
        "yes summarize",
        "Summarize",
        "give me key points from the data",
        "bullet points from this dataset",
        "overview",
    ),
)
def test_dataset_summary_and_followup_do_not_route_to_everyday_chat(prompt):
    assert not is_everyday_chat_request(prompt, [], dataset_id=31)


def test_confirmation_after_clarification_or_data_workflow_stays_off_everyday_chat():
    clarification_history = [
        {"role": "user", "content": "summarize the sales dataset", "metadata": None},
        {
            "role": "assistant",
            "content": "Which project does the sales dataset belong to?",
            "metadata": {
                "request_orchestration": {"route": "data_intelligence", "stage": "waiting_for_clarification"},
                "structured_results": [{"type": "pending_clarification", "status": "pending"}],
            },
        },
    ]
    failed_history = [
        {"role": "user", "content": "summarize the sales dataset", "metadata": None},
        {
            "role": "assistant",
            "content": "The workflow could not safely continue.",
            "metadata": {
                "execution_status": "failed",
                "request_orchestration": {"route": "data_intelligence", "stage": "failed"},
            },
        },
    ]
    assert not is_everyday_chat_request("yes summarize", clarification_history, dataset_id=31)
    assert not is_everyday_chat_request("yes summarize", failed_history, dataset_id=31)
    assert not is_everyday_chat_request("yes", clarification_history, dataset_id=None)
    assert not is_everyday_chat_request("go ahead", failed_history, dataset_id=31)


def test_general_sales_question_without_dataset_stays_on_everyday_chat():
    assert is_everyday_chat_request("How do businesses make sales?", [], dataset_id=None)
    assert is_everyday_chat_request("Explain sales funnel concepts.", [], dataset_id=None)
