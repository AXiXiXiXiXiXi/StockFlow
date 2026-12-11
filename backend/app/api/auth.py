from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select

from app.api.common import Database, Page, audit, paginate, payload
from app.config import get_settings
from app.models import AuditLog, Role, User
from app.schemas import AccountCreate, AccountUpdate, AccountView, AuditView, Login, RoleView
from app.services.accounts import create_account, delete_account, update_account
from app.services.security import (
    COOKIE_NAME, CurrentSession, check_mutation, check_origin, require, session_view, sign_in,
)

router = APIRouter(tags=["身份与系统"])
UserManager = Annotated[User, Depends(require("users:manage"))]
AuditReader = Annotated[User, Depends(require("audit:read"))]


@router.post("/auth/login")
def login(data: Login, request: Request, response: Response, db: Database):
    check_origin(request)
    address = request.client.host if request.client else "unknown"
    token, data_view = sign_in(db, data, address, request.cookies.get(COOKIE_NAME))
    settings = get_settings()
    response.set_cookie(
        COOKIE_NAME, token, max_age=settings.session_hours * 3600, path="/api",
        httponly=True, secure=settings.cookie_secure, samesite="lax",
    )
    return payload(data_view)


@router.get("/auth/me")
def me(current: CurrentSession):
    return payload(session_view(*current))


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Database, current: CurrentSession):
    user, session = current
    check_mutation(request, session)
    db.delete(session)
    audit(db, user.id, "auth.logout", "user", user.id)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/api", secure=get_settings().cookie_secure, httponly=True)
    return payload({"signed_out": True})


@router.get("/roles")
def roles(db: Database, _actor: UserManager):
    records = db.scalars(select(Role).order_by(Role.code))
    return payload([RoleView.model_validate(record) for record in records])


@router.get("/users")
def users(db: Database, page: Page, _actor: UserManager, q: Annotated[str, Query(max_length=120)] = ""):
    statement = select(User).order_by(User.id.desc())
    if q.strip():
        value = q.strip()
        statement = statement.where(
            User.username.icontains(value, autoescape=True) | User.display_name.icontains(value, autoescape=True)
        )
    return paginate(db, statement, page, AccountView.model_validate)


@router.post("/users", status_code=201)
def add_user(data: AccountCreate, db: Database, actor: UserManager):
    return payload(AccountView.model_validate(create_account(db, data, actor.id)))


@router.put("/users/{user_id}")
def edit_user(user_id: int, data: AccountUpdate, db: Database, actor: UserManager):
    return payload(AccountView.model_validate(update_account(db, user_id, data, actor.id)))


@router.delete("/users/{user_id}")
def remove_user(user_id: int, db: Database, actor: UserManager):
    delete_account(db, user_id, actor.id)
    return payload({"deleted": True})


@router.get("/audit-logs")
def audit_logs(
    db: Database, page: Page, _actor: AuditReader, action: Annotated[str | None, Query(max_length=48)] = None,
):
    statement = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        statement = statement.where(AuditLog.action == action)
    return paginate(db, statement, page, AuditView.model_validate)
