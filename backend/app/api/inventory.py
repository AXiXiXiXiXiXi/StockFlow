from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import contains_eager, joinedload, selectinload

from app.api.common import ApiError, Database, Page, paginate, payload
from app.models import InternalIssue, InternalIssueItem, InventoryBalance, InventoryMovement, Product, StockAdjustment, StockAdjustmentItem, User
from app.purchase_models import (
    PurchaseReceipt, PurchaseReceiptItem, PurchaseReturn, PurchaseReturnItem, ReceiptCorrection, ReceiptCorrectionItem,
)
from app.sales_models import (
    SalesOrderItem, SalesReturn, SalesReturnItem, SalesShipment, SalesShipmentItem,
    ShipmentCorrection, ShipmentCorrectionItem,
)
from app.schemas import AdjustmentView, BalanceView, CancelAdjustment, OpeningStock, StockChange
from app.services.inventory import adjustment_conflict, adjustment_details, post_stock, resolve_adjustment
from app.services.security import permissions, require
from app.services.workspace import low_stock

router = APIRouter(prefix="/inventory", tags=["库存"])
InventoryReader = Annotated[User, Depends(require("inventory:read"))]
OpeningWriter = Annotated[User, Depends(require("inventory:opening"))]
AdjustmentWriter = Annotated[User, Depends(require("inventory:adjust"))]
Search = Annotated[str, Query(max_length=120)]
MovementKind = Literal[
    "opening", "adjustment", "purchase_receipt", "purchase_return", "receipt_correction",
    "sales_reserve", "sales_release", "sales_shipment", "sales_return", "shipment_correction",
    "internal_use", "internal_damage",
]


@router.get("/alerts")
def stock_alerts(db: Database, page: Page, _actor: InventoryReader, q: Search = ""):
    statement = (
        select(InventoryBalance).join(InventoryBalance.product)
        .options(contains_eager(InventoryBalance.product).joinedload(Product.category))
        .where(low_stock())
        .order_by(InventoryBalance.on_hand - InventoryBalance.reserved, Product.sku, Product.id)
    )
    if q.strip():
        value = q.strip()
        statement = statement.where(
            Product.sku.icontains(value, autoescape=True) | Product.name.icontains(value, autoescape=True),
        )
    return paginate(db, statement, page, BalanceView.model_validate)


@router.get("/balances")
def balances(
    db: Database, page: Page, _actor: InventoryReader,
    q: Search = "", opening_eligible: bool = False, active: bool | None = None, product_id: int | None = None,
):
    statement = (
        select(InventoryBalance).join(InventoryBalance.product)
        .options(contains_eager(InventoryBalance.product).joinedload(Product.category))
        .order_by(Product.sku, Product.id)
    )
    if q.strip():
        value = q.strip()
        statement = statement.where(
            Product.name.icontains(value, autoescape=True) | Product.sku.icontains(value, autoescape=True),
        )
    if active is not None:
        statement = statement.where(Product.active == active)
    if product_id is not None:
        statement = statement.where(Product.id == product_id)
    if opening_eligible:
        statement = statement.where(
            Product.active.is_(True), InventoryBalance.opened_at.is_(None),
            InventoryBalance.on_hand == 0, InventoryBalance.reserved == 0,
            InventoryBalance.pending_adjustment_id.is_(None),
            ~select(InventoryMovement.id).where(
                InventoryMovement.product_id == InventoryBalance.product_id,
            ).exists(),
        )
    return paginate(db, statement, page, BalanceView.model_validate)


@router.get("/movements")
def movements(
    db: Database, page: Page, actor: InventoryReader, q: Search = "", product_id: int | None = None,
    date_from: date | None = None, date_to: date | None = None, kind: MovementKind | None = None,
):
    if date_from and date_to and date_from > date_to:
        raise ApiError(422, "MOVEMENT_DATES", "开始日期不能晚于结束日期")
    allowed = permissions(actor)
    statement = (
        select(
            InventoryMovement, Product, StockAdjustmentItem.adjustment_id, User.display_name, InternalIssueItem.issue_id,
            InternalIssue.created_by,
            PurchaseReceipt.order_id, PurchaseReceipt.id, PurchaseReturn.id, ReceiptCorrection.id,
            func.coalesce(SalesOrderItem.order_id, SalesShipment.order_id),
            func.coalesce(ShipmentCorrection.id, SalesReturn.id, SalesShipment.id, SalesOrderItem.order_id),
        )
        .join(Product, Product.id == InventoryMovement.product_id)
        .outerjoin(StockAdjustmentItem, StockAdjustmentItem.id == InventoryMovement.adjustment_item_id)
        .outerjoin(InternalIssueItem, InternalIssueItem.id == InventoryMovement.internal_issue_item_id)
        .outerjoin(InternalIssue, InternalIssue.id == InternalIssueItem.issue_id)
        .outerjoin(PurchaseReceiptItem, PurchaseReceiptItem.id == InventoryMovement.purchase_receipt_item_id)
        .outerjoin(PurchaseReturnItem, PurchaseReturnItem.id == InventoryMovement.purchase_return_item_id)
        .outerjoin(ReceiptCorrectionItem, ReceiptCorrectionItem.id == InventoryMovement.receipt_correction_item_id)
        .outerjoin(PurchaseReturn, PurchaseReturn.id == PurchaseReturnItem.return_id)
        .outerjoin(ReceiptCorrection, ReceiptCorrection.id == ReceiptCorrectionItem.correction_id)
        .outerjoin(PurchaseReceipt, PurchaseReceipt.id == func.coalesce(
            PurchaseReceiptItem.receipt_id, PurchaseReturn.receipt_id, ReceiptCorrection.receipt_id,
        ))
        .outerjoin(SalesOrderItem, SalesOrderItem.id == InventoryMovement.sales_order_item_id)
        .outerjoin(SalesShipmentItem, SalesShipmentItem.id == InventoryMovement.sales_shipment_item_id)
        .outerjoin(SalesReturnItem, SalesReturnItem.id == InventoryMovement.sales_return_item_id)
        .outerjoin(ShipmentCorrectionItem, ShipmentCorrectionItem.id == InventoryMovement.shipment_correction_item_id)
        .outerjoin(SalesReturn, SalesReturn.id == SalesReturnItem.return_id)
        .outerjoin(ShipmentCorrection, ShipmentCorrection.id == ShipmentCorrectionItem.correction_id)
        .outerjoin(SalesShipment, SalesShipment.id == func.coalesce(
            SalesShipmentItem.shipment_id, SalesReturn.shipment_id, ShipmentCorrection.shipment_id,
        ))
        .join(User, User.id == InventoryMovement.actor_id)
        .order_by(InventoryMovement.id.desc())
    )
    if q.strip():
        value = q.strip()
        statement = statement.where(
            Product.sku.icontains(value, autoescape=True) | Product.name.icontains(value, autoescape=True),
        )
    if product_id:
        statement = statement.where(InventoryMovement.product_id == product_id)
    if date_from:
        statement = statement.where(InventoryMovement.business_date >= date_from)
    if date_to:
        statement = statement.where(InventoryMovement.business_date <= date_to)
    if kind:
        statement = statement.where(InventoryMovement.kind == kind)

    def serialize(row):
        (movement, product, adjustment_id, actor_name, issue_id, issue_owner, order_id, receipt_id, return_id, correction_id,
         sales_order_id, sales_source_id) = row
        return {
            "id": movement.id, "product_id": product.id, "sku": product.sku,
            "product_name": product.name, "base_unit": product.base_unit,
            "kind": movement.kind, "quantity_delta": movement.quantity_delta,
            "reserved_delta": movement.reserved_delta, "on_hand_after": movement.on_hand_after,
            "reserved_after": movement.reserved_after, "business_date": movement.business_date,
            "adjustment_id": adjustment_id, "actor_name": actor_name,
            "internal_issue_id": issue_id,
            "internal_issue_accessible": issue_id is not None and "internal_issues:submit" in allowed
            and (actor.id == issue_owner or "internal_issues:post" in allowed),
            "purchase_order_id": order_id, "sales_order_id": sales_order_id,
            "source_id": sales_source_id or correction_id or return_id or receipt_id or adjustment_id or issue_id,
            "created_at": movement.created_at.isoformat() + "Z",
        }

    return paginate(db, statement, page, serialize, scalar=False)


@router.get("/adjustments")
def adjustments(
    db: Database, page: Page, _actor: InventoryReader, kind: str | None = None, status: str | None = None,
    conflicts: bool = False,
):
    conflict = adjustment_conflict()
    statement = select(StockAdjustment, conflict).options(
        selectinload(StockAdjustment.items),
    ).order_by(StockAdjustment.id.desc())
    if kind:
        statement = statement.where(StockAdjustment.kind == kind)
    if status:
        statement = statement.where(StockAdjustment.status == status)
    if conflicts:
        statement = statement.where(StockAdjustment.status == "pending", conflict)

    def serialize(row):
        document, has_conflict = row
        view = AdjustmentView.model_validate(document)
        if document.status == "pending":
            view.next_action = "coordinate" if has_conflict else "review"
        return view

    return paginate(db, statement, page, serialize, scalar=False)


@router.get("/adjustments/{adjustment_id}")
def adjustment(adjustment_id: int, db: Database, actor: InventoryReader):
    document = db.get(StockAdjustment, adjustment_id, options=[joinedload(StockAdjustment.items)])
    if document is None:
        raise ApiError(404, "NOT_FOUND", "库存单据不存在")
    return payload(adjustment_details(db, document, include_orders="sales:read" in permissions(actor)))


@router.post("/adjustments/opening", status_code=201)
def opening(data: OpeningStock, response: Response, db: Database, actor: OpeningWriter):
    document, created = post_stock(db, data, actor.id)
    if not created:
        response.status_code = 200
    return payload(document)


@router.post("/adjustments", status_code=201)
def create_adjustment(data: StockChange, response: Response, db: Database, actor: AdjustmentWriter):
    document, created = post_stock(db, data, actor.id)
    if not created:
        response.status_code = 200
    return payload(document)


@router.post("/adjustments/{adjustment_id}/post")
def post_adjustment(adjustment_id: int, db: Database, actor: AdjustmentWriter):
    return payload(resolve_adjustment(db, adjustment_id, actor.id))


@router.post("/adjustments/{adjustment_id}/cancel")
def cancel_adjustment(adjustment_id: int, data: CancelAdjustment, db: Database, actor: AdjustmentWriter):
    return payload(resolve_adjustment(db, adjustment_id, actor.id, cancel_reason=data.note))
