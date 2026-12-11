from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.api.common import Database, Page, paginate, payload
from app.models import User
from app.sales_models import SalesOrder, SalesReturn, SalesShipment, ShipmentCorrection
from app.sales_schemas import (
    CorrectionInput, CorrectionView, OrderClose, OrderConfirmation, OrderInput, OrderSummary, OrderUpdate,
    ReturnInput, ReturnView, SalesStatus, ShipmentInput, ShipmentView,
)
from app.services import sales as service
from app.services.security import require
from app.services.transactions import write_once

router = APIRouter(prefix="/sales", tags=["销售"])
SalesReader = Annotated[User, Depends(require("sales:read"))]
SalesWriter = Annotated[User, Depends(require("sales:write"))]
WarehousePoster = Annotated[User, Depends(require("sales:post"))]


def _post(db, actor, scope, data, work, *, target_id=None):
    fields = data.model_dump(mode="json", exclude={"idempotency_key"}, exclude_none=isinstance(data, ShipmentInput))
    return write_once(db, actor.id, scope, str(data.idempotency_key), {
        "target_id": target_id, "data": fields,
    }, work)


@router.get("/common-products")
def common_products(db: Database, _actor: SalesWriter):
    return payload(service.common_products(db))


@router.get("/orders")
def orders(
    db: Database, page: Page, _actor: SalesReader,
    q: Annotated[str, Query(max_length=120)] = "", status: SalesStatus | None = None,
    date_from: date | None = None, date_to: date | None = None, fulfillable: bool = False,
):
    statement = select(SalesOrder).options(selectinload(SalesOrder.items)).order_by(SalesOrder.id.desc())
    if q.strip():
        terms = [SalesOrder.customer_name.icontains(q.strip(), autoescape=True)]
        number = q.strip().upper().removeprefix("SO-")
        if number.isascii() and number.isdigit() and len(number) <= 18:
            terms.append(SalesOrder.id == int(number))
        statement = statement.where(or_(*terms))
    if status:
        statement = statement.where(SalesOrder.status == status)
    if fulfillable:
        statement = statement.where(SalesOrder.status.in_(service.FULFILLABLE))
    if date_from:
        statement = statement.where(SalesOrder.business_date >= date_from)
    if date_to:
        statement = statement.where(SalesOrder.business_date <= date_to)
    return paginate(db, statement, page, OrderSummary.model_validate)


@router.get("/orders/{order_id}")
def order(order_id: int, db: Database, _actor: SalesReader):
    return payload(service.order_detail(db, order_id))


@router.get("/orders/{order_id}/shipment-preview")
def shipment_preview(order_id: int, db: Database, _actor: WarehousePoster):
    return payload(service.shipment_preview(db, order_id))


@router.post("/orders", status_code=201)
def create_order(data: OrderInput, response: Response, db: Database, actor: SalesWriter):
    order_id, created = _post(db, actor, "sales.create", data, lambda: service.save_order(db, data, actor.id))
    if not created:
        response.status_code = 200
    return payload(service.order_detail(db, order_id))


@router.put("/orders/{order_id}")
def update_order(order_id: int, data: OrderUpdate, db: Database, actor: SalesWriter):
    _post(db, actor, "sales.update", data, lambda: service.save_order(db, data, actor.id, order_id), target_id=order_id)
    return payload(service.order_detail(db, order_id))


@router.post("/orders/{order_id}/confirm")
def confirm(order_id: int, data: OrderConfirmation, db: Database, actor: SalesWriter):
    _post(db, actor, "sales.confirm", data, lambda: service.confirm_order(db, order_id, data, actor.id), target_id=order_id)
    return payload(service.order_detail(db, order_id))


@router.post("/orders/{order_id}/close-remaining")
def close(order_id: int, data: OrderClose, db: Database, actor: SalesWriter):
    _post(db, actor, "sales.close", data, lambda: service.close_order(db, order_id, data, actor.id), target_id=order_id)
    return payload(service.order_detail(db, order_id))


@router.post("/orders/{order_id}/shipments", status_code=201)
def ship(order_id: int, data: ShipmentInput, response: Response, db: Database, actor: WarehousePoster):
    shipment_id, created = _post(
        db, actor, "sales.ship", data, lambda: service.ship(db, order_id, data, actor.id), target_id=order_id,
    )
    if not created:
        response.status_code = 200
    return payload(ShipmentView.model_validate(db.get(SalesShipment, shipment_id)))


@router.post("/returns", status_code=201)
def return_sales(data: ReturnInput, response: Response, db: Database, actor: WarehousePoster):
    document_id, created = _post(db, actor, "sales.return", data, lambda: service.return_sales(db, data, actor.id))
    if not created:
        response.status_code = 200
    return payload(ReturnView.model_validate(db.get(SalesReturn, document_id)))


@router.post("/shipments/{shipment_id}/corrections", status_code=201)
def correct_shipment(shipment_id: int, data: CorrectionInput, response: Response, db: Database, actor: WarehousePoster):
    document_id, created = _post(
        db, actor, "sales.correct", data, lambda: service.correct_shipment(db, shipment_id, data, actor.id),
        target_id=shipment_id,
    )
    if not created:
        response.status_code = 200
    return payload(CorrectionView.model_validate(db.get(ShipmentCorrection, document_id)))
