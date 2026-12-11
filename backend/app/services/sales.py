from datetime import timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, contains_eager, lazyload, selectinload

from app.api.common import ApiError, audit
from app.models import InventoryBalance, Product, StockAdjustmentItem
from app.sales_models import (
    SalesOrder, SalesOrderItem, SalesReturn, SalesReturnItem, SalesShipment, SalesShipmentItem,
    ShipmentCorrection, ShipmentCorrectionItem,
)
from app.sales_schemas import (
    CommonSalesProduct, CorrectionInput, CorrectionView, OrderClose, OrderConfirmation, OrderDetail, OrderInput,
    OrderSummary, OrderUpdate, ReturnInput, ReturnView, ShipmentInput, ShipmentPreviewLine, ShipmentView,
)
from app.services.inventory import lock_stock, record_movement
from app.services.security import utc_now
from app.services.transactions import check_business_date, current_business_date

FULFILLABLE = {"confirmed", "partial"}


def common_products(db: Session) -> list[CommonSalesProduct]:
    today = current_business_date()
    usage = (
        select(SalesOrderItem.product_id, func.count(func.distinct(SalesShipment.order_id)).label("order_count"),
               func.max(SalesShipment.business_date).label("last_shipped"))
        .select_from(SalesShipment)
        .join(SalesShipmentItem, SalesShipmentItem.shipment_id == SalesShipment.id)
        .join(SalesOrderItem, SalesOrderItem.id == SalesShipmentItem.order_item_id)
        .where(SalesShipment.business_date.between(today - timedelta(days=29), today),
               SalesShipmentItem.effective_quantity > SalesShipmentItem.returned_quantity)
        .group_by(SalesOrderItem.product_id)
        .subquery()
    )
    statement = (
        select(InventoryBalance, usage.c.order_count)
        .join(InventoryBalance.product)
        .join(usage, usage.c.product_id == Product.id)
        .options(contains_eager(InventoryBalance.product).joinedload(Product.category))
        .where(Product.active.is_(True))
        .order_by(usage.c.order_count.desc(), usage.c.last_shipped.desc(), Product.sku, Product.id)
        .limit(20)
    )
    return [CommonSalesProduct(balance=balance, order_count=count) for balance, count in db.execute(statement)]


def _order(db: Session, order_id: int, *, lock: bool = True) -> SalesOrder:
    order = db.get(SalesOrder, order_id, with_for_update=lock, populate_existing=lock)
    if order is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "销售单不存在")
    return order


def order_detail(db: Session, order_id: int) -> OrderDetail:
    order = _order(db, order_id, lock=False)
    shipments = db.scalars(select(SalesShipment).where(
        SalesShipment.order_id == order_id,
    ).options(selectinload(SalesShipment.items)).order_by(SalesShipment.id)).all()
    returns = db.scalars(select(SalesReturn).join(SalesShipment).where(
        SalesShipment.order_id == order_id,
    ).options(selectinload(SalesReturn.items)).order_by(SalesReturn.id)).all()
    corrections = db.scalars(select(ShipmentCorrection).join(SalesShipment).where(
        SalesShipment.order_id == order_id,
    ).options(selectinload(ShipmentCorrection.items)).order_by(ShipmentCorrection.id)).all()
    return OrderDetail(
        **OrderSummary.model_validate(order).model_dump(),
        shipments=[ShipmentView.model_validate(row) for row in shipments],
        returns=[ReturnView.model_validate(row) for row in returns],
        corrections=[CorrectionView.model_validate(row) for row in corrections],
    )


def _revision(order: SalesOrder, revision: int):
    if order.revision != revision:
        raise ApiError(409, "ORDER_UPDATED", "销售单已更新，请刷新后再操作")


def save_order(db: Session, data: OrderInput, actor_id: int, order_id: int | None = None) -> int:
    check_business_date(data.business_date)
    order = _order(db, order_id) if order_id is not None else SalesOrder(status="draft", created_by=actor_id)
    if order_id is not None:
        if order.status != "draft":
            raise ApiError(409, "ORDER_STATE", "只有草稿销售单可以编辑")
        if isinstance(data, OrderUpdate):
            _revision(order, data.revision)

    product_ids = [line.product_id for line in data.items]
    products = {
        product.id: product for product in db.scalars(
            select(Product).options(lazyload(Product.category)).where(Product.id.in_(product_ids)),
        )
    }
    items = []
    for line in data.items:
        product = products.get(line.product_id)
        if product is None or not product.active:
            raise ApiError(409, "PRODUCT_UNAVAILABLE", "销售商品不存在或已停用", {"product_id": line.product_id})
        items.append(SalesOrderItem(
            product_id=product.id, sku=product.sku, product_name=product.name, base_unit=product.base_unit,
            ordered_quantity=line.quantity, unit_price=line.unit_price,
        ))
    order.customer_name = data.customer_name
    order.business_date = data.business_date
    order.note = data.note
    if order_id is not None:
        order.revision += 1
        order.items.clear()
        db.flush()
    order.items = items
    db.add(order)
    db.flush()
    audit(db, actor_id, "sales.create" if order_id is None else "sales.update", "sales_order", order.id,
          details={"items": len(items)})
    return order.id


def confirm_order(db: Session, order_id: int, data: OrderConfirmation, actor_id: int) -> int:
    order = _order(db, order_id)
    _revision(order, data.revision)
    if order.status != "draft":
        raise ApiError(409, "ORDER_STATE", "只有草稿销售单可以确认")

    locked = []
    shortages = []
    for line in sorted(order.items, key=lambda item: item.product_id):
        product, balance = lock_stock(db, line.product_id)
        if not product.active:
            raise ApiError(409, "PRODUCT_UNAVAILABLE", f"{line.product_name} 已停用，销售单仍为草稿")
        if product.base_unit != line.base_unit:
            raise ApiError(409, "UNIT_CHANGED", f"{line.product_name} 的基础单位已变更，请重新保存草稿")
        if balance.pending_adjustment_id is not None or balance.available < line.ordered_quantity:
            shortages.append({
                "product_id": line.product_id, "sku": line.sku, "product_name": line.product_name,
                "base_unit": line.base_unit, "required": line.ordered_quantity, "available": balance.available,
                "pending_adjustment_id": balance.pending_adjustment_id,
            })
        locked.append((line, balance))
    if shortages:
        raise ApiError(409, "INSUFFICIENT_STOCK", "部分商品可售库存不足或有待处理差异，销售单仍为草稿", shortages)

    business_date = current_business_date()
    for line, balance in locked:
        line.reserved_quantity = line.ordered_quantity
        record_movement(db, balance, "sales_reserve", 0, business_date, actor_id,
                        reserved_delta=line.ordered_quantity, sales_order_item_id=line.id)
    order.status = "confirmed"
    order.confirmed_at = utc_now()
    order.revision += 1
    audit(db, actor_id, "sales.confirm", "sales_order", order.id, details={"items": len(locked)})
    return order.id


def _validate_reservation(line: SalesOrderItem, balance: InventoryBalance):
    if not _reservation_matches(line, balance):
        raise ApiError(409, "RESERVATION_MISMATCH", "销售单预留与库存不符，请核对流水",
                       {"product_id": line.product_id})


def _reservation_matches(line: SalesOrderItem, balance: InventoryBalance) -> bool:
    return line.reserved_quantity == line.remaining_quantity and balance.reserved >= line.reserved_quantity


def close_order(db: Session, order_id: int, data: OrderClose, actor_id: int) -> int:
    order = _order(db, order_id)
    _revision(order, data.revision)
    if order.status not in FULFILLABLE:
        raise ApiError(409, "ORDER_STATE", "当前销售单没有可以关闭的余量")
    closed = []
    business_date = current_business_date()
    for line in sorted(order.items, key=lambda item: item.product_id):
        if not line.remaining_quantity:
            continue
        _, balance = lock_stock(db, line.product_id)
        _validate_reservation(line, balance)
        released = line.reserved_quantity
        line.closed_quantity += released
        line.reserved_quantity = 0
        record_movement(db, balance, "sales_release", 0, business_date, actor_id,
                        reserved_delta=-released, sales_order_item_id=line.id)
        closed.append({"order_item_id": line.id, "quantity": released})
    order.status = "closed"
    order.closed_at = utc_now()
    order.close_reason = data.note
    order.revision += 1
    audit(db, actor_id, "sales.close", "sales_order", order.id, details={"note": data.note, "items": closed})
    return order.id


def _refresh_status(order: SalesOrder):
    if order.closed_at:
        order.status = "closed"
    elif all(line.remaining_quantity == 0 for line in order.items):
        order.status = "completed"
    elif any(line.shipped_quantity for line in order.items):
        order.status = "partial"
    else:
        order.status = "confirmed"
    order.revision += 1


def _check_physical_during_count(db: Session, balance: InventoryBalance, quantity: int):
    if balance.pending_adjustment_id is None:
        return
    delta = db.scalar(select(StockAdjustmentItem.quantity_delta).where(
        StockAdjustmentItem.adjustment_id == balance.pending_adjustment_id,
        StockAdjustmentItem.product_id == balance.product_id,
    ))
    if quantity > _shipping_stock(balance, delta):
        raise ApiError(409, "ADJUSTMENT_PENDING", "盘点实物不足以出库，请先处理库存差异",
                       {"product_id": balance.product_id})


def _shipping_stock(balance: InventoryBalance, delta: int | None) -> int:
    if balance.pending_adjustment_id is None:
        return balance.on_hand
    return 0 if delta is None else balance.on_hand + delta


def _shipment_pack_size(line: SalesOrderItem, product: Product) -> int | None:
    if line.base_unit in {"瓶", "包"} and product.base_unit == line.base_unit and product.purchase_unit == "箱":
        return product.pack_size
    return None


def shipment_preview(db: Session, order_id: int) -> list[ShipmentPreviewLine]:
    statement = (
        select(SalesOrder.status, SalesOrderItem, InventoryBalance, StockAdjustmentItem.quantity_delta, Product)
        .select_from(SalesOrder)
        .outerjoin(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
        .outerjoin(Product, Product.id == SalesOrderItem.product_id)
        .outerjoin(InventoryBalance, InventoryBalance.product_id == SalesOrderItem.product_id)
        .outerjoin(StockAdjustmentItem, and_(
            StockAdjustmentItem.adjustment_id == InventoryBalance.pending_adjustment_id,
            StockAdjustmentItem.product_id == InventoryBalance.product_id,
        ))
        .options(lazyload(Product.category))
        .where(SalesOrder.id == order_id)
        .order_by(SalesOrderItem.id)
    )
    rows = db.execute(statement).all()
    if not rows:
        raise ApiError(404, "ORDER_NOT_FOUND", "销售单不存在")

    preview = []
    for status, line, balance, delta, product in rows:
        if status not in FULFILLABLE or line is None or line.remaining_quantity <= 0:
            continue
        limit = 0
        note = None
        if balance is None:
            note = "缺少库存余额，请核对后出库"
        elif not _reservation_matches(line, balance):
            note = "本单预留与库存不符，请核对库存流水"
        else:
            limit = max(0, min(line.reserved_quantity, _shipping_stock(balance, delta)))
            if balance.pending_adjustment_id is not None:
                note = f"盘点差异待处理，本次最多可发 {limit} {line.base_unit}"
            elif limit < line.remaining_quantity:
                note = f"当前账面库存不足，本次最多可发 {limit} {line.base_unit}"
        preview.append(ShipmentPreviewLine(
            order_item_id=line.id, sku=line.sku, product_name=line.product_name, base_unit=line.base_unit,
            remaining_quantity=line.remaining_quantity, on_hand=balance.on_hand if balance is not None else None,
            shippable_quantity=limit, stock_note=note, pack_size=_shipment_pack_size(line, product),
        ))
    return preview


def ship(db: Session, order_id: int, data: ShipmentInput, actor_id: int) -> int:
    order = _order(db, order_id)
    if order.status not in FULFILLABLE:
        raise ApiError(409, "ORDER_STATE", "当前销售单不可出库")
    check_business_date(data.business_date, order.business_date)
    order_items = {line.id: line for line in order.items}
    batches = []
    for item in data.items:
        line = order_items.get(item.order_item_id)
        if line is None:
            raise ApiError(409, "ORDER_ITEM_MISMATCH", "出库明细必须属于本销售单")
        if item.quantity > line.reserved_quantity:
            raise ApiError(409, "OVER_SHIPMENT", f"{line.product_name} 的出库数量超过该单待发预留")
        batches.append((line, item))
    shipment = SalesShipment(order_id=order.id, business_date=data.business_date, note=data.note, created_by=actor_id)
    db.add(shipment)
    for line, item_input in sorted(batches, key=lambda entry: entry[0].product_id):
        product, balance = lock_stock(db, line.product_id)
        pack = item_input.packaging
        if pack and pack.pack_size != _shipment_pack_size(line, product):
            raise ApiError(409, "PACKAGING_CHANGED", f"{line.product_name} 的箱规已变化，请重新核对实发数量",
                           {"order_item_id": line.id})
        quantity = item_input.quantity
        _validate_reservation(line, balance)
        _check_physical_during_count(db, balance, quantity)
        line.shipped_quantity += quantity
        line.reserved_quantity -= quantity
        item = SalesShipmentItem(
            order_item_id=line.id, quantity=quantity, effective_quantity=quantity,
            amount=line.unit_price * quantity,
        )
        shipment.items.append(item)
        db.flush()
        record_movement(db, balance, "sales_shipment", -quantity, data.business_date, actor_id,
                        reserved_delta=-quantity, sales_shipment_item_id=item.id)
    _refresh_status(order)
    audit(db, actor_id, "sales.ship", "sales_shipment", shipment.id,
          details={"order_id": order.id, "items": len(batches)})
    return shipment.id


def _shipment_sources(db: Session, shipment_id: int, items):
    order_id = db.scalar(select(SalesShipment.order_id).where(SalesShipment.id == shipment_id))
    if order_id is None:
        raise ApiError(404, "SHIPMENT_NOT_FOUND", "原出库单不存在")
    order = _order(db, order_id)
    shipment = db.get(SalesShipment, shipment_id, populate_existing=True)
    originals = {line.id: line for line in shipment.items}
    order_items = {line.id: line for line in order.items}
    rows = []
    for input_line in items:
        source = originals.get(input_line.shipment_item_id)
        if source is None:
            raise ApiError(409, "SHIPMENT_ITEM_MISMATCH", "来源明细必须属于所选出库单")
        rows.append((order_items[source.order_item_id], source, input_line))
    return order, shipment, sorted(rows, key=lambda entry: entry[0].product_id)


def return_sales(db: Session, data: ReturnInput, actor_id: int) -> int:
    order, shipment, rows = _shipment_sources(db, data.shipment_id, data.items)
    check_business_date(data.business_date, shipment.business_date)
    document = SalesReturn(
        shipment_id=shipment.id, business_date=data.business_date, note=data.note, created_by=actor_id,
    )
    db.add(document)
    for line, source, request in rows:
        if source.returned_quantity + request.quantity > source.effective_quantity:
            raise ApiError(409, "OVER_RETURN", f"{line.product_name} 的退货数量超过该批剩余可退数量")
        source.returned_quantity += request.quantity
        line.returned_quantity += request.quantity
        item = SalesReturnItem(
            shipment_item_id=source.id, quantity=request.quantity,
            restocked_quantity=request.restocked_quantity, damage_reason=request.damage_reason,
            amount=line.unit_price * request.quantity,
        )
        document.items.append(item)
        if request.restocked_quantity:
            _, balance = lock_stock(db, line.product_id)
            db.flush()
            record_movement(db, balance, "sales_return", request.restocked_quantity, data.business_date, actor_id,
                            sales_return_item_id=item.id)
    db.flush()
    order.revision += 1
    audit(db, actor_id, "sales.return", "sales_return", document.id,
          details={"order_id": order.id, "shipment_id": shipment.id, "note": data.note})
    return document.id


def correct_shipment(db: Session, shipment_id: int, data: CorrectionInput, actor_id: int) -> int:
    order, shipment, rows = _shipment_sources(db, shipment_id, data.items)
    document = ShipmentCorrection(
        shipment_id=shipment.id, business_date=shipment.business_date, note=data.note, created_by=actor_id,
    )
    db.add(document)
    for line, source, request in rows:
        delta = request.quantity_delta
        corrected_shipped = line.shipped_quantity + delta
        if source.effective_quantity + delta < source.returned_quantity:
            raise ApiError(409, "CORRECTION_BELOW_RETURN", f"{line.product_name} 的更正会使实发低于累计已退数量")
        if corrected_shipped > line.ordered_quantity:
            raise ApiError(409, "OVER_SHIPMENT", f"{line.product_name} 的更正会使实发超过订购数量")
        _, balance = lock_stock(db, line.product_id)
        if delta > 0:
            _check_physical_during_count(db, balance, delta)
        reserved_delta = 0
        if order.closed_at is not None:
            line.closed_quantity = line.ordered_quantity - corrected_shipped
        else:
            _validate_reservation(line, balance)
            reserved_delta = -delta
            line.reserved_quantity += reserved_delta
        source.effective_quantity += delta
        line.shipped_quantity = corrected_shipped
        item = ShipmentCorrectionItem(
            shipment_item_id=source.id, quantity_delta=delta, amount_delta=line.unit_price * delta,
        )
        document.items.append(item)
        db.flush()
        record_movement(db, balance, "shipment_correction", -delta, shipment.business_date, actor_id,
                        reserved_delta=reserved_delta, shipment_correction_item_id=item.id)
    _refresh_status(order)
    audit(db, actor_id, "sales.correct", "shipment_correction", document.id,
          details={"order_id": order.id, "shipment_id": shipment.id, "note": data.note})
    return document.id
