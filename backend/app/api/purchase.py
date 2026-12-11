from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.api.common import Database, Page, paginate, payload
from app.models import User
from app.purchase_models import PurchaseOrder, PurchaseReceipt, PurchaseReturn, ReceiptCorrection
from app.purchase_schemas import (
    CorrectionInput, CorrectionView, OrderInput, OrderSummary, OrderUpdate, PurchaseClose,
    PurchaseConfirm, PurchaseStatus, ReceiptInput, ReceiptView, ReturnInput, ReturnView,
)
from app.services import purchase as service
from app.services.security import require
from app.services.transactions import write_once

router = APIRouter(prefix="/purchase", tags=["采购"])
PurchaseReader = Annotated[User, Depends(require("purchase:read"))]
PurchaseWriter = Annotated[User, Depends(require("purchase:write"))]
WarehousePoster = Annotated[User, Depends(require("purchase:post"))]


def _post(db, actor, scope, data, work, *, target_id=None):
    # Optional checks keep the same fingerprint when omitted by earlier clients.
    fields = data.model_dump(mode="json", exclude={"idempotency_key"}, exclude_none=True)
    return write_once(db, actor.id, scope, str(data.idempotency_key), {
        "target_id": target_id, "data": fields,
    }, work)


@router.get("/orders")
def orders(
    db: Database, page: Page, _actor: PurchaseReader,
    q: Annotated[str, Query(max_length=120)] = "", status: PurchaseStatus | None = None,
    date_from: date | None = None, date_to: date | None = None, receivable: bool = False,
):
    statement = select(PurchaseOrder).options(selectinload(PurchaseOrder.items)).order_by(PurchaseOrder.id.desc())
    if q.strip():
        terms = [PurchaseOrder.supplier_name.icontains(q.strip(), autoescape=True)]
        number = q.strip().upper().removeprefix("PO-")
        if number.isascii() and number.isdigit() and len(number) <= 18:
            terms.append(PurchaseOrder.id == int(number))
        statement = statement.where(or_(*terms))
    if status:
        statement = statement.where(PurchaseOrder.status == status)
    if receivable:
        statement = statement.where(PurchaseOrder.status.in_(service.RECEIVABLE))
    if date_from:
        statement = statement.where(PurchaseOrder.business_date >= date_from)
    if date_to:
        statement = statement.where(PurchaseOrder.business_date <= date_to)
    return paginate(db, statement, page, OrderSummary.model_validate)


@router.get("/orders/{order_id}")
def order(order_id: int, db: Database, _actor: PurchaseReader):
    return payload(service.order_detail(db, order_id))


@router.get("/orders/{order_id}/draft-copy-preview")
def draft_copy_preview(order_id: int, db: Database, _actor: PurchaseWriter):
    return payload(service.draft_copy_preview(db, order_id))


@router.post("/orders", status_code=201)
def create_order(data: OrderInput, response: Response, db: Database, actor: PurchaseWriter):
    order_id, created = _post(db, actor, "purchase.create", data, lambda: service.save_order(db, data, actor.id))
    if not created:
        response.status_code = 200
    return payload(service.order_detail(db, order_id))


@router.put("/orders/{order_id}")
def update_order(order_id: int, data: OrderUpdate, db: Database, actor: PurchaseWriter):
    _post(db, actor, "purchase.update", data, lambda: service.save_order(db, data, actor.id, order_id), target_id=order_id)
    return payload(service.order_detail(db, order_id))


@router.post("/orders/{order_id}/confirm")
def confirm(order_id: int, data: PurchaseConfirm, db: Database, actor: PurchaseWriter):
    _post(db, actor, "purchase.confirm", data, lambda: service.confirm_order(db, order_id, data, actor.id), target_id=order_id)
    return payload(service.order_detail(db, order_id))


@router.post("/orders/{order_id}/close-remaining")
def close(order_id: int, data: PurchaseClose, db: Database, actor: PurchaseWriter):
    _post(db, actor, "purchase.close", data, lambda: service.close_order(db, order_id, data, actor.id), target_id=order_id)
    return payload(service.order_detail(db, order_id))


@router.post("/orders/{order_id}/receipts", status_code=201)
def receive(order_id: int, data: ReceiptInput, response: Response, db: Database, actor: WarehousePoster):
    receipt_id, created = _post(
        db, actor, "purchase.receive", data, lambda: service.receive(db, order_id, data, actor.id), target_id=order_id,
    )
    if not created:
        response.status_code = 200
    return payload(ReceiptView.model_validate(db.get(PurchaseReceipt, receipt_id)))


@router.post("/returns", status_code=201)
def return_purchase(data: ReturnInput, response: Response, db: Database, actor: WarehousePoster):
    document_id, created = _post(db, actor, "purchase.return", data, lambda: service.return_purchase(db, data, actor.id))
    if not created:
        response.status_code = 200
    return payload(ReturnView.model_validate(db.get(PurchaseReturn, document_id)))


@router.post("/receipts/{receipt_id}/corrections", status_code=201)
def correct_receipt(receipt_id: int, data: CorrectionInput, response: Response, db: Database, actor: WarehousePoster):
    document_id, created = _post(
        db, actor, "purchase.correct", data, lambda: service.correct_receipt(db, receipt_id, data, actor.id),
        target_id=receipt_id,
    )
    if not created:
        response.status_code = 200
    return payload(CorrectionView.model_validate(db.get(ReceiptCorrection, document_id)))
