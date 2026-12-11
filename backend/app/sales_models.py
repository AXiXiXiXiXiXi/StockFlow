from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base, Timestamped


class SalesOrder(Timestamped, Base):
    __tablename__ = "sales_orders"
    __table_args__ = (Index("ix_sales_orders_status_date", "status", "business_date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    customer_name: Mapped[str] = mapped_column(String(120))
    business_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(String(500))
    revision: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    close_reason: Mapped[str | None] = mapped_column(String(500))
    items: Mapped[list["SalesOrderItem"]] = relationship(
        order_by="SalesOrderItem.id", cascade="all, delete-orphan",
    )

    @property
    def number(self) -> str:
        return f"SO-{self.id:06d}"


class SalesOrderItem(Base):
    __tablename__ = "sales_order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "product_id"),
        CheckConstraint(
            "ordered_quantity > 0 AND reserved_quantity >= 0 AND shipped_quantity >= 0 "
            "AND closed_quantity >= 0 AND reserved_quantity + shipped_quantity + closed_quantity <= ordered_quantity "
            "AND returned_quantity >= 0 AND returned_quantity <= shipped_quantity",
            name="quantities",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    sku: Mapped[str] = mapped_column(String(64))
    product_name: Mapped[str] = mapped_column(String(120))
    base_unit: Mapped[str] = mapped_column(String(20))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    ordered_quantity: Mapped[int] = mapped_column(BigInteger)
    reserved_quantity: Mapped[int] = mapped_column(BigInteger, default=0)
    shipped_quantity: Mapped[int] = mapped_column(BigInteger, default=0)
    closed_quantity: Mapped[int] = mapped_column(BigInteger, default=0)
    returned_quantity: Mapped[int] = mapped_column(BigInteger, default=0)

    @property
    def remaining_quantity(self) -> int:
        return self.ordered_quantity - self.shipped_quantity - self.closed_quantity


class SalesPosting(Timestamped):
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    business_date: Mapped[date] = mapped_column(Date, index=True)
    note: Mapped[str] = mapped_column(String(500))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class SalesShipment(SalesPosting, Base):
    __tablename__ = "sales_shipments"

    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), index=True)
    items: Mapped[list["SalesShipmentItem"]] = relationship(order_by="SalesShipmentItem.id")


class SalesShipmentItem(Base):
    __tablename__ = "sales_shipment_items"
    __table_args__ = (
        UniqueConstraint("shipment_id", "order_item_id"),
        CheckConstraint(
            "quantity > 0 AND effective_quantity >= 0 AND returned_quantity >= 0 "
            "AND returned_quantity <= effective_quantity", name="quantities",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("sales_shipments.id"))
    order_item_id: Mapped[int] = mapped_column(ForeignKey("sales_order_items.id"))
    quantity: Mapped[int] = mapped_column(BigInteger)
    effective_quantity: Mapped[int] = mapped_column(BigInteger)
    returned_quantity: Mapped[int] = mapped_column(BigInteger, default=0)
    amount: Mapped[Decimal] = mapped_column(Numeric(21, 2))


class SalesReturn(SalesPosting, Base):
    __tablename__ = "sales_returns"

    shipment_id: Mapped[int] = mapped_column(ForeignKey("sales_shipments.id"), index=True)
    items: Mapped[list["SalesReturnItem"]] = relationship(order_by="SalesReturnItem.id")


class SalesReturnItem(Base):
    __tablename__ = "sales_return_items"
    __table_args__ = (
        UniqueConstraint("return_id", "shipment_item_id"),
        CheckConstraint(
            "quantity > 0 AND restocked_quantity >= 0 AND restocked_quantity <= quantity "
            "AND (restocked_quantity = quantity OR CHAR_LENGTH(damage_reason) > 0)",
            name="quantities",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    return_id: Mapped[int] = mapped_column(ForeignKey("sales_returns.id"))
    shipment_item_id: Mapped[int] = mapped_column(ForeignKey("sales_shipment_items.id"))
    quantity: Mapped[int] = mapped_column(BigInteger)
    restocked_quantity: Mapped[int] = mapped_column(BigInteger)
    damage_reason: Mapped[str] = mapped_column(String(500))
    amount: Mapped[Decimal] = mapped_column(Numeric(21, 2))

    @property
    def damaged_quantity(self) -> int:
        return self.quantity - self.restocked_quantity


class ShipmentCorrection(SalesPosting, Base):
    __tablename__ = "shipment_corrections"

    shipment_id: Mapped[int] = mapped_column(ForeignKey("sales_shipments.id"), index=True)
    items: Mapped[list["ShipmentCorrectionItem"]] = relationship(order_by="ShipmentCorrectionItem.id")


class ShipmentCorrectionItem(Base):
    __tablename__ = "shipment_correction_items"
    __table_args__ = (
        UniqueConstraint("correction_id", "shipment_item_id"),
        CheckConstraint("quantity_delta <> 0", name="nonzero_delta"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    correction_id: Mapped[int] = mapped_column(ForeignKey("shipment_corrections.id"))
    shipment_item_id: Mapped[int] = mapped_column(ForeignKey("sales_shipment_items.id"))
    quantity_delta: Mapped[int] = mapped_column(BigInteger)
    amount_delta: Mapped[Decimal] = mapped_column(Numeric(21, 2))
