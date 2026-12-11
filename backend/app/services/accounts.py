from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.common import ApiError, audit
from app.models import LoginSession, Role, User, UserRole
from app.schemas import AccountCreate, AccountUpdate
from app.services.security import password_hasher
from app.services.transactions import delete_with_audit


def _apply_settings(db: Session, user: User, data: AccountCreate | AccountUpdate):
    user.display_name = data.display_name
    user.active = data.active
    user.primary_role_code = data.primary_role_code
    user.roles = list(db.scalars(select(Role).where(Role.code.in_(data.role_codes))))
    if len(user.roles) != len(data.role_codes):
        raise ApiError(409, "ROLE_CONFIGURATION", "角色未初始化，请检查数据库迁移")
    if data.password is not None:
        user.password_hash = password_hasher.hash(data.password)


def create_account(db: Session, data: AccountCreate, actor_id: int | None):
    user = User(username=data.username)
    _apply_settings(db, user, data)
    db.add(user)
    try:
        db.flush()
        audit(
            db, actor_id, "user.create", "user", user.id,
            details={"username": user.username, "roles": data.role_codes, "active": user.active},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "DUPLICATE_USERNAME", "该登录账号已存在") from None
    return user


def _require_other_admin(db: Session, user_id: int):
    other_admin = db.scalar(
        select(User.id).join(UserRole)
        .where(UserRole.role_code == "admin", User.active.is_(True), User.id != user_id)
        .limit(1)
    )
    if not other_admin:
        raise ApiError(409, "LAST_ADMIN", "必须保留至少一个启用的管理员账号")


def update_account(db: Session, user_id: int, data: AccountUpdate, actor_id: int):
    db.get(Role, "admin", with_for_update=True)
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise ApiError(404, "NOT_FOUND", "账号不存在")
    previous_roles = {role.code for role in user.roles}
    loses_admin = user.active and "admin" in previous_roles and (
        not data.active or "admin" not in data.role_codes
    )
    if loses_admin:
        _require_other_admin(db, user_id)

    revoke_sessions = (
        not data.active or data.password is not None or previous_roles != set(data.role_codes)
        or user.primary_role_code != data.primary_role_code
    )
    _apply_settings(db, user, data)
    if revoke_sessions:
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    audit(
        db, actor_id, "user.update", "user", user.id,
        details={
            "roles": data.role_codes, "previous_roles": sorted(previous_roles),
            "active": user.active, "sessions_revoked": revoke_sessions,
        },
    )
    db.commit()
    return user


def delete_account(db: Session, user_id: int, actor_id: int):
    if user_id == actor_id:
        raise ApiError(409, "SELF_DELETE", "不能删除当前登录的账号")
    db.get(Role, "admin", with_for_update=True)
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise ApiError(404, "NOT_FOUND", "账号不存在")
    roles = sorted(role.code for role in user.roles)
    if user.active and "admin" in roles:
        _require_other_admin(db, user_id)
    delete_with_audit(db, user, actor_id, "user", details={"username": user.username, "roles": roles},
                      in_use="此账号已有登录记录或业务操作，请通过编辑停用账号")
