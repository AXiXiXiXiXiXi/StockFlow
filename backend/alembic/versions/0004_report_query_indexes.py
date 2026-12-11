"""Index business dates used by operating reports and the stock adjustment queue."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

POSTINGS = (
    "purchase_receipts", "purchase_returns", "receipt_corrections",
    "sales_shipments", "sales_returns", "shipment_corrections",
)


def upgrade() -> None:
    for table in POSTINGS:
        op.create_index(f"ix_{table}_business_date", table, ["business_date"])
    op.create_index("ix_stock_adjustments_kind_status", "stock_adjustments", ["kind", "status"])


def downgrade() -> None:
    op.drop_index("ix_stock_adjustments_kind_status", table_name="stock_adjustments")
    for table in reversed(POSTINGS):
        op.drop_index(f"ix_{table}_business_date", table_name=table)
