from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, raiseload, selectinload

from app.models import InternalIssue, InventoryBalance, Product, ProductRequest, StockAdjustment, User
from app.purchase_models import PurchaseOrder
from app.sales_models import SalesOrder
from app.services.inventory import adjustment_conflict
from app.services.security import permissions


def low_stock():
    return and_(
        Product.active.is_(True), Product.low_stock_threshold.is_not(None),
        InventoryBalance.on_hand - InventoryBalance.reserved <= Product.low_stock_threshold,
    )


def _order_queue(db: Session, key: str, model, statuses: tuple[str, ...], partner, prefix: str) -> dict:
    statement = select(
        model.id, model.business_date, model.created_at, model.status, partner.label("partner"),
        func.count().over().label("total"),
    ).where(model.status.in_(statuses)).order_by(model.business_date, model.id).limit(5)
    rows = db.execute(statement).all()
    return {
        "key": key, "count": rows[0].total if rows else 0,
        "items": [
            {"id": row.id, "number": f"{prefix}-{row.id:06d}", "label": row.partner or "散客",
             "business_date": row.business_date.isoformat(), "created_at": row.created_at.isoformat() + "Z",
             "status": row.status}
            for row in rows
        ],
    }


def _adjustment_queue(db: Session, *, coordination_only: bool = False) -> dict:
    conflict = adjustment_conflict()
    statement = select(
        StockAdjustment, conflict, func.count().over().label("total"),
    ).where(
        StockAdjustment.kind == "adjustment", StockAdjustment.status == "pending",
    ).options(selectinload(StockAdjustment.items)).order_by(StockAdjustment.business_date, StockAdjustment.id).limit(5)
    if coordination_only:
        statement = statement.where(conflict)
    rows = db.execute(statement).all()
    return {
        "key": "adjustment_conflicts" if coordination_only else "pending_adjustments",
        "count": rows[0].total if rows else 0,
        "items": [
            {"id": document.id, "number": f"#{document.id}",
             "label": "、".join(line.product.name for line in document.items[:2])
                      + (f"等 {len(document.items)} 种" if len(document.items) > 2 else ""),
             "business_date": document.business_date.isoformat(), "created_at": document.created_at.isoformat() + "Z",
             "status": "coordinate" if has_conflict else "review"}
            for document, has_conflict, _ in rows
        ],
    }


def _product_request_queue(db: Session) -> dict:
    rows = db.execute(select(
        ProductRequest.id, ProductRequest.name, ProductRequest.sku, ProductRequest.submitted_at,
        func.count().over().label("total"),
    ).where(ProductRequest.status == "pending").order_by(ProductRequest.submitted_at, ProductRequest.id).limit(5)).all()
    return {
        "key": "pending_product_requests", "count": rows[0].total if rows else 0,
        "items": [
            {"id": row.id, "number": f"#{row.id}", "label": f"{row.name} · {row.sku}",
             "created_at": row.submitted_at.isoformat() + "Z", "status": "pending"}
            for row in rows
        ],
    }


def _internal_issue_queue(db: Session) -> dict:
    rows = db.execute(select(InternalIssue, func.count().over().label("total")).options(
        raiseload(InternalIssue.items),
    ).where(InternalIssue.status == "pending").order_by(InternalIssue.id).limit(5)).all()
    return {
        "key": "pending_internal_issues", "count": rows[0].total if rows else 0,
        "items": [
            {"id": issue.id, "number": issue.number,
             "label": ("内部领用" if issue.kind == "internal_use" else "报损") + " · " + issue.applicant_name,
             "created_at": issue.created_at.isoformat() + "Z", "status": "pending"}
            for issue, _ in rows
        ],
    }


def workspace(db: Session, user: User, *, stock_conflicts: bool = False, internal_issues: bool = False) -> dict:
    role = user.primary_role_code
    allowed = permissions(user)
    queues = []
    if role == "sales" and "sales:write" in allowed:
        queues.append(_order_queue(db, "draft_sales", SalesOrder, ("draft",), SalesOrder.customer_name, "SO"))
        if stock_conflicts and "inventory:read" in allowed:
            queues.append(_adjustment_queue(db, coordination_only=True))
    if role in {"admin", "purchasing", "warehouse"} and "purchase:read" in allowed:
        queues.append(_order_queue(
            db, "pending_receipts", PurchaseOrder, ("confirmed", "partial"), PurchaseOrder.supplier_name, "PO",
        ))
    if role in {"admin", "sales", "warehouse"} and "sales:read" in allowed:
        queues.append(_order_queue(
            db, "pending_shipments", SalesOrder, ("confirmed", "partial"), SalesOrder.customer_name, "SO",
        ))
    if role in {"admin", "warehouse"} and "inventory:adjust" in allowed:
        queues.append(_adjustment_queue(db))
    if internal_issues and "internal_issues:post" in allowed:
        queues.append(_internal_issue_queue(db))
    if "product_requests:review" in allowed:
        queues.append(_product_request_queue(db))
    alert_count = db.scalar(
        select(func.count()).select_from(InventoryBalance).join(InventoryBalance.product).where(low_stock())
    ) if "inventory:read" in allowed else 0
    return {"role": role, "queues": queues, "stock_alert_count": alert_count}
