from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from sqlalchemy import func, literal, or_, select, union_all

from app.api.common import ApiError, Database, Page, paginate, payload
from app.purchase_models import PurchaseOrder, PurchaseOrderItem
from app.sales_models import SalesOrder, SalesOrderItem
from app.services import workspace as service
from app.services.security import CurrentSession, permissions

router = APIRouter(tags=["岗位工作台"])
OrderType = Literal["purchase", "sales"]
OrderStatus = Literal["draft", "confirmed", "partial", "completed", "closed"]


@router.get("/workspace")
def workspace(db: Database, current: CurrentSession, stock_conflicts: bool = False, internal_issues: bool = False):
    user, _session = current
    return payload(service.workspace(db, user, stock_conflicts=stock_conflicts, internal_issues=internal_issues))


def _order_rows(kind: str, model, line, partner):
    item_count = select(func.count(line.id)).where(line.order_id == model.id).scalar_subquery()
    return select(
        literal(kind).label("order_type"), model.id.label("id"), model.status.label("status"),
        model.business_date, model.created_at, partner.label("partner"), item_count.label("item_count"),
    )


@router.get("/orders")
def orders(
    db: Database, page: Page, current: CurrentSession, kind: OrderType | None = None,
    q: Annotated[str, Query(max_length=120)] = "", status: OrderStatus | None = None,
    date_from: date | None = None, date_to: date | None = None,
):
    user, _session = current
    allowed = permissions(user)
    permitted = {name for name in ("purchase", "sales") if f"{name}:read" in allowed}
    if not permitted or (kind and kind not in permitted):
        raise ApiError(403, "FORBIDDEN", "当前岗位无权查询该类订单")
    if date_from and date_to and date_from > date_to:
        raise ApiError(422, "ORDER_DATES", "起始日期不能晚于结束日期")

    visible = {kind} if kind else permitted
    branches = []
    if "purchase" in visible:
        branches.append(_order_rows("purchase", PurchaseOrder, PurchaseOrderItem, PurchaseOrder.supplier_name))
    if "sales" in visible:
        branches.append(_order_rows("sales", SalesOrder, SalesOrderItem, SalesOrder.customer_name))
    rows = (union_all(*branches) if len(branches) > 1 else branches[0]).subquery()
    statement = select(rows).order_by(rows.c.business_date.desc(), rows.c.order_type, rows.c.id.desc())

    value = q.strip()
    if value:
        reference = value.upper()
        prefix = reference[:3]
        number = reference[3:] if prefix in {"PO-", "SO-"} else reference
        if number.isascii() and number.isdigit() and len(number) <= 18:
            match = rows.c.id == int(number)
            if prefix in {"PO-", "SO-"}:
                statement = statement.where(match, rows.c.order_type == ("purchase" if prefix == "PO-" else "sales"))
            else:
                statement = statement.where(or_(match, rows.c.partner.icontains(value, autoescape=True)))
        else:
            statement = statement.where(rows.c.partner.icontains(value, autoescape=True))
    if status:
        statement = statement.where(rows.c.status == status)
    if date_from:
        statement = statement.where(rows.c.business_date >= date_from)
    if date_to:
        statement = statement.where(rows.c.business_date <= date_to)

    def serialize(row):
        result = dict(row._mapping)
        prefix = "PO" if row.order_type == "purchase" else "SO"
        result.update(number=f"{prefix}-{row.id:06d}", business_date=row.business_date.isoformat(),
                      created_at=row.created_at.isoformat() + "Z")
        return result

    return paginate(db, statement, page, serialize, scalar=False)
