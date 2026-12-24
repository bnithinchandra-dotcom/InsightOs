from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from app.agent.config import (
    AgentSettings,
    EverydayChatSettings,
    get_everyday_chat_settings,
)
from app.agent.contracts import (
    AgentOutcome,
    ModelRequest,
    ProviderError,
    ProviderMessage,
    UsageMetadata,
)
from app.agent.model_router import AgentModelRouter
from app.agent.providers import EverydayChatProvider, ModelProvider
from app.agent.runtime import _bounded_history
from app.agent.dataset_measurements import DATA_QUESTION


_DATA_ACTION = re.compile(
    r"\b(?:analy[sz]e|calculate|compute|find|detect|generate|build|create|"
    r"make|run|execute|perform|inspect|profile|summari[sz]e|interpret|explain|"
    r"compare|forecast|visuali[sz]e|plot|chart|check|clean|normalize|remove|drop|fill|impute|trim)\b",
    re.IGNORECASE,
)
_DATA_SCOPE = re.compile(
    r"\b(?:dataset|data file|selected file|missing values?|null values?|"
    r"correlations?|anomal(?:y|ies)|dashboard|eda|exploratory data analysis|"
    r"analysis results?|quality report|forecast|duplicate rows?|visuali[sz]ation|chart)\b",
    re.IGNORECASE,
)
_AMBIGUOUS_DATA_ACTION = re.compile(
    r"\b(?:analy[sz]e|calculate|compute|find|detect|inspect|profile|"
    r"visuali[sz]e|plot|chart|clean|normalize|summari[sz]e|forecast)\s+(?:this|that|it|these|those|my)\b",
    re.IGNORECASE,
)
_DATASET_QUESTION = re.compile(
    r"\b(?:what\s+patterns|which\s+columns|outliers?|what\s+is\s+driving|"
    r"what\s+questions\s+can\s+I\s+answer|(?:explain|describe)\s+(?:each|every)\s+column|"
    r"analy[sz]e\s+trends|clean\s+it|normalize\s+it)\b",
    re.IGNORECASE,
)
_DATASET_SUMMARY_ACTION = re.compile(
    r"\b(?:summari[sz]e|overview|key\s+points?|bullet\s+points?|highlights?|takeaways?)\b",
    re.IGNORECASE,
)
_SHORT_CONFIRMATION = re.compile(
    r"^\s*(?:yes|yeah|yep|yup|sure|ok(?:ay)?|go\s+ahead|please(?:\s+do)?|"
    r"do\s+it|continue|proceed|confirm)"
    r"(?:\s*,?\s+(?:please|do\s+it|go\s+ahead|continue|proceed|"
    r"summari[sz]e|analy[sz]e|profile|inspect|check|run)"
    r"(?:\s+(?:it|this|that|the\s+dataset|the\s+data|the\s+file))?)?\s*[.!?]*\s*$",
    re.IGNORECASE,
)
_PROGRAMMING_SCOPE = re.compile(
    r"\b(?:program(?:ming)?|code|coding|python|javascript|typescript|"
    r"java|c\+\+|rust|sql|function|algorithm|debug|compiler|api|"
    r"data structure|computer science|cse|matplotlib|seaborn|plotly|"
    r"react|frontend|html|css)\b",
    re.IGNORECASE,
)
_EXPLICIT_DATA_TASK = re.compile(
    r"\b(?:dataset|data file|selected file|missing values?|null values?|"
    r"correlations?|anomal(?:y|ies)|dashboard|eda|exploratory data analysis|"
    r"analysis results?|quality report|forecast)\b",
    re.IGNORECASE,
)
_RESULT_FOLLOWUP = re.compile(
    r"\b(?:this|that|these|those|it|them|above|previous)\b.{0,80}"
    r"\b(?:result|analysis|chart|finding|output|number|trend|recommendation)s?\b"
    r"|\b(?:result|analysis|chart|finding|output|number|trend|recommendation)s?\b"
    r".{0,80}\b(?:this|that|these|those|it|them|above|previous)\b",
    re.IGNORECASE,
)
_SYSTEM_PROMPT = (
    "You are InsightOS's everyday chat assistant. Help with general conversation, "
    "knowledge, programming, computer science, study, and application questions. "
    "Do not claim to have analyzed, changed, or generated user data or completed "
    "an application operation. No data tools are available in this chat."
)


def _has_recent_data_workflow(history: list[dict[str, Any]]) -> bool:
    for item in reversed(history[-6:]):
        if item.get("role") != "assistant":
            continue
        meta = item.get("metadata")
        if not isinstance(meta, dict):
            continue
        orch = meta.get("request_orchestration")
        if isinstance(orch, dict) and (
            orch.get("route") in {"data_intelligence", "cleaning", "dashboard"}
            or orch.get("stage") == "waiting_for_clarification"
        ):
            return True
        structured = meta.get("structured_results")
        if isinstance(structured, list) and any(
            isinstance(entry, dict) and entry.get("type") == "pending_clarification"
            for entry in structured
        ):
            return True
        if meta.get("tool_activities"):
            return True
    return False


def is_everyday_chat_request(
    content: str,
    history: list[dict[str, Any]],
    *,
    pending_clarification: dict[str, Any] | None = None,
    dashboard_context: str | None = None,
    dataset_id: int | None = None,
) -> bool:
    if pending_clarification is not None or dashboard_context is not None:
        return False
    if re.fullmatch(r"confirm cleaning plan\s+\d+\s+[a-f0-9]{64}[.!?]?", content.strip(), re.IGNORECASE):
        return False
    is_programming = bool(_PROGRAMMING_SCOPE.search(content))
    if DATA_QUESTION.search(content) and (dataset_id is not None or _DATA_SCOPE.search(content)):
        return False
    if dataset_id is not None and not is_programming:
        if _DATASET_QUESTION.search(content) or _DATASET_SUMMARY_ACTION.search(content):
            return False
    if _has_recent_data_workflow(history) and _SHORT_CONFIRMATION.match(content):
        return False
    has_data_evidence = any(
        item.get("role") == "assistant"
        and isinstance(item.get("metadata"), dict)
        and (
            bool(item["metadata"].get("structured_results"))
            or bool(item["metadata"].get("tool_activities"))
        )
        for item in history
    )
    if has_data_evidence and _RESULT_FOLLOWUP.search(content):
        return False
    if _DATA_ACTION.search(content) and _DATA_SCOPE.search(content):
        if not (
            _PROGRAMMING_SCOPE.search(content)
            and not _EXPLICIT_DATA_TASK.search(content)
        ):
            return False
    if _AMBIGUOUS_DATA_ACTION.search(content) and not _PROGRAMMING_SCOPE.search(content):
        return False
    return True


def _provider_settings(settings: EverydayChatSettings) -> AgentSettings:
    return AgentSettings(
        provider="ollama",
        base_url=settings.base_url,
        model=settings.model,
        api_key=None,
        timeout_seconds=settings.timeout_seconds,
        max_output_tokens=settings.max_output_tokens,
        max_model_turns=1,
        max_tool_calls=1,
        max_history_messages=12,
        ollama_keep_alive_seconds=settings.keep_alive_seconds,
        num_ctx=settings.context_tokens,
        reasoning_enabled=False,
    )


def execute_everyday_chat(
    *,
    user_message: str,
    history: list[dict[str, Any]],
    workflow_id: str,
    account_owner_id: int,
    everyday_settings: EverydayChatSettings | None = None,
    provider: ModelProvider | None = None,
) -> AgentOutcome:
    try:
        chat_settings = everyday_settings or get_everyday_chat_settings()
        if not chat_settings.enabled:
            raise ProviderError(
                "everyday_chat_disabled",
                "Everyday chat is disabled. Enable EVERYDAY_CHAT_ENABLED to use this model.",
            )
        agent_settings = _provider_settings(chat_settings)
        model_provider = provider or EverydayChatProvider(agent_settings)
        router = AgentModelRouter(
            settings=agent_settings,
            provider=model_provider,
            model_overrides={"everyday_chat": chat_settings.model},
            manage_model_lifecycle=True,
            account_owner_id=account_owner_id,
        )
        bounded_history, context_truncated = _bounded_history(
            history,
            agent_settings,
            max_messages=12,
        )
        request = ModelRequest(
            model=chat_settings.model,
            messages=(
                ProviderMessage(role="system", content=_SYSTEM_PROMPT),
                *bounded_history,
                ProviderMessage(role="user", content=user_message),
            ),
            tools=(),
            max_output_tokens=chat_settings.max_output_tokens,
            task_category="conversation",
            workflow_id=workflow_id,
            context_truncated=context_truncated,
            is_final=True,
            context_token_limit=chat_settings.context_tokens,
        )
        completion = router.complete("everyday_chat", request)
        response = completion.response
        if (
            response.message.tool_calls
            or not response.message.content.strip()
            or response.finish_reason.lower() in {"length", "max_tokens"}
        ):
            repair_request = replace(
                request,
                messages=(
                    *request.messages,
                    response.message,
                    ProviderMessage(
                        role="user",
                        content=(
                            "The previous response was incomplete or invalid. "
                            "Answer normally in one concise, complete response. "
                            "Do not claim tool execution or repeat the invalid response."
                        ),
                    ),
                ),
            )
            completion = router.complete("everyday_chat", repair_request)
            response = completion.response
        if response.message.tool_calls or not response.message.content.strip():
            raise ProviderError(
                "provider_response_invalid",
                "The everyday chat model returned an invalid response.",
            )
        status = (
            "partial"
            if response.finish_reason.lower() in {"length", "max_tokens"}
            else "completed"
        )
        return AgentOutcome(
            status=status,
            assistant_text=response.message.content.strip(),
            activities=(),
            structured_results=(),
            warnings=(),
            usage=response.usage,
            error_code=None,
            telemetry=(response.telemetry,) if response.telemetry is not None else (),
        )
    except ProviderError as error:
        return AgentOutcome(
            status="provider_unavailable",
            assistant_text=error.message,
            activities=(),
            structured_results=(),
            warnings=(error.message,),
            usage=UsageMetadata(),
            error_code=error.code,
        )
