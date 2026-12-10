from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models.user import AuthSession, User

class AuthRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def without_credential_echo(request: Request):
            try:
                return await handle(request)
            except RequestValidationError:
                return JSONResponse({"detail": "Invalid authentication request."}, status_code=422)

        return without_credential_echo


router = APIRouter(prefix="/api/v1/auth", tags=["authentication"], route_class=AuthRoute)
COOKIE = "insightos_session"
LIFETIME = timedelta(hours=8)
_passwords = PasswordHasher()
_dummy_hash = "$argon2id$v=19$m=65536,t=3,p=4$cHJldmVudC10aW1pbmctbGVha3M$RwD0PWdL+VKriqRb1CDtFDU55GcPPn8Wh66KW5nnjLQ"
_password_slots = BoundedSemaphore(2)
_attempt_lock = Lock()
_attempts: deque[float] = deque()


@dataclass(frozen=True)
class Principal:
    id: int
    email: str = ""
    display_name: str | None = None


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class Registration(Credentials):
    display_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=12, max_length=128)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _unauthorized() -> HTTPException:
    return HTTPException(
        401,
        detail={"code": "authentication_required", "message": "Sign in to continue."},
    )


def _signature(nonce: str) -> str:
    key = os.getenv("INSIGHTOS_SESSION_SECRET", "")
    if len(key.encode()) < 32:
        raise HTTPException(503, detail="Session authentication is not configured.")
    return hmac.new(key.encode(), nonce.encode("ascii"), hashlib.sha256).hexdigest()


def _session_digest(request: Request) -> str:
    token = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[0-9a-f]{64}\.[0-9a-f]{64}", token):
        raise _unauthorized()
    nonce, signature = token.split(".")
    if not hmac.compare_digest(signature, _signature(nonce)):
        raise _unauthorized()
    return hashlib.sha256(nonce.encode("ascii")).hexdigest()


def _require_csrf_header(request: Request) -> None:
    if request.headers.get("X-InsightOS-Request") != "1":
        raise HTTPException(403, detail="Missing request verification header.")


def _limit_password_work() -> None:
    now = monotonic()
    with _attempt_lock:
        while _attempts and _attempts[0] <= now - 60:
            _attempts.popleft()
        if len(_attempts) >= 60:
            raise HTTPException(429, detail="Too many authentication attempts.", headers={"Retry-After": "60"})
        if not _password_slots.acquire(blocking=False):
            raise HTTPException(429, detail="Authentication is busy. Try again shortly.", headers={"Retry-After": "1"})
        _attempts.append(now)


def current_user(request: Request) -> Principal:
    started = monotonic()
    digest = _session_digest(request)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        _require_csrf_header(request)
    with SessionLocal() as session:
        record = session.get(AuthSession, digest)
        if record is None or record.expires_at <= _now():
            raise _unauthorized()
        user = session.get(User, record.user_id)
        if user is None or user.disabled or not user.password_hash:
            raise _unauthorized()
        expected = request.headers.get("X-InsightOS-Account")
        if expected is not None and expected != str(user.id):
            raise _unauthorized()
        request.state.authentication_ms = (monotonic() - started) * 1000
        return Principal(user.id, user.email, user.display_name)


AuthenticatedUser = Annotated[Principal, Depends(current_user)]


def _profile(user: Principal | User) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name}


def _issue_session(session, user: User, request: Request, response: Response) -> dict:
    nonce = secrets.token_hex(32)
    token = f"{nonce}.{_signature(nonce)}"
    digest = hashlib.sha256(nonce.encode("ascii")).hexdigest()
    now = _now()
    session.execute(delete(AuthSession).where(AuthSession.expires_at <= now, AuthSession.user_id == user.id))
    if request.cookies.get(COOKIE):
        try:
            previous = _session_digest(request)
        except HTTPException:
            pass
        else:
            session.execute(delete(AuthSession).where(AuthSession.token_digest == previous))
    session.add(AuthSession(token_digest=digest, user_id=user.id, expires_at=now + LIFETIME))
    profile = _profile(user)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        COOKIE, token, max_age=int(LIFETIME.total_seconds()), httponly=True,
        secure=os.getenv("INSIGHTOS_SESSION_COOKIE_SECURE", "true").lower() != "false",
        samesite="strict", path="/api/v1",
    )
    return profile


@router.post("/register", status_code=201)
def register(payload: Registration, request: Request, response: Response):
    _require_csrf_header(request)
    _signature("")
    email = payload.email.strip().lower()
    name = payload.display_name.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or not name or any(ord(c) < 32 for c in name):
        raise HTTPException(422, detail="Enter a valid name and email address.")
    _limit_password_work()
    try:
        password_hash = _passwords.hash(payload.password)
    finally:
        _password_slots.release()
    with SessionLocal() as session:
        user = User(email=email, display_name=name, password_hash=password_hash)
        session.add(user)
        try:
            session.flush()
            return _issue_session(session, user, request, response)
        except IntegrityError:
            raise HTTPException(409, detail="Account could not be created.") from None


@router.post("/login")
def login(payload: Credentials, request: Request, response: Response):
    _require_csrf_header(request)
    _signature("")
    _limit_password_work()
    try:
        with SessionLocal() as session:
            user = session.query(User).filter(User.email == payload.email.strip().lower()).one_or_none()
            password_hash = user.password_hash if user and user.password_hash else _dummy_hash
            try:
                valid = _passwords.verify(password_hash, payload.password)
            except VerificationError:
                valid = False
            if not valid or user is None or user.disabled or not user.password_hash:
                raise _unauthorized()
            if _passwords.check_needs_rehash(password_hash):
                user.password_hash = _passwords.hash(payload.password)
            return _issue_session(session, user, request, response)
    finally:
        _password_slots.release()


@router.post("/logout")
def logout(request: Request, response: Response):
    _require_csrf_header(request)
    try:
        digest = _session_digest(request)
    except HTTPException as error:
        if error.status_code != 401:
            raise
    else:
        with SessionLocal() as session:
            session.execute(delete(AuthSession).where(AuthSession.token_digest == digest))
            session.commit()
    response.delete_cookie(COOKIE, path="/api/v1", httponly=True, samesite="strict")
    return {"signed_out": True}
