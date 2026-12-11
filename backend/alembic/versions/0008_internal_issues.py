"""Add internal requisition and damage documents with their inventory sources."""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

OLD_SOURCES = (
    "(adjustment_item_id IS NOT NULL) + (purchase_receipt_item_id IS NOT NULL) "
    "+ (purchase_return_item_id IS NOT NULL) + (receipt_correction_item_id IS NOT NULL) "
    "+ (sales_order_item_id IS NOT NULL) + (sales_shipment_item_id IS NOT NULL) "
    "+ (sales_return_item_id IS NOT NULL) + (shipment_correction_item_id IS NOT NULL)"
)


def replace_movement_check(sources: str) -> None:
    op.execute(
        "ALTER TABLE inventory_movements DROP CHECK ck_inventory_movements_one_source, "
        f"ADD CONSTRAINT ck_inventory_movements_one_source CHECK ({sources} = 1)"
    )


def upgrade() -> None:
    op.create_table(
        "internal_issues",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("note", sa.String(500), nullable=False),
        sa.Column("created_by", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("applicant_name", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("handled_at", sa.DateTime(), nullable=True),
        sa.Column("handled_by", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("handler_name", sa.String(80), nullable=True),
        sa.Column("cancel_reason", sa.String(500), nullable=True),
        sa.CheckConstraint("kind IN ('internal_use', 'internal_damage')", name="valid_kind"),
        sa.CheckConstraint("status IN ('pending', 'posted', 'cancelled')", name="valid_status"),
    )
    op.create_index("ix_internal_issues_status_id", "internal_issues", ["status", "id"])
    op.create_index("ix_internal_issues_created_by", "internal_issues", ["created_by"])
    op.create_table(
        "internal_issue_items",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("issue_id", sa.BigInteger(), sa.ForeignKey("internal_issues.id"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("sku", sa.String(64), nullable=False),
        sa.Column("product_name", sa.String(120), nullable=False),
        sa.Column("base_unit", sa.String(20), nullable=False),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("issue_id", "product_id"),
        sa.CheckConstraint("quantity > 0", name="positive_quantity"),
    )
    op.add_column("inventory_movements", sa.Column("internal_issue_item_id", sa.BigInteger(), nullable=True))
    op.create_unique_constraint(None, "inventory_movements", ["internal_issue_item_id"])
    op.create_foreign_key("fk_inventory_movements_internal_issue_item", "inventory_movements",
                          "internal_issue_items", ["internal_issue_item_id"], ["id"])
    replace_movement_check(OLD_SOURCES + " + (internal_issue_item_id IS NOT NULL)")


def downgrade() -> None:
    replace_movement_check(OLD_SOURCES)
    op.drop_constraint("fk_inventory_movements_internal_issue_item", "inventory_movements", type_="foreignkey")
    op.drop_column("inventory_movements", "internal_issue_item_id")
    op.drop_table("internal_issue_items")
    op.drop_table("internal_issues")
