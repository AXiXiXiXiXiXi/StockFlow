from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session

from app.api.common import ApiError, Database, audit
from app.config import get_settings
from app.models import LoginSession, LoginThrottle, User
from app.permissions import ROLE_PERMISSIONS
from app.schemas import AccountView, Login

COOKIE_NAME = "stockflow_session"
password_hasher = PasswordHasher()
dummy_hash = password_hasher.hash(token_urlsafe(24))


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def check_origin(request: Request):
    if request.headers.get("origin") != get_settings().app_origin.rstrip("/"):
        raise ApiError(403, "INVALID_ORIGIN", "请求来源无效，请从 StockFlow 页面重新操作")


def current_session(request: Request, db: Database) -> tuple[User, LoginSession]:
    token = request.cookies.get(COOKIE_NAME)
    if token and len(token) <= 128:
        session = db.get(LoginSession, digest(token))
        if session and session.expires_at > utc_now():
            user = db.get(User, session.user_id)
            if user and user.active:
                return user, session
    raise ApiError(401, "AUTH_REQUIRED", "请登录后继续")


CurrentSession = Annotated[tuple[User, LoginSession], Depends(current_session)]


def check_mutation(request: Request, session: LoginSession):
    check_origin(request)
    token = request.headers.get("x-csrf-token", "")
    if not compare_digest(token.encode(), session.csrf_token.encode()):
        raise ApiError(403, "INVALID_CSRF", "会话校验失败，请刷新页面后重试")


def permissions(user: User) -> set[str]:
    return set().union(*(ROLE_PERMISSIONS[role.code] for role in user.roles))


def require(permission: str):
    def authorize(request: Request, current: CurrentSession) -> User:
        user, session = current
        if permission not in permissions(user):
            raise ApiError(403, "FORBIDDEN", "当前岗位无权执行此操作")
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            check_mutation(request, session)
        return user
    return authorize


def session_view(user: User, session: LoginSession) -> dict:
    return {
        "user": AccountView.model_validate(user),
        "permissions": sorted(permissions(user)),
        "csrf_token": session.csrf_token,
    }


def _login_limits(db: Session, username: str, address: str, now: datetime):
    keys = {digest(f"account:{username}"): 8, digest(f"address:{address}"): 40}
    limits = []
    for key in sorted(keys):
        expires_at = now + timedelta(minutes=15)
        statement = insert(LoginThrottle).values(key=key, attempts=0, expires_at=expires_at)
        db.execute(statement.on_duplicate_key_update(key=LoginThrottle.key))
        row = db.get(LoginThrottle, key, with_for_update=True)
        if row.expires_at <= now:
            row.attempts = 0
            row.expires_at = expires_at
        limits.append((row, keys[key]))
    return limits


def sign_in(db: Session, login: Login, address: str, old_token: str | None):
    now = utc_now()
    limits = _login_limits(db, login.username, address, now)
    if any(row.attempts >= limit for row, limit in limits):
        raise ApiError(429, "LOGIN_THROTTLED", "登录尝试过多，请 15 分钟后重试")

    user = db.scalar(select(User).where(User.username == login.username).with_for_update())
    try:
        valid_password = password_hasher.verify(user.password_hash if user else dummy_hash, login.password)
    except (VerifyMismatchError, InvalidHashError):
        valid_password = False

    if not user or not user.active or not valid_password:
        for row, _ in limits:
            row.attempts += 1
        audit(db, user.id if user else None, "auth.login", "user", result="failure")
        db.commit()
        raise ApiError(401, "INVALID_CREDENTIALS", "账号或密码不正确")

    limits_by_key = {row.key: row for row, _ in limits}
    limits_by_key[digest(f"account:{login.username}")].attempts = 0
    if password_hasher.check_needs_rehash(user.password_hash):
        user.password_hash = password_hasher.hash(login.password)
    if old_token and len(old_token) <= 128:
        old_session = db.get(LoginSession, digest(old_token))
        if old_session:
            db.delete(old_session)
    token = token_urlsafe(32)
    session = LoginSession(
        user_id=user.id, token_digest=digest(token), csrf_token=token_urlsafe(32),
        expires_at=now + timedelta(hours=get_settings().session_hours),
    )
    db.add(session)
    audit(db, user.id, "auth.login", "user", user.id)
    db.commit()
    return token, session_view(user, session)
