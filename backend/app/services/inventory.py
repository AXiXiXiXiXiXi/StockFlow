from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, lazyload

from app.api.common import ApiError, audit
from app.models import InventoryBalance, InventoryMovement, Product, StockAdjustment, StockAdjustmentItem
from app.sales_models import SalesOrder, SalesOrderItem
from app.schemas import AdjustmentLinePreview, AdjustmentOrderReservation, AdjustmentView, OpeningStock, StockChange
from app.services.security import utc_now
from app.services.transactions import check_business_date, fingerprint


def lock_stock(db: Session, product_id: int) -> tuple[Product, InventoryBalance]:
    product = db.get(
        Product, product_id, with_for_update=True, populate_existing=True,
        options=[lazyload(Product.category)],
    )
    if product is None:
        raise ApiError(409, "PRODUCT_UNAVAILABLE", "商品不存在", {"product_id": product_id})
    balance = db.get(InventoryBalance, product_id, with_for_update=True, populate_existing=True)
    if balance is None:
        raise ApiError(409, "MISSING_BALANCE", f"{product.name} 缺少库存余额")
    return product, balance


def has_stock_history(db: Session, product_id: int) -> bool:
    statement = select(InventoryMovement.id).where(InventoryMovement.product_id == product_id).limit(1)
    return db.scalar(statement) is not None


def record_movement(
    db: Session, balance: InventoryBalance, kind: str, delta: int,
    business_date: date, actor_id: int, *, reserved_delta: int = 0, **source,
):
    next_on_hand = balance.on_hand + delta
    next_reserved = balance.reserved + reserved_delta
    if next_reserved < 0:
        raise ApiError(409, "RESERVATION_MISMATCH", "库存预留不足，请核对订单与库存流水")
    if next_on_hand < next_reserved:
        raise ApiError(409, "STOCK_SHORTAGE", "当前可售库存不足以扣减该数量", {
            "product_id": balance.product_id, "available": balance.available,
        })
    balance.on_hand = next_on_hand
    balance.reserved = next_reserved
    db.add(InventoryMovement(
        product_id=balance.product_id, kind=kind, quantity_delta=delta, reserved_delta=reserved_delta,
        on_hand_after=balance.on_hand, reserved_after=balance.reserved, business_date=business_date,
        actor_id=actor_id, **source,
    ))


def _existing(db: Session, actor_id: int, key: str, signature: str):
    document = db.scalar(select(StockAdjustment).where(
        StockAdjustment.created_by == actor_id, StockAdjustment.idempotency_key == key,
    ))
    if document and document.request_digest != signature:
        raise ApiError(409, "REPEATED_KEY", "该提交标识已用于另一笔库存单据")
    return document


def adjustment_conflict():
    return select(StockAdjustmentItem.id).join(
        InventoryBalance, InventoryBalance.product_id == StockAdjustmentItem.product_id,
    ).where(
        StockAdjustmentItem.adjustment_id == StockAdjustment.id,
        InventoryBalance.reserved > 0,
        InventoryBalance.on_hand + StockAdjustmentItem.quantity_delta < InventoryBalance.reserved,
    ).exists()


def adjustment_details(db: Session, document: StockAdjustment, *, include_orders: bool):
    view = AdjustmentView.model_validate(document)
    if document.status != "pending":
        return view
    balances = {balance.product_id: balance for balance in db.scalars(select(InventoryBalance).where(
        InventoryBalance.product_id.in_([line.product_id for line in document.items])
    ))}
    for line in document.items:
        balance = balances[line.product_id]
        projected = balance.on_hand + line.quantity_delta
        view.preview.append(AdjustmentLinePreview(
            product_id=line.product_id, on_hand=balance.on_hand, reserved=balance.reserved,
            projected_on_hand=projected, reservation_gap=max(0, balance.reserved - max(0, projected)), orders=[],
        ))
    conflicts = {line.product_id: line for line in view.preview if line.reservation_gap}
    if include_orders and conflicts:
        rows = db.execute(select(
            SalesOrder.id, SalesOrder.customer_name, SalesOrderItem.product_id, SalesOrderItem.reserved_quantity,
        ).join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id).where(
            SalesOrderItem.product_id.in_(conflicts), SalesOrderItem.reserved_quantity > 0,
            SalesOrder.status.in_(("confirmed", "partial")),
        ).order_by(SalesOrder.business_date, SalesOrder.id))
        for order_id, customer_name, product_id, quantity in rows:
            conflicts[product_id].orders.append(AdjustmentOrderReservation(
                order_id=order_id, order_number=f"SO-{order_id:06d}", customer_name=customer_name, quantity=quantity,
            ))
    view.next_action = "coordinate" if conflicts else "review"
    view.can_post = all(
        line.projected_on_hand >= line.reserved
        and balances[line.product_id].pending_adjustment_id in (None, document.id)
        for line in view.preview
    )
    return view


def _record(db: Session, data: OpeningStock | StockChange, actor_id: int, key: str, signature: str):
    existing = _existing(db, actor_id, key, signature)
    if existing:
        return AdjustmentView.model_validate(existing), False

    opening = isinstance(data, OpeningStock)
    kind = "opening" if opening else "adjustment"
    document = StockAdjustment(
        kind=kind, business_date=data.business_date, note=data.note,
        created_by=actor_id, idempotency_key=key, request_digest=signature,
    )
    db.add(document)
    db.flush()

    locked = []
    lines = []
    pending = False
    for item in sorted(data.items, key=lambda item: item.product_id):
        product, balance = lock_stock(db, item.product_id)
        if opening and not product.active:
            raise ApiError(409, "PRODUCT_UNAVAILABLE", "期初商品已停用", {"product_id": product.id})
        if balance.pending_adjustment_id is not None:
            raise ApiError(409, "ADJUSTMENT_PENDING", f"{product.name} 已有待处理的库存调整")
        if opening and (balance.opened_at or balance.on_hand or balance.reserved or has_stock_history(db, product.id)):
            raise ApiError(409, "ALREADY_OPENED", f"{product.name} 已建立库存记录",
                           {"product_id": item.product_id, "sku": product.sku})
        book = counted = None
        if opening:
            delta = item.quantity
        elif item.counted_quantity is not None:
            book, counted = item.expected_on_hand, item.counted_quantity
            if balance.on_hand != book:
                raise ApiError(409, "STOCK_COUNT_CHANGED", f"{product.name} 的账面库存已变化，请刷新并复盘", {
                    "product_id": product.id, "on_hand": balance.on_hand,
                })
            delta = counted - book
        else:
            delta = item.quantity_delta
        if balance.on_hand + delta < 0:
            raise ApiError(409, "INVALID_STOCK_DELTA", f"{product.name} 的盘点差额会令实物库存低于零")
        pending |= balance.on_hand + delta < balance.reserved
        locked.append((balance, delta))
        lines.append(StockAdjustmentItem(
            product_id=balance.product_id, quantity_delta=delta, book_quantity_at_count=book, counted_quantity=counted,
        ))

    document.items = lines
    db.flush()
    if pending:
        document.status = "pending"
        for balance, delta in locked:
            if delta < 0:
                balance.pending_adjustment_id = document.id
    else:
        _apply_adjustment(db, document, [balance for balance, _ in locked], actor_id)
    audit(db, actor_id, f"inventory.{kind}", "stock_adjustment", document.id,
          details={"items": len(data.items), "business_date": data.business_date.isoformat(),
                   "note": data.note, "status": document.status})
    db.commit()
    return AdjustmentView.model_validate(document), True


def _apply_adjustment(db: Session, document: StockAdjustment, balances: list[InventoryBalance], actor_id: int):
    balance_by_product = {balance.product_id: balance for balance in balances}
    document.status = "posted"
    document.posted_at = utc_now()
    document.posted_by = actor_id
    for line in document.items:
        balance = balance_by_product[line.product_id]
        record_movement(db, balance, document.kind, line.quantity_delta, document.business_date, actor_id,
                        adjustment_item_id=line.id)
        if document.kind == "opening":
            balance.opened_at = document.posted_at
        if balance.pending_adjustment_id == document.id:
            balance.pending_adjustment_id = None


def post_stock(db: Session, data: OpeningStock | StockChange, actor_id: int):
    check_business_date(data.business_date)
    key = str(data.idempotency_key)
    request = data.model_dump(mode="json", exclude={"idempotency_key", "items"})
    if isinstance(data, OpeningStock):
        request["items"] = sorted((row.product_id, row.quantity) for row in data.items)
    else:
        request["items"] = sorted(
            (row.product_id, row.quantity_delta) if row.counted_quantity is None
            else (row.product_id, row.expected_on_hand, row.counted_quantity)
            for row in data.items
        )
        request["kind"] = "adjustment"
    signature = fingerprint(request)

    for attempt in range(3):
        try:
            return _record(db, data, actor_id, key, signature)
        except IntegrityError:
            db.rollback()
            existing = _existing(db, actor_id, key, signature)
            if existing:
                return AdjustmentView.model_validate(existing), False
            raise
        except OperationalError as error:
            db.rollback()
            if not error.orig.args or error.orig.args[0] not in {1205, 1213}:
                raise
            if attempt == 2:
                raise ApiError(409, "INVENTORY_BUSY", "库存正在处理，请用原单重试") from None
        except ApiError:
            db.rollback()
            raise


def resolve_adjustment(db: Session, document_id: int, actor_id: int, *, cancel_reason: str | None = None):
    document = db.get(StockAdjustment, document_id, with_for_update=True, populate_existing=True)
    if not document or document.kind != "adjustment":
        raise ApiError(404, "NOT_FOUND", "库存调整单不存在")
    target_status = "cancelled" if cancel_reason else "posted"
    if document.status == target_status:
        if cancel_reason and document.cancel_reason != cancel_reason:
            raise ApiError(409, "ADJUSTMENT_STATE", "此调整单已按先前填写的原因取消")
        return AdjustmentView.model_validate(document)
    if document.status != "pending":
        raise ApiError(409, "ADJUSTMENT_STATE", "当前状态不能执行此操作")

    balances = [
        lock_stock(db, line.product_id)[1]
        for line in sorted(document.items, key=lambda line: line.product_id)
    ]
    if cancel_reason:
        document.status = "cancelled"
        document.cancel_reason = cancel_reason
        for balance in balances:
            if balance.pending_adjustment_id == document.id:
                balance.pending_adjustment_id = None
    else:
        if any(balance.pending_adjustment_id not in {None, document.id} for balance in balances):
            raise ApiError(409, "ADJUSTMENT_PENDING", "存在其他待处理库存调整")
        balance_by_product = {balance.product_id: balance for balance in balances}
        shortages = []
        for line in document.items:
            balance = balance_by_product[line.product_id]
            projected = balance.on_hand + line.quantity_delta
            if projected < balance.reserved:
                shortages.append({"product_id": line.product_id, "projected_on_hand": projected, "reserved": balance.reserved})
        if shortages:
            raise ApiError(409, "STOCK_SHORTAGE", "预计库存不足以覆盖预留，请先处理差异再入账", shortages)
        _apply_adjustment(db, document, balances, actor_id)
    audit(db, actor_id, f"inventory.adjustment.{target_status}", "stock_adjustment", document.id,
          details={"reason": cancel_reason})
    db.commit()
    return AdjustmentView.model_validate(document)
