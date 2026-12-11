from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import ApiError, audit
from app.internal_issue_schemas import IssueInput, IssueView
from app.models import InternalIssue, InternalIssueItem, InventoryBalance, Product, User
from app.services.inventory import lock_stock, record_movement
from app.services.security import utc_now


def get_issue(db: Session, issue_id: int, actor_id: int, *, manager: bool, lock: bool = False) -> InternalIssue:
    statement = select(InternalIssue).where(InternalIssue.id == issue_id)
    if not manager:
        statement = statement.where(InternalIssue.created_by == actor_id)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    issue = db.scalar(statement)
    if issue is None:
        raise ApiError(404, "ISSUE_NOT_FOUND", "领用或报损单不存在")
    return issue


def _block(item, product: Product | None, balance: InventoryBalance | None) -> tuple[str, str] | None:
    if product is None or balance is None or product.base_unit != item.base_unit:
        return "STOCK_CHANGED", "商品单位或库存资料已变化，请重新登记"
    if balance.pending_adjustment_id is not None:
        return "ADJUSTMENT_PENDING", "请先处理该商品的盘点差异"
    if item.quantity > balance.available:
        return "STOCK_SHORTAGE", f"未预留库存仅剩 {balance.available} {item.base_unit}"
    return None


def view_issue(db: Session, issue: InternalIssue, *, include_stock: bool) -> IssueView:
    view = IssueView.model_validate(issue)
    if include_stock and issue.status == "pending":
        ids = [item.product_id for item in view.items]
        rows = db.execute(select(Product, InventoryBalance).join(
            InventoryBalance, InventoryBalance.product_id == Product.id,
        ).where(Product.id.in_(ids)))
        stock = {product.id: (product, balance) for product, balance in rows}
        for item in view.items:
            product, balance = stock.get(item.product_id, (None, None))
            item.available = balance.available if balance is not None else None
            block = _block(item, product, balance)
            if block:
                item.blocked_reason = block[1]
    return view


def create_issue(db: Session, data: IssueInput, actor: User) -> int:
    ids = [item.product_id for item in data.items]
    products = {product.id: product for product in db.scalars(select(Product).join(
        InventoryBalance, InventoryBalance.product_id == Product.id,
    ).where(Product.id.in_(ids)))}
    if len(products) != len(ids):
        raise ApiError(409, "PRODUCT_UNAVAILABLE", "部分商品已不存在或没有库存档案")
    issue = InternalIssue(
        kind=data.kind, status="pending", note=data.note, created_by=actor.id, applicant_name=actor.display_name,
        items=[
            InternalIssueItem(
                product_id=item.product_id, sku=products[item.product_id].sku,
                product_name=products[item.product_id].name, base_unit=products[item.product_id].base_unit,
                quantity=item.quantity,
            )
            for item in data.items
        ],
    )
    db.add(issue)
    db.flush()
    audit(db, actor.id, "internal_issue.create", "internal_issue", issue.id,
          details={"kind": issue.kind, "items": len(issue.items)})
    return issue.id


def confirm_issue(db: Session, issue_id: int, actor: User) -> int:
    issue = get_issue(db, issue_id, actor.id, manager=True, lock=True)
    if issue.status == "posted":
        return issue.id
    if issue.status != "pending":
        raise ApiError(409, "ISSUE_STATE", "此单已取消，无法确认出库")
    locked = []
    for item in sorted(issue.items, key=lambda line: line.product_id):
        product, balance = lock_stock(db, item.product_id)
        block = _block(item, product, balance)
        if block:
            code, message = block
            raise ApiError(409, code, f"{item.product_name}：{message}", {"product_id": item.product_id})
        locked.append((item, balance))
    issue.status = "posted"
    issue.handled_at = utc_now()
    issue.handled_by = actor.id
    issue.handler_name = actor.display_name
    business_date = (issue.handled_at + timedelta(hours=8)).date()
    for item, balance in locked:
        record_movement(db, balance, issue.kind, -item.quantity, business_date, actor.id, internal_issue_item_id=item.id)
    audit(db, actor.id, "internal_issue.post", "internal_issue", issue.id, details={"kind": issue.kind})
    return issue.id


def cancel_issue(db: Session, issue_id: int, reason: str, actor: User, *, manager: bool) -> int:
    issue = get_issue(db, issue_id, actor.id, manager=manager, lock=True)
    if issue.status == "cancelled" and issue.cancel_reason == reason:
        return issue.id
    if issue.status != "pending":
        raise ApiError(409, "ISSUE_STATE", "只有待确认单据可以取消")
    issue.status = "cancelled"
    issue.handled_at = utc_now()
    issue.handled_by = actor.id
    issue.handler_name = actor.display_name
    issue.cancel_reason = reason
    audit(db, actor.id, "internal_issue.cancel", "internal_issue", issue.id, details={"reason": reason})
    return issue.id
