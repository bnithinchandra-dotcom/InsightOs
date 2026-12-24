import os

from app.agent.config import get_agent_settings, get_everyday_chat_settings
from app.agent.config import _TASK_BUDGETS
from app.workflow_execution import MAX_TASK_TIMEOUT_SECONDS


def test_global_model_timeout_defaults(monkeypatch):
    monkeypatch.delenv("INSIGHTOS_LLM_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("EVERYDAY_CHAT_TIMEOUT_SECONDS", raising=False)
    assert get_agent_settings().timeout_seconds == 660
    assert get_everyday_chat_settings().timeout_seconds == 390


def test_explicit_model_timeout_values_use_hardened_maximum(monkeypatch):
    monkeypatch.setenv("INSIGHTOS_LLM_TIMEOUT_SECONDS", "1200")
    monkeypatch.setenv("EVERYDAY_CHAT_TIMEOUT_SECONDS", "1200")
    assert get_agent_settings().timeout_seconds == 1200
    assert get_everyday_chat_settings().timeout_seconds == 1200


def test_task_profiles_and_workflow_limits_add_five_minutes():
    assert _TASK_BUDGETS["lightweight"].timeout_seconds == 660
    assert _TASK_BUDGETS["routing"].timeout_seconds == 660
    assert _TASK_BUDGETS["analytical"].timeout_seconds == 1200
    assert _TASK_BUDGETS["presentation"].timeout_seconds == 660
    assert MAX_TASK_TIMEOUT_SECONDS == 600
