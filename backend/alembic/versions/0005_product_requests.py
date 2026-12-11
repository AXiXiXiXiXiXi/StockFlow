"""Store product requests separately from the active product catalog."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_requests",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("sku", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("category_id", sa.BigInteger(), sa.ForeignKey("categories.id", ondelete="SET NULL")),
        sa.Column("category_name", sa.String(80), nullable=False),
        sa.Column("base_unit", sa.String(20), nullable=False),
        sa.Column("purchase_unit", sa.String(20), nullable=False),
        sa.Column("pack_size", sa.BigInteger(), nullable=False),
        sa.Column("low_stock_threshold", sa.BigInteger()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("pending_sku", sa.String(64),
                  sa.Computed("CASE WHEN status = 'pending' THEN sku ELSE NULL END", persisted=True)),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("applicant_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("applicant_name", sa.String(80), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=False),
        sa.Column("reviewed_by", sa.BigInteger(), sa.ForeignKey("users.id")),
        sa.Column("reviewed_at", sa.DateTime()),
        sa.Column("review_note", sa.String(500)),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'returned', 'approved')", name="valid_status"),
        sa.CheckConstraint("pack_size > 0", name="positive_pack_size"),
        sa.CheckConstraint("low_stock_threshold IS NULL OR low_stock_threshold >= 0", name="valid_threshold"),
        sa.UniqueConstraint("pending_sku"),
    )
    op.create_index("ix_product_requests_applicant_id", "product_requests", ["applicant_id"])
    op.create_index("ix_product_requests_status_submitted_at", "product_requests", ["status", "submitted_at", "id"])


def downgrade() -> None:
    op.drop_table("product_requests")
