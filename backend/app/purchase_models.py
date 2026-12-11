from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base, Timestamped


class PurchaseOrder(Timestamped, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (Index("ix_purchase_orders_status_date", "status", "business_date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    supplier_name: Mapped[str] = mapped_column(String(120))
    business_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(String(500))
    revision: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    close_reason: Mapped[str | None] = mapped_column(String(500))
    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        order_by="PurchaseOrderItem.id", cascade="all, delete-orphan",
    )

    @property
    def number(self) -> str:
        return f"PO-{self.id:06d}"


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "product_id"),
        CheckConstraint(
            "ordered_quantity > 0 AND received_quantity >= 0 AND closed_quantity >= 0 "
            "AND received_quantity + closed_quantity <= ordered_quantity "
            "AND returned_quantity >= 0 AND returned_quantity <= received_quantity",
            name="quantities",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    sku: Mapped[str] = mapped_column(String(64))
    product_name: Mapped[str] = mapped_column(String(120))
    base_unit: Mapped[str] = mapped_column(String(20))
    purchase_unit: Mapped[str] = mapped_column(String(20))
    pack_size: Mapped[int] = mapped_column(BigInteger)
    packages: Mapped[int] = mapped_column(BigInteger)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    ordered_quantity: Mapped[int] = mapped_column(BigInteger)
    received_quantity: Mapped[int] = mapped_column(BigInteger, default=0)
    closed_quantity: Mapped[int] = mapped_column(BigInteger, default=0)
    returned_quantity: Mapped[int] = mapped_column(BigInteger, default=0)
    received_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)
    returned_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=0)

    @property
    def remaining_quantity(self) -> int:
        return self.ordered_quantity - self.received_quantity - self.closed_quantity


class PurchasePosting(Timestamped):
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    business_date: Mapped[date] = mapped_column(Date, index=True)
    note: Mapped[str] = mapped_column(String(500))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class PurchaseReceipt(PurchasePosting, Base):
    __tablename__ = "purchase_receipts"

    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    items: Mapped[list["PurchaseReceiptItem"]] = relationship(order_by="PurchaseReceiptItem.id")


class PurchaseReceiptItem(Base):
    __tablename__ = "purchase_receipt_items"
    __table_args__ = (
        UniqueConstraint("receipt_id", "order_item_id"),
        CheckConstraint(
            "quantity > 0 AND effective_quantity >= 0 AND returned_quantity >= 0 "
            "AND returned_quantity <= effective_quantity", name="quantities",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("purchase_receipts.id"))
    order_item_id: Mapped[int] = mapped_column(ForeignKey("purchase_order_items.id"))
    quantity: Mapped[int] = mapped_column(BigInteger)
    input_quantity: Mapped[int] = mapped_column(BigInteger)
    input_unit: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    effective_quantity: Mapped[int] = mapped_column(BigInteger)
    returned_quantity: Mapped[int] = mapped_column(BigInteger, default=0)


class PurchaseReturn(PurchasePosting, Base):
    __tablename__ = "purchase_returns"

    receipt_id: Mapped[int] = mapped_column(ForeignKey("purchase_receipts.id"), index=True)
    items: Mapped[list["PurchaseReturnItem"]] = relationship(order_by="PurchaseReturnItem.id")


class PurchaseReturnItem(Base):
    __tablename__ = "purchase_return_items"
    __table_args__ = (
        UniqueConstraint("return_id", "receipt_item_id"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    return_id: Mapped[int] = mapped_column(ForeignKey("purchase_returns.id"))
    receipt_item_id: Mapped[int] = mapped_column(ForeignKey("purchase_receipt_items.id"))
    quantity: Mapped[int] = mapped_column(BigInteger)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))


class ReceiptCorrection(PurchasePosting, Base):
    __tablename__ = "receipt_corrections"

    receipt_id: Mapped[int] = mapped_column(ForeignKey("purchase_receipts.id"), index=True)
    items: Mapped[list["ReceiptCorrectionItem"]] = relationship(order_by="ReceiptCorrectionItem.id")


class ReceiptCorrectionItem(Base):
    __tablename__ = "receipt_correction_items"
    __table_args__ = (
        UniqueConstraint("correction_id", "receipt_item_id"),
        CheckConstraint("quantity_delta <> 0", name="nonzero_delta"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    correction_id: Mapped[int] = mapped_column(ForeignKey("receipt_corrections.id"))
    receipt_item_id: Mapped[int] = mapped_column(ForeignKey("purchase_receipt_items.id"))
    quantity_delta: Mapped[int] = mapped_column(BigInteger)
    amount_delta: Mapped[Decimal] = mapped_column(Numeric(20, 2))
