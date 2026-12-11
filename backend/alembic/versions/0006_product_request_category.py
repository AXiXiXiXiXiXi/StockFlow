"""Allow a proposed category on a product request."""

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("product_requests", sa.Column("proposed_category_name", sa.String(80), nullable=True))


def downgrade() -> None:
    op.drop_column("product_requests", "proposed_category_name")
