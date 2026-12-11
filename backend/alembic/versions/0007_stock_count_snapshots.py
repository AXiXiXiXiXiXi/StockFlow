"""Store the book and physical quantities recorded for inventory counts."""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE stock_adjustment_items
        ADD COLUMN book_quantity_at_count BIGINT NULL,
        ADD COLUMN counted_quantity BIGINT NULL
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE stock_adjustment_items DROP COLUMN counted_quantity, DROP COLUMN book_quantity_at_count")
