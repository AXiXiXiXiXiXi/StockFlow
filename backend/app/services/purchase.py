from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session, lazyload, selectinload

from app.api.common import ApiError, audit
from app.models import Product, Supplier
from app.purchase_models import (
    PurchaseOrder, PurchaseOrderItem, PurchaseReceipt, PurchaseReceiptItem,
    PurchaseReturn, PurchaseReturnItem, ReceiptCorrection, ReceiptCorrectionItem,
)
from app.purchase_schemas import (
    CorrectionInput, CorrectionView, DraftCopyPreview, DraftCopyProduct, OrderDetail, OrderInput,
    OrderPackaging, OrderSummary, OrderUpdate,
    PurchaseClose, PurchaseConfirm, ReceiptInput, ReceiptView, ReturnInput, ReturnView,
)
from app.services.inventory import lock_stock, record_movement
from app.services.security import utc_now
from app.services.transactions import check_business_date

RECEIVABLE = {"confirmed", "partial"}
COPYABLE = {"completed", "closed"}
CENT = Decimal("0.01")


def _order(db: Session, order_id: int, *, lock: bool = True) -> PurchaseOrder:
    order = db.get(PurchaseOrder, order_id, with_for_update=lock, populate_existing=lock)
    if order is None:
        raise ApiError(404, "ORDER_NOT_FOUND", "采购单不存在")
    return order


def order_detail(db: Session, order_id: int) -> OrderDetail:
    order = _order(db, order_id, lock=False)
    receipts = db.scalars(select(PurchaseReceipt).where(
        PurchaseReceipt.order_id == order_id,
    ).options(selectinload(PurchaseReceipt.items)).order_by(PurchaseReceipt.id)).all()
    returns = db.scalars(select(PurchaseReturn).join(PurchaseReceipt).where(
        PurchaseReceipt.order_id == order_id,
    ).options(selectinload(PurchaseReturn.items)).order_by(PurchaseReturn.id)).all()
    corrections = db.scalars(select(ReceiptCorrection).join(PurchaseReceipt).where(
        PurchaseReceipt.order_id == order_id,
    ).options(selectinload(ReceiptCorrection.items)).order_by(ReceiptCorrection.id)).all()
    return OrderDetail(
        **OrderSummary.model_validate(order).model_dump(),
        receipts=[ReceiptView.model_validate(row) for row in receipts],
        returns=[ReturnView.model_validate(row) for row in returns],
        corrections=[CorrectionView.model_validate(row) for row in corrections],
    )


def draft_copy_preview(db: Session, order_id: int) -> DraftCopyPreview:
    order = _order(db, order_id, lock=False)
    if order.status not in COPYABLE:
        raise ApiError(409, "ORDER_STATE", "只有已完成或已关闭的采购单可以用来新建草稿")
    supplier = db.get(Supplier, order.supplier_id)
    products = db.scalars(select(Product).options(lazyload(Product.category)).where(
        Product.id.in_([line.product_id for line in order.items]), Product.active.is_(True),
    ))
    return DraftCopyPreview(
        number=order.number, supplier_name=order.supplier_name,
        supplier=supplier if supplier is not None and supplier.active else None, items=order.items,
        products=[DraftCopyProduct.model_validate(product, from_attributes=True) for product in products],
    )


def _supplier(db: Session, supplier_id: int) -> Supplier:
    supplier = db.get(Supplier, supplier_id, with_for_update=True, populate_existing=True)
    if supplier is None or not supplier.active:
        raise ApiError(409, "SUPPLIER_UNAVAILABLE", "采购供应商不存在或已停用")
    return supplier


def _product(db: Session, product_id: int) -> Product:
    product = db.get(
        Product, product_id, with_for_update=True, populate_existing=True,
        options=[lazyload(Product.category)],
    )
    if not product or not product.active:
        raise ApiError(409, "PRODUCT_UNAVAILABLE", "采购商品不存在或已停用", {"product_id": product_id})
    return product


def _revision(order: PurchaseOrder, revision: int):
    if order.revision != revision:
        raise ApiError(409, "ORDER_UPDATED", "单据已更新，请刷新后再操作")


def save_order(db: Session, data: OrderInput, actor_id: int, order_id: int | None = None) -> int:
    check_business_date(data.business_date)
    order = _order(db, order_id) if order_id is not None else PurchaseOrder(status="draft", created_by=actor_id)
    if order_id is not None:
        if order.status != "draft":
            raise ApiError(409, "ORDER_STATE", "只有草稿采购单可以编辑")
        if isinstance(data, OrderUpdate):
            _revision(order, data.revision)
    supplier = _supplier(db, data.supplier_id)
    previous = {item.product_id: item for item in order.items}
    products = {
        item.product_id: _product(db, item.product_id)
        for item in sorted(data.items, key=lambda item: item.product_id)
    }
    items = []
    for item in data.items:
        product = products[item.product_id]
        old_line = previous.get(product.id)
        snapshot = old_line if old_line and old_line.base_unit == product.base_unit else product
        if item.expected_packaging is not None:
            packaging = OrderPackaging.model_validate(snapshot, from_attributes=True)
            if item.expected_packaging != packaging:
                raise ApiError(409, "PACKAGING_CHANGED", f"{product.name} 的包装已更新，请核对数量和单价", {
                    "product_id": product.id, "packaging": packaging.model_dump(),
                })
        ordered_quantity = item.packages * snapshot.pack_size
        if ordered_quantity > 999_999_999:
            raise ApiError(422, "QUANTITY_TOO_LARGE", f"{product.name} 换算后的订购数量超出支持范围")
        items.append(PurchaseOrderItem(
            product_id=product.id, sku=product.sku, product_name=product.name,
            base_unit=snapshot.base_unit, purchase_unit=snapshot.purchase_unit, pack_size=snapshot.pack_size,
            packages=item.packages, ordered_quantity=ordered_quantity, unit_price=item.unit_price,
        ))
    order.supplier_id = supplier.id
    order.supplier_name = supplier.name
    order.business_date = data.business_date
    order.note = data.note
    if order_id is not None:
        order.revision += 1
        order.items.clear()
        db.flush()
    order.items = items
    db.add(order)
    db.flush()
    audit(db, actor_id, "purchase.create" if order_id is None else "purchase.update", "purchase_order",
          order.id, details={"supplier_id": supplier.id, "items": len(items)})
    return order.id


def confirm_order(db: Session, order_id: int, data: PurchaseConfirm, actor_id: int) -> int:
    order = _order(db, order_id)
    _revision(order, data.revision)
    if order.status != "draft":
        raise ApiError(409, "ORDER_STATE", "只有草稿采购单可以确认")
    _supplier(db, order.supplier_id)
    for line in sorted(order.items, key=lambda line: line.product_id):
        product = _product(db, line.product_id)
        if product.base_unit != line.base_unit:
            raise ApiError(409, "UNIT_CHANGED", f"{line.product_name} 的基础单位已变更，请重新保存草稿")
    order.status = "confirmed"
    order.confirmed_at = utc_now()
    order.revision += 1
    audit(db, actor_id, "purchase.confirm", "purchase_order", order.id)
    return order.id


def close_order(db: Session, order_id: int, data: PurchaseClose, actor_id: int) -> int:
    order = _order(db, order_id)
    _revision(order, data.revision)
    if order.status not in RECEIVABLE:
        raise ApiError(409, "ORDER_STATE", "当前采购单没有可以关闭的余量")
    closed = []
    for line in order.items:
        line.closed_quantity = line.remaining_quantity
        if line.closed_quantity:
            closed.append({"order_item_id": line.id, "quantity": line.closed_quantity})
    order.status = "closed"
    order.closed_at = utc_now()
    order.close_reason = data.note
    order.revision += 1
    audit(db, actor_id, "purchase.close", "purchase_order", order.id,
          details={"note": data.note, "items": closed})
    return order.id


def _amount(line: PurchaseOrderItem, quantity: int) -> Decimal:
    return (line.unit_price * quantity / line.pack_size).quantize(CENT, rounding=ROUND_HALF_UP)


def _refresh_status(order: PurchaseOrder):
    if order.closed_at:
        order.status = "closed"
    elif all(line.remaining_quantity == 0 for line in order.items):
        order.status = "completed"
    elif any(line.received_quantity for line in order.items):
        order.status = "partial"
    else:
        order.status = "confirmed"
    order.revision += 1


def receive(db: Session, order_id: int, data: ReceiptInput, actor_id: int) -> int:
    order = _order(db, order_id)
    if order.status not in RECEIVABLE:
        raise ApiError(409, "ORDER_STATE", "当前采购单不可入库")
    if data.revision is not None:
        _revision(order, data.revision)
    check_business_date(data.business_date, order.business_date)
    order_items = {line.id: line for line in order.items}
    receipts = []
    for item in data.items:
        line = order_items.get(item.order_item_id)
        if line is None:
            raise ApiError(409, "ORDER_ITEM_MISMATCH", "收货明细必须属于本采购单")
        quantity = item.quantity * line.pack_size if item.unit == "purchase" else item.quantity
        if quantity > line.remaining_quantity:
            raise ApiError(409, "OVER_RECEIPT", f"{line.product_name} 的收货数量超过待收数量")
        receipts.append((line, item, quantity))
    receipt = PurchaseReceipt(order_id=order.id, business_date=data.business_date, note=data.note, created_by=actor_id)
    db.add(receipt)
    for line, item, quantity in sorted(receipts, key=lambda entry: entry[0].product_id):
        _, balance = lock_stock(db, line.product_id)
        line.received_quantity += quantity
        amount = _amount(line, line.received_quantity) - line.received_amount
        line.received_amount += amount
        receipt_line = PurchaseReceiptItem(
            order_item_id=line.id, quantity=quantity, effective_quantity=quantity,
            input_quantity=item.quantity, input_unit=line.purchase_unit if item.unit == "purchase" else line.base_unit,
            amount=amount,
        )
        receipt.items.append(receipt_line)
        db.flush()
        record_movement(db, balance, "purchase_receipt", quantity, data.business_date, actor_id,
                        purchase_receipt_item_id=receipt_line.id)
    _refresh_status(order)
    audit(db, actor_id, "purchase.receive", "purchase_receipt", receipt.id,
          details={"order_id": order.id, "items": len(receipts)})
    return receipt.id


def _receipt_sources(db: Session, receipt_id: int, items):
    order_id = db.scalar(select(PurchaseReceipt.order_id).where(PurchaseReceipt.id == receipt_id))
    if order_id is None:
        raise ApiError(404, "RECEIPT_NOT_FOUND", "原入库单不存在")
    order = _order(db, order_id)
    receipt = db.get(PurchaseReceipt, receipt_id, populate_existing=True)
    sources = {line.id: line for line in receipt.items}
    order_items = {line.id: line for line in order.items}
    rows = []
    for input_line in items:
        source = sources.get(input_line.receipt_item_id)
        if source is None:
            raise ApiError(409, "RECEIPT_ITEM_MISMATCH", "来源明细必须属于所选入库单")
        rows.append((order_items[source.order_item_id], source, input_line))
    return order, receipt, sorted(rows, key=lambda entry: entry[0].product_id)


def return_purchase(db: Session, data: ReturnInput, actor_id: int) -> int:
    order, receipt, rows = _receipt_sources(db, data.receipt_id, data.items)
    check_business_date(data.business_date, receipt.business_date)
    document = PurchaseReturn(
        receipt_id=receipt.id, business_date=data.business_date, note=data.note, created_by=actor_id,
    )
    db.add(document)
    for line, source, requested in rows:
        quantity = requested.quantity
        if source.returned_quantity + quantity > source.effective_quantity:
            raise ApiError(409, "OVER_RETURN", f"{line.product_name} 的退货数量超过该批剩余可退数量")
        _, balance = lock_stock(db, line.product_id)
        source.returned_quantity += quantity
        line.returned_quantity += quantity
        amount = _amount(line, line.returned_quantity) - line.returned_amount
        line.returned_amount += amount
        item = PurchaseReturnItem(receipt_item_id=source.id, quantity=quantity, amount=amount)
        document.items.append(item)
        db.flush()
        record_movement(db, balance, "purchase_return", -quantity, data.business_date, actor_id,
                        purchase_return_item_id=item.id)
    order.revision += 1
    audit(db, actor_id, "purchase.return", "purchase_return", document.id,
          details={"order_id": order.id, "receipt_id": receipt.id, "note": data.note})
    return document.id


def correct_receipt(db: Session, receipt_id: int, data: CorrectionInput, actor_id: int) -> int:
    order, receipt, rows = _receipt_sources(db, receipt_id, data.items)
    document = ReceiptCorrection(
        receipt_id=receipt.id, business_date=receipt.business_date, note=data.note, created_by=actor_id,
    )
    db.add(document)
    for line, source, requested in rows:
        delta = requested.quantity_delta
        corrected_received = line.received_quantity + delta
        if source.effective_quantity + delta < source.returned_quantity:
            raise ApiError(409, "CORRECTION_BELOW_RETURN", f"{line.product_name} 的更正会使实收低于累计已退数量")
        if corrected_received > line.ordered_quantity:
            raise ApiError(409, "OVER_RECEIPT", f"{line.product_name} 的更正会使实收超过订购数量")
        _, balance = lock_stock(db, line.product_id)
        source.effective_quantity += delta
        line.received_quantity = corrected_received
        if order.closed_at:
            line.closed_quantity = line.ordered_quantity - corrected_received
        amount_delta = _amount(line, corrected_received) - line.received_amount
        line.received_amount += amount_delta
        item = ReceiptCorrectionItem(
            receipt_item_id=source.id, quantity_delta=delta, amount_delta=amount_delta,
        )
        document.items.append(item)
        db.flush()
        record_movement(db, balance, "receipt_correction", delta, receipt.business_date, actor_id,
                        receipt_correction_item_id=item.id)
    _refresh_status(order)
    audit(db, actor_id, "purchase.correct", "receipt_correction", document.id,
          details={"order_id": order.id, "receipt_id": receipt.id, "note": data.note})
    return document.id
