from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.api.common import Database, Page, paginate, payload
from app.internal_issue_schemas import IssueAction, IssueCancel, IssueInput, IssueKind, IssueStatus, IssueView
from app.models import InternalIssue, User
from app.services import internal_issues as service
from app.services.security import permissions, require
from app.services.transactions import write_once

router = APIRouter(prefix="/inventory/internal-issues", tags=["内部领用与报损"])
Applicant = Annotated[User, Depends(require("internal_issues:submit"))]
Reviewer = Annotated[User, Depends(require("internal_issues:post"))]


@router.get("")
def list_issues(db: Database, page: Page, actor: Applicant, kind: IssueKind | None = None, status: IssueStatus | None = None):
    statement = select(InternalIssue).order_by(InternalIssue.id.desc())
    if "internal_issues:post" not in permissions(actor):
        statement = statement.where(InternalIssue.created_by == actor.id)
    if kind is not None:
        statement = statement.where(InternalIssue.kind == kind)
    if status is not None:
        statement = statement.where(InternalIssue.status == status)
    return paginate(db, statement, page, IssueView.model_validate)


@router.get("/{issue_id}")
def issue_detail(issue_id: int, db: Database, actor: Applicant):
    manager = "internal_issues:post" in permissions(actor)
    issue = service.get_issue(db, issue_id, actor.id, manager=manager)
    return payload(service.view_issue(db, issue, include_stock=manager))


@router.post("", status_code=201)
def create_issue(data: IssueInput, response: Response, db: Database, actor: Applicant):
    fields = data.model_dump(mode="json", exclude={"idempotency_key"})
    issue_id, created = write_once(db, actor.id, "internal_issue.create", str(data.idempotency_key), fields,
                                   lambda: service.create_issue(db, data, actor))
    if not created:
        response.status_code = 200
    return payload(IssueView.model_validate(service.get_issue(db, issue_id, actor.id, manager=False)))


@router.post("/{issue_id}/post")
def confirm_issue(issue_id: int, data: IssueAction, db: Database, actor: Reviewer):
    write_once(db, actor.id, "internal_issue.post", str(data.idempotency_key), {"issue_id": issue_id},
               lambda: service.confirm_issue(db, issue_id, actor))
    return payload(IssueView.model_validate(service.get_issue(db, issue_id, actor.id, manager=True)))


@router.post("/{issue_id}/cancel")
def cancel_issue(issue_id: int, data: IssueCancel, db: Database, actor: Applicant):
    manager = "internal_issues:post" in permissions(actor)
    write_once(db, actor.id, "internal_issue.cancel", str(data.idempotency_key),
               {"issue_id": issue_id, "reason": data.reason},
               lambda: service.cancel_issue(db, issue_id, data.reason, actor, manager=manager))
    return payload(IssueView.model_validate(service.get_issue(db, issue_id, actor.id, manager=manager)))
