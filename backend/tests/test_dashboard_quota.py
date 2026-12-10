from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agent import dashboard_quota
from app.agent.dashboard_quota import DashboardQuotaExceeded
from app.models.dashboard import Dashboard
from app.models.dashboard_generation import DashboardGeneration
from app.models.user import User


@pytest.fixture
def quota_store(monkeypatch):
    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    DashboardGeneration.__table__.create(engine)
    Dashboard.__table__.create(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(dashboard_quota, "SessionLocal", sessions)
    now = datetime(2026, 12, 1, 12)
    monkeypatch.setattr(dashboard_quota, "_now", lambda: now)
    with sessions.begin() as session:
        session.add_all([
            User(id=1, email="first@example.invalid"),
            User(id=2, email="second@example.invalid"),
        ])
    yield sessions, lambda: now, lambda value: _set_now(value, monkeypatch)
    engine.dispose()


def _set_now(value, monkeypatch):
    monkeypatch.setattr(dashboard_quota, "_now", lambda: value)


def _finish(sessions, owner_id, generation_id, succeeded):
    with sessions.begin() as session:
        return dashboard_quota.finish_dashboard_generation(
            session,
            owner_id,
            generation_id,
            succeeded=succeeded,
        )


def test_five_successes_are_allowed_and_sixth_is_denied(quota_store):
    sessions, _get_now, _set_time = quota_store
    for generation_id in ("1" * 32, "2" * 32, "3" * 32, "4" * 32, "5" * 32):
        dashboard_quota.reserve_dashboard_generation(1, generation_id)
        assert _finish(sessions, 1, generation_id, succeeded=True)

    quota = dashboard_quota.get_dashboard_generation_quota(1)
    assert quota == {
        "limit": 5,
        "cooldown_hours": 3,
        "used": 5,
        "reserved": 0,
        "remaining": 0,
        "next_reset_at": "2026-12-01T15:00:00+00:00",
    }
    with pytest.raises(DashboardQuotaExceeded) as denied:
        dashboard_quota.reserve_dashboard_generation(1, "6" * 32)
    assert denied.value.code == "dashboard_generation_quota_exceeded"


def test_failed_or_cancelled_generation_releases_capacity(quota_store):
    sessions, _get_now, _set_time = quota_store
    dashboard_quota.reserve_dashboard_generation(1, "a" * 32)
    assert _finish(sessions, 1, "a" * 32, succeeded=False)
    dashboard_quota.reserve_dashboard_generation(1, "b" * 32)
    assert _finish(sessions, 1, "b" * 32, succeeded=False)
    with sessions() as session:
        assert session.get(DashboardGeneration, "a" * 32) is None
        assert session.get(DashboardGeneration, "b" * 32) is None
    assert dashboard_quota.get_dashboard_generation_quota(1)["remaining"] == 5


def test_active_generation_blocks_concurrent_attempt_and_is_account_scoped(quota_store):
    sessions, _get_now, _set_time = quota_store
    dashboard_quota.reserve_dashboard_generation(1, "a" * 32)
    with pytest.raises(DashboardQuotaExceeded) as busy:
        dashboard_quota.reserve_dashboard_generation(1, "b" * 32)
    assert busy.value.code == "dashboard_generation_busy"
    other_account = dashboard_quota.reserve_dashboard_generation(2, "c" * 32)
    assert other_account["reserved"] == 1
    _finish(sessions, 1, "a" * 32, succeeded=False)
    _finish(sessions, 2, "c" * 32, succeeded=False)


def test_parallel_reservations_cannot_exceed_one_active_generation(tmp_path, monkeypatch):
    database_path = (tmp_path / "dashboard-quota.sqlite").as_posix()
    engine = create_engine(f"sqlite:///{database_path}", connect_args={"timeout": 10})
    User.__table__.create(engine)
    DashboardGeneration.__table__.create(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(dashboard_quota, "SessionLocal", sessions)
    monkeypatch.setattr(dashboard_quota, "_now", lambda: datetime(2026, 12, 1, 12))
    with sessions.begin() as session:
        session.add(User(id=1, email="parallel@example.invalid"))

    def reserve(generation_id):
        try:
            dashboard_quota.reserve_dashboard_generation(1, generation_id)
            return "reserved"
        except DashboardQuotaExceeded as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(workers.map(reserve, ("a" * 32, "b" * 32)))

    assert outcomes.count("reserved") == 1
    assert outcomes.count("dashboard_generation_busy") == 1
    assert dashboard_quota.get_dashboard_generation_quota(1)["reserved"] == 1
    engine.dispose()


def test_quota_is_rolling_and_survives_a_new_session_factory(quota_store, monkeypatch):
    sessions, get_now, set_time = quota_store
    dashboard_quota.reserve_dashboard_generation(1, "a" * 32)
    _finish(sessions, 1, "a" * 32, succeeded=True)
    engine = sessions.kw["bind"]
    monkeypatch.setattr(dashboard_quota, "SessionLocal", sessionmaker(engine))
    assert dashboard_quota.get_dashboard_generation_quota(1)["used"] == 1

    set_time(get_now() + timedelta(days=7, seconds=1))
    assert dashboard_quota.get_dashboard_generation_quota(1)["remaining"] == 5


def test_deleting_a_dashboard_does_not_restore_its_generation_quota(quota_store):
    sessions, _get_now, _set_time = quota_store
    generation_id = "d" * 32
    dashboard_quota.reserve_dashboard_generation(1, generation_id)
    assert _finish(sessions, 1, generation_id, succeeded=True)
    with sessions.begin() as session:
        session.add(Dashboard(
            id=generation_id,
            owner_user_id=1,
            title="Generated",
            description=None,
            definition={"automatic_snapshot": {}},
        ))
    with sessions.begin() as session:
        session.delete(session.get(Dashboard, generation_id))
    assert dashboard_quota.get_dashboard_generation_quota(1)["used"] == 1


def test_expired_reservation_does_not_consume_quota(quota_store):
    sessions, get_now, set_time = quota_store
    dashboard_quota.reserve_dashboard_generation(1, "a" * 32)
    set_time(get_now() + dashboard_quota.DASHBOARD_GENERATION_RESERVATION + timedelta(seconds=1))
    assert dashboard_quota.get_dashboard_generation_quota(1)["remaining"] == 5
    dashboard_quota.reserve_dashboard_generation(1, "b" * 32)
    with sessions() as session:
        assert session.get(DashboardGeneration, "a" * 32) is None
    _finish(sessions, 1, "b" * 32, succeeded=False)
