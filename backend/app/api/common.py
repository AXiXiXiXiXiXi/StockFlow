from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AuditLog
from app.schemas import Pagination

Database = Annotated[Session, Depends(get_db)]
Page = Annotated[Pagination, Depends()]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details=None):
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def payload(data):
    return {"data": data}


def paginate(db: Session, statement, page: Pagination, serialize, *, scalar=True):
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    statement = statement.offset((page.page - 1) * page.page_size).limit(page.page_size)
    rows = db.scalars(statement).all() if scalar else db.execute(statement).all()
    return {
        "data": [serialize(row) for row in rows],
        "pagination": {"page": page.page, "page_size": page.page_size, "total": total},
    }


def audit(
    db: Session, actor_id: int | None, action: str, target_type: str,
    target_id: int | None = None, *, details: dict | None = None, result: str = "success",
):
    db.add(AuditLog(
        actor_id=actor_id, action=action, target_type=target_type, target_id=target_id,
        details=details or {}, result=result,
    ))
