from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agent import account_budget
from app.agent.contracts import ProviderError, UsageMetadata
from app.models.user import User


def test_account_model_usage_accumulates_and_resets_after_cooldown(monkeypatch):
    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    sessions = sessionmaker(engine)
    monkeypatch.setattr(account_budget, "SessionLocal", sessions)
    now = datetime(2026, 12, 6, 9)
    monkeypatch.setattr(account_budget, "_now", lambda: now)
    with sessions.begin() as session:
        session.add_all([User(id=1, email="first@example.invalid"), User(id=2, email="second@example.invalid")])
    with account_budget.account_generation(1) as charge:
        charge(UsageMetadata(input_tokens=14_000, output_tokens=6_000))
    with account_budget.account_generation(1) as charge:
        charge(UsageMetadata(input_tokens=4_000, output_tokens=1_100))

    now += timedelta(hours=4, minutes=59)
    with pytest.raises(ProviderError, match="one minute") as denied:
        with account_budget.account_generation(1):
            pytest.fail("Cooldown allowed generation")
    assert denied.value.code == "account_model_cooldown"
    with account_budget.account_generation(2) as charge:
        charge(UsageMetadata(input_tokens=200, output_tokens=50))
    now += timedelta(minutes=1)
    with account_budget.account_generation(1) as charge:
        charge(UsageMetadata(input_tokens=100), unmetered_output=500)
    with sessions() as session:
        assert session.get(User, 1).model_tokens_used == 600
        assert session.get(User, 1).model_cooldown_until is None
        assert session.get(User, 2).model_tokens_used == 250


def test_missing_output_usage_consumes_remaining_allowance(monkeypatch):
    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    sessions = sessionmaker(engine)
    monkeypatch.setattr(account_budget, "SessionLocal", sessions)
    monkeypatch.setattr(account_budget, "_now", lambda: datetime(2026, 12, 6, 9))
    with sessions.begin() as session:
        session.add(User(id=1, email="missing@example.invalid"))

    with account_budget.account_generation(1) as charge:
        charge(UsageMetadata(input_tokens=100, output_tokens=None))

    with sessions() as session:
        assert session.get(User, 1).model_tokens_used == 24_000
        assert session.get(User, 1).model_cooldown_until is not None
