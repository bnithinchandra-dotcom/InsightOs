import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.dashboard_generation import DashboardGeneration
from app.models.user import User


def _positive_int(name: str, default: int, maximum: int) -> int:
    value = os.getenv(name, str(default))
    try:
        parsed = int(value)
    except ValueError:
        raise ValueError(f"{name} must be a whole number between 1 and {maximum}.") from None
    if parsed < 1 or parsed > maximum:
        raise ValueError(f"{name} must be a whole number between 1 and {maximum}.")
    return parsed


DASHBOARD_GENERATION_LIMIT = 5
DASHBOARD_GENERATION_COOLDOWN = timedelta(hours=3)
DASHBOARD_GENERATION_WINDOW = DASHBOARD_GENERATION_COOLDOWN
DASHBOARD_GENERATION_RESERVATION = timedelta(hours=1)


class DashboardQuotaExceeded(Exception):
    def __init__(self, code: str, message: str, quota: dict):
        super().__init__(message)
        self.code = code
        self.message = message
        self.quota = quota


class DashboardQuotaUnavailable(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _quota(session: Session, owner_id: int, now: datetime) -> dict:
    user = session.query(User).filter(User.id == owner_id).one_or_none()
    if user is not None and user.dashboard_cooldown_until is not None:
        if user.dashboard_cooldown_until > now:
            generated = DASHBOARD_GENERATION_LIMIT
            reset_at = user.dashboard_cooldown_until
        else:
            user.dashboard_cooldown_until = None
            generated = 0
            reset_at = None
    else:
        cutoff = now - DASHBOARD_GENERATION_WINDOW
        generated = (
            session.query(func.count(DashboardGeneration.id))
            .filter(
                DashboardGeneration.owner_user_id == owner_id,
                DashboardGeneration.status == "succeeded",
                DashboardGeneration.completed_at >= cutoff,
            )
            .scalar()
            or 0
        )
        reset_at = None
    reserved = (
        session.query(func.count(DashboardGeneration.id))
        .filter(
            DashboardGeneration.owner_user_id == owner_id,
            DashboardGeneration.status == "reserved",
            DashboardGeneration.reserved_until > now,
        )
        .scalar()
        or 0
    )
    return {
        "limit": DASHBOARD_GENERATION_LIMIT,
        "cooldown_hours": int(DASHBOARD_GENERATION_COOLDOWN.total_seconds() // 3600),
        "used": generated,
        "reserved": reserved,
        "remaining": max(0, DASHBOARD_GENERATION_LIMIT - generated - reserved),
        "next_reset_at": reset_at.replace(tzinfo=timezone.utc).isoformat() if reset_at else None,
    }


def get_dashboard_generation_quota(owner_id: int) -> dict:
    with SessionLocal() as session:
        return _quota(session, owner_id, _now())


def reserve_dashboard_generation(owner_id: int, generation_id: str) -> dict:
    now = _now()
    try:
        with SessionLocal.begin() as session:
            user = (
                session.query(User)
                .filter(User.id == owner_id)
                .with_for_update()
                .one_or_none()
            )
            if user is None or user.disabled:
                raise DashboardQuotaExceeded(
                    "authentication_required",
                    "Sign in again before generating a dashboard.",
                    {"remaining": 0, "next_reset_at": None},
                )
            if (
                user.dashboard_cooldown_until is not None
                and user.dashboard_cooldown_until <= now
            ):
                user.dashboard_cooldown_until = None
                session.query(DashboardGeneration).filter(
                    DashboardGeneration.owner_user_id == owner_id,
                    DashboardGeneration.status == "succeeded",
                    DashboardGeneration.completed_at < now - DASHBOARD_GENERATION_WINDOW,
                ).delete(synchronize_session=False)
            session.query(DashboardGeneration).filter(
                DashboardGeneration.owner_user_id == owner_id,
                DashboardGeneration.status == "reserved",
                DashboardGeneration.reserved_until <= now,
            ).delete(synchronize_session=False)
            session.query(DashboardGeneration).filter(
                DashboardGeneration.owner_user_id == owner_id,
                DashboardGeneration.status == "succeeded",
                DashboardGeneration.completed_at < now - DASHBOARD_GENERATION_WINDOW,
            ).delete(synchronize_session=False)
            quota = _quota(session, owner_id, now)
            if quota["used"] >= DASHBOARD_GENERATION_LIMIT:
                raise DashboardQuotaExceeded(
                    "dashboard_generation_quota_exceeded",
                    "You’ve used this week’s dashboard generations. You can generate another after the next reset.",
                    quota,
                )
            if quota["reserved"]:
                raise DashboardQuotaExceeded(
                    "dashboard_generation_busy",
                    "A dashboard is already being generated for this account. Try again when it finishes.",
                    quota,
                )
            if quota["remaining"] <= 0:
                raise DashboardQuotaExceeded(
                    "dashboard_generation_quota_exceeded",
                    "You’ve used this week’s dashboard generations. You can generate another after the next reset.",
                    quota,
                )
            session.add(
                DashboardGeneration(
                    id=generation_id,
                    owner_user_id=owner_id,
                    status="reserved",
                    reserved_until=now + DASHBOARD_GENERATION_RESERVATION,
                )
            )
            quota["reserved"] += 1
            quota["remaining"] -= 1
            return quota
    except SQLAlchemyError:
        raise DashboardQuotaUnavailable("Dashboard quota could not be reserved.") from None


def finish_dashboard_generation(
    session: Session,
    owner_id: int,
    generation_id: str,
    *,
    succeeded: bool,
    now: datetime | None = None,
) -> bool:
    current_time = now or _now()
    user = (
        session.query(User)
        .filter(User.id == owner_id)
        .with_for_update()
        .one_or_none()
    )
    generation = session.get(DashboardGeneration, generation_id)
    if (
        user is None
        or generation is None
        or generation.owner_user_id != owner_id
        or generation.status != "reserved"
    ):
        return False

    if succeeded:
        if (
            user.dashboard_cooldown_until is not None
            and user.dashboard_cooldown_until > current_time
        ):
            session.delete(generation)
            return False
        cutoff = current_time - DASHBOARD_GENERATION_WINDOW
        generated = (
            session.query(func.count(DashboardGeneration.id))
            .filter(
                DashboardGeneration.owner_user_id == owner_id,
                DashboardGeneration.status == "succeeded",
                DashboardGeneration.completed_at >= cutoff,
            )
            .scalar()
            or 0
        )
        other_reservations = (
            session.query(func.count(DashboardGeneration.id))
            .filter(
                DashboardGeneration.owner_user_id == owner_id,
                DashboardGeneration.id != generation_id,
                DashboardGeneration.status == "reserved",
                DashboardGeneration.reserved_until > current_time,
            )
            .scalar()
            or 0
        )
        if generated >= DASHBOARD_GENERATION_LIMIT or other_reservations >= DASHBOARD_GENERATION_LIMIT:
            session.delete(generation)
            return False
        generation.status = "succeeded"
        generation.completed_at = current_time
        generated_after_success = generated + 1
        if generated_after_success >= DASHBOARD_GENERATION_LIMIT:
            user.dashboard_cooldown_until = current_time + DASHBOARD_GENERATION_COOLDOWN
    else:
        session.delete(generation)
    return True
