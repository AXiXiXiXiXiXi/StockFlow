from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.api.common import ApiError, Database, Page, paginate, payload
from app.models import ProductRequest, User
from app.product_request_schemas import Approval, ProductRequestView, RequestStatus, Resubmission, ReturnForChanges, Submission
from app.services import product_requests as service
from app.services.security import permissions, require
from app.services.transactions import write_once

router = APIRouter(prefix="/product-requests", tags=["新品申请"])
Reader = Annotated[User, Depends(require("product_requests:read"))]
Applicant = Annotated[User, Depends(require("product_requests:submit"))]
Reviewer = Annotated[User, Depends(require("product_requests:review"))]


def _write(db, actor, scope, data, work, *, target_id=None):
    fields = data.model_dump(mode="json", exclude={"idempotency_key"})
    if fields.get("proposed_category_name") is None:
        fields.pop("proposed_category_name", None)
    try:
        return write_once(db, actor.id, scope, str(data.idempotency_key), {
            "target_id": target_id, "data": fields,
        }, work)
    except IntegrityError as error:
        code, *details = error.orig.args
        if code == 1062 and details:
            if "uq_product_requests_pending_sku" in details[0]:
                raise ApiError(409, "SKU_PENDING", "该商品编号已有待审核申请") from None
            if "uq_products_sku" in details[0]:
                raise ApiError(409, "SKU_EXISTS", "该商品编号已存在于商品管理，请核对后使用其他编号") from None
        raise


@router.get("")
def requests(db: Database, page: Page, actor: Reader, status: RequestStatus | None = None,
             q: Annotated[str, Query(max_length=120)] = ""):
    statement = select(ProductRequest).order_by(ProductRequest.submitted_at.desc(), ProductRequest.id.desc())
    if "product_requests:review" not in permissions(actor):
        statement = statement.where(ProductRequest.applicant_id == actor.id)
    if status:
        statement = statement.where(ProductRequest.status == status)
    if q.strip():
        value = q.strip()
        statement = statement.where(or_(
            ProductRequest.sku.icontains(value, autoescape=True), ProductRequest.name.icontains(value, autoescape=True),
        ))
    return paginate(db, statement, page, ProductRequestView.model_validate)


@router.get("/{request_id}")
def request_detail(request_id: int, db: Database, actor: Reader):
    applicant_id = None if "product_requests:review" in permissions(actor) else actor.id
    return payload(ProductRequestView.model_validate(service.get_request(db, request_id, applicant_id=applicant_id)))


@router.post("", status_code=201)
def submit(data: Submission, response: Response, db: Database, actor: Applicant):
    request_id, created = _write(db, actor, "product_request.submit", data, lambda: service.submit(db, data, actor))
    if not created:
        response.status_code = 200
    return request_detail(request_id, db, actor)


@router.put("/{request_id}")
def resubmit(request_id: int, data: Resubmission, db: Database, actor: Applicant):
    _write(db, actor, "product_request.resubmit", data,
           lambda: service.submit(db, data, actor, request_id=request_id, revision=data.revision),
           target_id=request_id)
    return request_detail(request_id, db, actor)


@router.post("/{request_id}/approve")
def approve(request_id: int, data: Approval, db: Database, actor: Reviewer):
    _write(db, actor, "product_request.approve", data, lambda: service.review(db, request_id, data, actor),
           target_id=request_id)
    return request_detail(request_id, db, actor)


@router.post("/{request_id}/return")
def return_request(request_id: int, data: ReturnForChanges, db: Database, actor: Reviewer):
    _write(db, actor, "product_request.return", data, lambda: service.review(db, request_id, data, actor),
           target_id=request_id)
    return request_detail(request_id, db, actor)
