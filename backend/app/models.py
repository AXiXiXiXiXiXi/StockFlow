from datetime import date, datetime

from sqlalchemy import (
    JSON, BigInteger, Boolean, CheckConstraint, Computed, Date, DateTime, ForeignKey,
    Index, MetaData, String, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=text("CURRENT_TIMESTAMP"),
    )


class Role(Base):
    __tablename__ = "roles"

    code: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(40))


class UserRole(Base):
    __tablename__ = "user_roles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"), primary_key=True)


class User(Timestamped, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    primary_role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"))
    roles: Mapped[list[Role]] = relationship(secondary="user_roles", lazy="selectin")


class LoginSession(Timestamped, Base):
    __tablename__ = "login_sessions"

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class LoginThrottle(Base):
    __tablename__ = "login_throttles"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class Category(Timestamped, Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Product(Timestamped, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("pack_size > 0", name="positive_pack_size"),
        CheckConstraint("low_stock_threshold IS NULL OR low_stock_threshold >= 0", name="valid_threshold"),
        Index("ix_products_category_active", "category_id", "active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    base_unit: Mapped[str] = mapped_column(String(20))
    purchase_unit: Mapped[str] = mapped_column(String(20))
    pack_size: Mapped[int] = mapped_column(BigInteger)
    low_stock_threshold: Mapped[int | None] = mapped_column(BigInteger)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[Category] = relationship(lazy="joined")


class ProductRequest(Timestamped, Base):
    __tablename__ = "product_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'returned', 'approved')", name="valid_status"),
        CheckConstraint("pack_size > 0", name="positive_pack_size"),
        CheckConstraint("low_stock_threshold IS NULL OR low_stock_threshold >= 0", name="valid_threshold"),
        UniqueConstraint("pending_sku"),
        Index("ix_product_requests_status_submitted_at", "status", "submitted_at", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sku: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(120))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    category_name: Mapped[str] = mapped_column(String(80))
    proposed_category_name: Mapped[str | None] = mapped_column(String(80))
    base_unit: Mapped[str] = mapped_column(String(20))
    purchase_unit: Mapped[str] = mapped_column(String(20))
    pack_size: Mapped[int] = mapped_column(BigInteger)
    low_stock_threshold: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16))
    pending_sku: Mapped[str | None] = mapped_column(
        String(64), Computed("CASE WHEN status = 'pending' THEN sku ELSE NULL END", persisted=True),
    )
    revision: Mapped[int] = mapped_column()
    applicant_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    applicant_name: Mapped[str] = mapped_column(String(80))
    submitted_at: Mapped[datetime] = mapped_column(DateTime)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    review_note: Mapped[str | None] = mapped_column(String(500))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))


class Supplier(Timestamped, Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    contact_name: Mapped[str] = mapped_column(String(80), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class InventoryBalance(Timestamped, Base):
    __tablename__ = "inventory_balances"
    __table_args__ = (
        CheckConstraint("on_hand >= 0 AND reserved >= 0 AND reserved <= on_hand", name="valid_quantities"),
    )

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    on_hand: Mapped[int] = mapped_column(BigInteger, default=0)
    reserved: Mapped[int] = mapped_column(BigInteger, default=0)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime)
    pending_adjustment_id: Mapped[int | None] = mapped_column(ForeignKey("stock_adjustments.id"))
    product: Mapped[Product] = relationship()

    @property
    def available(self) -> int:
        return self.on_hand - self.reserved


class StockAdjustment(Timestamped, Base):
    __tablename__ = "stock_adjustments"
    __table_args__ = (
        UniqueConstraint("created_by", "idempotency_key"),
        Index("ix_stock_adjustments_kind_status", "kind", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    business_date: Mapped[date] = mapped_column(Date)
    note: Mapped[str] = mapped_column(String(500))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str] = mapped_column(String(36))
    request_digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="posted", server_default="posted")
    posted_at: Mapped[datetime | None] = mapped_column(DateTime)
    posted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    items: Mapped[list["StockAdjustmentItem"]] = relationship(
        order_by="StockAdjustmentItem.id",
    )


class StockAdjustmentItem(Base):
    __tablename__ = "stock_adjustment_items"
    __table_args__ = (UniqueConstraint("adjustment_id", "product_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    adjustment_id: Mapped[int] = mapped_column(ForeignKey("stock_adjustments.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity_delta: Mapped[int] = mapped_column(BigInteger)
    book_quantity_at_count: Mapped[int | None] = mapped_column(BigInteger)
    counted_quantity: Mapped[int | None] = mapped_column(BigInteger)
    product: Mapped[Product] = relationship(lazy="joined")


class InternalIssue(Timestamped, Base):
    __tablename__ = "internal_issues"
    __table_args__ = (
        CheckConstraint("kind IN ('internal_use', 'internal_damage')", name="valid_kind"),
        CheckConstraint("status IN ('pending', 'posted', 'cancelled')", name="valid_status"),
        Index("ix_internal_issues_status_id", "status", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(String(500))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    applicant_name: Mapped[str] = mapped_column(String(80))
    handled_at: Mapped[datetime | None] = mapped_column(DateTime)
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    handler_name: Mapped[str | None] = mapped_column(String(80))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    items: Mapped[list["InternalIssueItem"]] = relationship(order_by="InternalIssueItem.id", lazy="selectin")

    @property
    def number(self) -> str:
        return f"{'LY' if self.kind == 'internal_use' else 'BS'}-{self.id:06d}"


class InternalIssueItem(Base):
    __tablename__ = "internal_issue_items"
    __table_args__ = (
        UniqueConstraint("issue_id", "product_id"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("internal_issues.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    sku: Mapped[str] = mapped_column(String(64))
    product_name: Mapped[str] = mapped_column(String(120))
    base_unit: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[int] = mapped_column(BigInteger)


class InventoryMovement(Timestamped, Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        Index("ix_inventory_movements_product_date", "product_id", "business_date"),
        UniqueConstraint("sales_order_item_id", "kind"),
        CheckConstraint(
            "(adjustment_item_id IS NOT NULL) + (purchase_receipt_item_id IS NOT NULL) "
            "+ (purchase_return_item_id IS NOT NULL) + (receipt_correction_item_id IS NOT NULL) "
            "+ (sales_order_item_id IS NOT NULL) + (sales_shipment_item_id IS NOT NULL) "
            "+ (sales_return_item_id IS NOT NULL) + (shipment_correction_item_id IS NOT NULL) "
            "+ (internal_issue_item_id IS NOT NULL) = 1",
            name="one_source",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    kind: Mapped[str] = mapped_column(String(24))
    quantity_delta: Mapped[int] = mapped_column(BigInteger)
    reserved_delta: Mapped[int] = mapped_column(BigInteger)
    on_hand_after: Mapped[int] = mapped_column(BigInteger)
    reserved_after: Mapped[int] = mapped_column(BigInteger)
    business_date: Mapped[date] = mapped_column(Date)
    adjustment_item_id: Mapped[int | None] = mapped_column(ForeignKey("stock_adjustment_items.id"), unique=True)
    purchase_receipt_item_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_receipt_items.id"), unique=True)
    purchase_return_item_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_return_items.id"), unique=True)
    receipt_correction_item_id: Mapped[int | None] = mapped_column(ForeignKey("receipt_correction_items.id"), unique=True)
    sales_order_item_id: Mapped[int | None] = mapped_column(ForeignKey("sales_order_items.id"))
    sales_shipment_item_id: Mapped[int | None] = mapped_column(ForeignKey("sales_shipment_items.id"), unique=True)
    sales_return_item_id: Mapped[int | None] = mapped_column(ForeignKey("sales_return_items.id"), unique=True)
    shipment_correction_item_id: Mapped[int | None] = mapped_column(ForeignKey("shipment_correction_items.id"), unique=True)
    internal_issue_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("internal_issue_items.id", name="fk_inventory_movements_internal_issue_item"), unique=True,
    )
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class AuditLog(Timestamped, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_action_time", "action", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(48))
    target_type: Mapped[str] = mapped_column(String(32))
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    result: Mapped[str] = mapped_column(String(16))
    details: Mapped[dict] = mapped_column(JSON)


class OperationRequest(Timestamped, Base):
    __tablename__ = "operation_requests"

    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    scope: Mapped[str] = mapped_column(String(40), primary_key=True)
    key: Mapped[str] = mapped_column(String(36), primary_key=True)
    request_digest: Mapped[str] = mapped_column(String(64))
    result_id: Mapped[int | None] = mapped_column(BigInteger)
