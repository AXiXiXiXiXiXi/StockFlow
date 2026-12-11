from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import String, case, cast, func, literal, select, union_all
from sqlalchemy.orm import Session

from app.api.common import ApiError
from app.models import Category, Product
from app.purchase_models import (
    PurchaseOrderItem, PurchaseReceipt, PurchaseReceiptItem, PurchaseReturn, PurchaseReturnItem,
    ReceiptCorrection, ReceiptCorrectionItem,
)
from app.sales_models import (
    SalesOrderItem, SalesReturn, SalesReturnItem, SalesShipment, SalesShipmentItem,
    ShipmentCorrection, ShipmentCorrectionItem,
)
from app.services.transactions import current_business_date

SALES_POSTINGS = ("sales_shipment", "shipment_correction")
PURCHASE_POSTINGS = ("purchase_receipt", "receipt_correction")
AMOUNT_FIELDS = ("sales_amount", "sales_return_amount", "purchase_amount", "purchase_return_amount")
QUANTITY_FIELDS = ("shipped_quantity", "sales_return_quantity", "received_quantity", "purchase_return_quantity")


def report_period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = current_business_date()
    end = date_to or today
    start = date_from or end - timedelta(days=min(6, end.toordinal() - 1))
    if start > end or end > today:
        raise ApiError(422, "REPORT_DATES", "统计起始日期应早于或等于结束日期，且结束日期不能晚于今天")
    if (end - start).days >= 366:
        raise ApiError(422, "REPORT_DATES", "每次最多查询 366 天")
    return start, end


def _posting(kind, side, header, line, order_line, order_id, quantity, amount, original_id):
    return select(
        literal(kind).label("kind"), literal(side).label("order_type"),
        order_id.label("order_id"), header.id.label("document_id"), original_id.label("original_document_id"),
        line.id.label("line_id"), header.business_date.label("business_date"), header.created_at.label("posted_at"),
        order_line.product_id.label("product_id"), order_line.sku.label("sku"),
        order_line.product_name.label("product_name"), order_line.base_unit.label("base_unit"),
        quantity.label("quantity"), amount.label("amount"), header.note.label("note"),
    ).select_from(header)


def transaction_events(start: date, end: date):
    shipments = _posting(
        "sales_shipment", "sales", SalesShipment, SalesShipmentItem, SalesOrderItem,
        SalesShipment.order_id, SalesShipmentItem.quantity, SalesShipmentItem.amount, SalesShipment.id,
    ).join(SalesShipmentItem).join(SalesOrderItem).where(SalesShipment.business_date.between(start, end))
    sales_returns = _posting(
        "sales_return", "sales", SalesReturn, SalesReturnItem, SalesOrderItem,
        SalesShipment.order_id, SalesReturnItem.quantity, SalesReturnItem.amount, SalesShipment.id,
    ).join(SalesReturnItem).join(SalesShipmentItem).join(SalesOrderItem, SalesOrderItem.id == SalesShipmentItem.order_item_id
    ).join(SalesShipment, SalesShipment.id == SalesReturn.shipment_id).where(SalesReturn.business_date.between(start, end))
    sales_corrections = _posting(
        "shipment_correction", "sales", ShipmentCorrection, ShipmentCorrectionItem, SalesOrderItem,
        SalesShipment.order_id, ShipmentCorrectionItem.quantity_delta, ShipmentCorrectionItem.amount_delta, SalesShipment.id,
    ).join(ShipmentCorrectionItem).join(SalesShipmentItem).join(SalesOrderItem, SalesOrderItem.id == SalesShipmentItem.order_item_id
    ).join(SalesShipment, SalesShipment.id == ShipmentCorrection.shipment_id).where(ShipmentCorrection.business_date.between(start, end))

    receipts = _posting(
        "purchase_receipt", "purchase", PurchaseReceipt, PurchaseReceiptItem, PurchaseOrderItem,
        PurchaseReceipt.order_id, PurchaseReceiptItem.quantity, PurchaseReceiptItem.amount, PurchaseReceipt.id,
    ).join(PurchaseReceiptItem).join(PurchaseOrderItem).where(PurchaseReceipt.business_date.between(start, end))
    purchase_returns = _posting(
        "purchase_return", "purchase", PurchaseReturn, PurchaseReturnItem, PurchaseOrderItem,
        PurchaseReceipt.order_id, PurchaseReturnItem.quantity, PurchaseReturnItem.amount, PurchaseReceipt.id,
    ).join(PurchaseReturnItem).join(PurchaseReceiptItem).join(PurchaseOrderItem, PurchaseOrderItem.id == PurchaseReceiptItem.order_item_id
    ).join(PurchaseReceipt, PurchaseReceipt.id == PurchaseReturn.receipt_id).where(PurchaseReturn.business_date.between(start, end))
    purchase_corrections = _posting(
        "receipt_correction", "purchase", ReceiptCorrection, ReceiptCorrectionItem, PurchaseOrderItem,
        PurchaseReceipt.order_id, ReceiptCorrectionItem.quantity_delta, ReceiptCorrectionItem.amount_delta, PurchaseReceipt.id,
    ).join(ReceiptCorrectionItem).join(PurchaseReceiptItem).join(PurchaseOrderItem, PurchaseOrderItem.id == PurchaseReceiptItem.order_item_id
    ).join(PurchaseReceipt, PurchaseReceipt.id == ReceiptCorrection.receipt_id).where(ReceiptCorrection.business_date.between(start, end))
    return union_all(shipments, sales_returns, sales_corrections, receipts, purchase_returns, purchase_corrections).cte("transaction_events")


def _aggregates(events):
    kind = events.c.kind
    buckets = (
        kind.in_(SALES_POSTINGS), kind == "sales_return", kind.in_(PURCHASE_POSTINGS), kind == "purchase_return",
    )
    return [func.count().label("transaction_count"), *[
        func.sum(case((bucket, column), else_=0)).label(name)
        for column, fields in ((events.c.quantity, QUANTITY_FIELDS), (events.c.amount, AMOUNT_FIELDS))
        for bucket, name in zip(buckets, fields, strict=True)
    ]]


def _metric_values(row) -> dict:
    return {
        "transaction_count": int(row.get("transaction_count") or 0),
        **{field: int(row[field] or 0) for field in QUANTITY_FIELDS},
        **{field: Decimal(row[field] or 0) for field in AMOUNT_FIELDS},
    }


def _empty_metrics() -> dict:
    return _metric_values(dict.fromkeys((*QUANTITY_FIELDS, *AMOUNT_FIELDS)))


def _serialize_metrics(values: dict) -> dict:
    return {
        "transaction_count": values["transaction_count"],
        **{field: values[field] for field in QUANTITY_FIELDS},
        **{field: format(values[field], ".2f") for field in AMOUNT_FIELDS},
        "net_sales_quantity": values["shipped_quantity"] - values["sales_return_quantity"],
        "net_sales_amount": format(values["sales_amount"] - values["sales_return_amount"], ".2f"),
        "net_purchase_amount": format(values["purchase_amount"] - values["purchase_return_amount"], ".2f"),
    }


def overview(db: Session, start: date, end: date) -> dict:
    events = transaction_events(start, end)
    metrics = _aggregates(events)
    by_day = select(
        literal("day").label("part"), cast(events.c.business_date, String(10)).label("key"),
        literal("").label("name"), literal("").label("sku"), literal("").label("unit"), *metrics,
    ).group_by(events.c.business_date)
    by_product = select(
        literal("product"), cast(Product.id, String(20)), Product.name, Product.sku, Product.base_unit, *metrics,
    ).select_from(events).join(Product, Product.id == events.c.product_id).where(
        events.c.order_type == "sales",
    ).group_by(Product.id, Product.name, Product.sku, Product.base_unit)
    by_category = select(
        literal("category"), cast(Category.id, String(20)), Category.name, literal(""), literal(""), *metrics,
    ).select_from(events).join(Product, Product.id == events.c.product_id).join(Category, Category.id == Product.category_id
    ).where(events.c.kind.in_(SALES_POSTINGS)).group_by(Category.id, Category.name)

    daily_counts = {}
    products = []
    categories = []
    for row in db.execute(union_all(by_day, by_product, by_category)).mappings():
        values = _metric_values(row)
        if row["part"] == "day":
            daily_counts[row["key"]] = values
        elif row["part"] == "product":
            products.append({
                "product_id": int(row["key"]), "name": row["name"], "sku": row["sku"], "base_unit": row["unit"],
                **_serialize_metrics(values),
            })
        elif values["shipped_quantity"] > 0:
            categories.append({"category_id": int(row["key"]), "name": row["name"], "quantity": values["shipped_quantity"]})

    totals = _empty_metrics()
    daily = []
    for offset in range((end - start).days + 1):
        day = (start + timedelta(days=offset)).isoformat()
        values = daily_counts.get(day) or _empty_metrics()
        for field, amount in values.items():
            totals[field] += amount
        daily.append({"business_date": day, **_serialize_metrics(values)})

    products.sort(key=lambda row: (-row["net_sales_quantity"], row["product_id"]))
    categories.sort(key=lambda row: (-row["quantity"], row["category_id"]))
    if len(categories) > 8:
        categories = [*categories[:7], {"category_id": None, "name": "其他分类", "quantity": sum(
            row["quantity"] for row in categories[7:]
        )}]
    return {
        "date_from": start.isoformat(), "date_to": end.isoformat(), "totals": _serialize_metrics(totals),
        "daily": daily, "products": products[:8], "categories": categories,
    }


def transaction_view(row) -> dict:
    event = dict(row._mapping)
    kind = event["kind"]
    quantity = event["quantity"]
    amount = event["amount"]
    sales_effect = amount if kind in SALES_POSTINGS else -amount if kind == "sales_return" else Decimal(0)
    purchase_effect = amount if kind in PURCHASE_POSTINGS else -amount if kind == "purchase_return" else Decimal(0)
    event.update(
        order_number=f"{'SO' if event['order_type'] == 'sales' else 'PO'}-{event['order_id']:06d}",
        business_date=event["business_date"].isoformat(),
        posted_at=event["posted_at"].isoformat() + "Z",
        amount=format(amount, ".2f"),
        net_sales_quantity=quantity if kind in SALES_POSTINGS else -quantity if kind == "sales_return" else 0,
        net_sales_amount=format(sales_effect, ".2f"),
        net_purchase_amount=format(purchase_effect, ".2f"),
    )
    return event
