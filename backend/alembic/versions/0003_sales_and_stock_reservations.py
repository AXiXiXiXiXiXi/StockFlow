"""Sales and stock reservations"""

from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

STAGE_2_SOURCES = (
    "(adjustment_item_id IS NOT NULL) + (purchase_receipt_item_id IS NOT NULL) "
    "+ (purchase_return_item_id IS NOT NULL) + (receipt_correction_item_id IS NOT NULL)"
)
SALES_SOURCES = (
    " + (sales_order_item_id IS NOT NULL) + (sales_shipment_item_id IS NOT NULL) "
    "+ (sales_return_item_id IS NOT NULL) + (shipment_correction_item_id IS NOT NULL)"
)


def replace_movement_check(sources: str) -> None:
    op.execute(
        "ALTER TABLE inventory_movements DROP CHECK ck_inventory_movements_one_source, "
        f"ADD CONSTRAINT ck_inventory_movements_one_source CHECK ({sources} = 1)"
    )


def upgrade() -> None:
    op.create_table('sales_orders',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('customer_name', sa.String(length=120), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('confirmed_at', sa.DateTime(), nullable=True),
    sa.Column('closed_at', sa.DateTime(), nullable=True),
    sa.Column('close_reason', sa.String(length=500), nullable=True),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_sales_orders_created_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_orders'))
    )
    op.create_index('ix_sales_orders_status_date', 'sales_orders', ['status', 'business_date'], unique=False)
    op.create_table('sales_order_items',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('order_id', sa.BigInteger(), nullable=False),
    sa.Column('product_id', sa.BigInteger(), nullable=False),
    sa.Column('sku', sa.String(length=64), nullable=False),
    sa.Column('product_name', sa.String(length=120), nullable=False),
    sa.Column('base_unit', sa.String(length=20), nullable=False),
    sa.Column('unit_price', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('ordered_quantity', sa.BigInteger(), nullable=False),
    sa.Column('reserved_quantity', sa.BigInteger(), nullable=False),
    sa.Column('shipped_quantity', sa.BigInteger(), nullable=False),
    sa.Column('closed_quantity', sa.BigInteger(), nullable=False),
    sa.Column('returned_quantity', sa.BigInteger(), nullable=False),
    sa.CheckConstraint('ordered_quantity > 0 AND reserved_quantity >= 0 AND shipped_quantity >= 0 AND closed_quantity >= 0 AND reserved_quantity + shipped_quantity + closed_quantity <= ordered_quantity AND returned_quantity >= 0 AND returned_quantity <= shipped_quantity', name=op.f('ck_sales_order_items_quantities')),
    sa.ForeignKeyConstraint(['order_id'], ['sales_orders.id'], name=op.f('fk_sales_order_items_order_id_sales_orders')),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], name=op.f('fk_sales_order_items_product_id_products')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_order_items')),
    sa.UniqueConstraint('order_id', 'product_id', name=op.f('uq_sales_order_items_order_id'))
    )
    op.create_index(op.f('ix_sales_order_items_product_id'), 'sales_order_items', ['product_id'], unique=False)
    op.create_table('sales_shipments',
    sa.Column('order_id', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_sales_shipments_created_by_users')),
    sa.ForeignKeyConstraint(['order_id'], ['sales_orders.id'], name=op.f('fk_sales_shipments_order_id_sales_orders')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_shipments'))
    )
    op.create_index(op.f('ix_sales_shipments_order_id'), 'sales_shipments', ['order_id'], unique=False)
    op.create_table('sales_returns',
    sa.Column('shipment_id', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_sales_returns_created_by_users')),
    sa.ForeignKeyConstraint(['shipment_id'], ['sales_shipments.id'], name=op.f('fk_sales_returns_shipment_id_sales_shipments')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_returns'))
    )
    op.create_index(op.f('ix_sales_returns_shipment_id'), 'sales_returns', ['shipment_id'], unique=False)
    op.create_table('sales_shipment_items',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('shipment_id', sa.BigInteger(), nullable=False),
    sa.Column('order_item_id', sa.BigInteger(), nullable=False),
    sa.Column('quantity', sa.BigInteger(), nullable=False),
    sa.Column('effective_quantity', sa.BigInteger(), nullable=False),
    sa.Column('returned_quantity', sa.BigInteger(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=21, scale=2), nullable=False),
    sa.CheckConstraint('quantity > 0 AND effective_quantity >= 0 AND returned_quantity >= 0 AND returned_quantity <= effective_quantity', name=op.f('ck_sales_shipment_items_quantities')),
    sa.ForeignKeyConstraint(['order_item_id'], ['sales_order_items.id'], name=op.f('fk_sales_shipment_items_order_item_id_sales_order_items')),
    sa.ForeignKeyConstraint(['shipment_id'], ['sales_shipments.id'], name=op.f('fk_sales_shipment_items_shipment_id_sales_shipments')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_shipment_items')),
    sa.UniqueConstraint('shipment_id', 'order_item_id', name=op.f('uq_sales_shipment_items_shipment_id'))
    )
    op.create_table('shipment_corrections',
    sa.Column('shipment_id', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_shipment_corrections_created_by_users')),
    sa.ForeignKeyConstraint(['shipment_id'], ['sales_shipments.id'], name=op.f('fk_shipment_corrections_shipment_id_sales_shipments')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_shipment_corrections'))
    )
    op.create_index(op.f('ix_shipment_corrections_shipment_id'), 'shipment_corrections', ['shipment_id'], unique=False)
    op.create_table('sales_return_items',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('return_id', sa.BigInteger(), nullable=False),
    sa.Column('shipment_item_id', sa.BigInteger(), nullable=False),
    sa.Column('quantity', sa.BigInteger(), nullable=False),
    sa.Column('restocked_quantity', sa.BigInteger(), nullable=False),
    sa.Column('damage_reason', sa.String(length=500), nullable=False),
    sa.Column('amount', sa.Numeric(precision=21, scale=2), nullable=False),
    sa.CheckConstraint('quantity > 0 AND restocked_quantity >= 0 AND restocked_quantity <= quantity AND (restocked_quantity = quantity OR CHAR_LENGTH(damage_reason) > 0)', name=op.f('ck_sales_return_items_quantities')),
    sa.ForeignKeyConstraint(['return_id'], ['sales_returns.id'], name=op.f('fk_sales_return_items_return_id_sales_returns')),
    sa.ForeignKeyConstraint(['shipment_item_id'], ['sales_shipment_items.id'], name=op.f('fk_sales_return_items_shipment_item_id_sales_shipment_items')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sales_return_items')),
    sa.UniqueConstraint('return_id', 'shipment_item_id', name=op.f('uq_sales_return_items_return_id'))
    )
    op.create_table('shipment_correction_items',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('correction_id', sa.BigInteger(), nullable=False),
    sa.Column('shipment_item_id', sa.BigInteger(), nullable=False),
    sa.Column('quantity_delta', sa.BigInteger(), nullable=False),
    sa.Column('amount_delta', sa.Numeric(precision=21, scale=2), nullable=False),
    sa.CheckConstraint('quantity_delta <> 0', name=op.f('ck_shipment_correction_items_nonzero_delta')),
    sa.ForeignKeyConstraint(['correction_id'], ['shipment_corrections.id'], name=op.f('fk_shipment_correction_items_correction_id_shipment_corrections')),
    sa.ForeignKeyConstraint(['shipment_item_id'], ['sales_shipment_items.id'], name=op.f('fk_shipment_correction_items_shipment_item_id_sales_shipment_items')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_shipment_correction_items')),
    sa.UniqueConstraint('correction_id', 'shipment_item_id', name=op.f('uq_shipment_correction_items_correction_id'))
    )
    op.add_column('inventory_movements', sa.Column('sales_order_item_id', sa.BigInteger(), nullable=True))
    op.add_column('inventory_movements', sa.Column('sales_shipment_item_id', sa.BigInteger(), nullable=True))
    op.add_column('inventory_movements', sa.Column('sales_return_item_id', sa.BigInteger(), nullable=True))
    op.add_column('inventory_movements', sa.Column('shipment_correction_item_id', sa.BigInteger(), nullable=True))
    op.create_unique_constraint(op.f('uq_inventory_movements_sales_order_item_id'), 'inventory_movements', ['sales_order_item_id', 'kind'])
    op.create_unique_constraint(op.f('uq_inventory_movements_sales_return_item_id'), 'inventory_movements', ['sales_return_item_id'])
    op.create_unique_constraint(op.f('uq_inventory_movements_sales_shipment_item_id'), 'inventory_movements', ['sales_shipment_item_id'])
    op.create_unique_constraint(op.f('uq_inventory_movements_shipment_correction_item_id'), 'inventory_movements', ['shipment_correction_item_id'])
    op.create_foreign_key(op.f('fk_inventory_movements_sales_shipment_item_id_sales_shipment_items'), 'inventory_movements', 'sales_shipment_items', ['sales_shipment_item_id'], ['id'])
    op.create_foreign_key(op.f('fk_inventory_movements_sales_return_item_id_sales_return_items'), 'inventory_movements', 'sales_return_items', ['sales_return_item_id'], ['id'])
    op.create_foreign_key(op.f('fk_inventory_movements_sales_order_item_id_sales_order_items'), 'inventory_movements', 'sales_order_items', ['sales_order_item_id'], ['id'])
    op.create_foreign_key(op.f('fk_inventory_movements_shipment_correction_item_id_shipment_correction_items'), 'inventory_movements', 'shipment_correction_items', ['shipment_correction_item_id'], ['id'])
    replace_movement_check(STAGE_2_SOURCES + SALES_SOURCES)


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0003 downgrade requires a live check for sales orders")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM sales_orders)")):
        raise RuntimeError("Revision 0003 cannot be downgraded while sales orders exist")
    replace_movement_check(STAGE_2_SOURCES)
    op.drop_constraint(op.f('fk_inventory_movements_shipment_correction_item_id_shipment_correction_items'), 'inventory_movements', type_='foreignkey')
    op.drop_constraint(op.f('fk_inventory_movements_sales_order_item_id_sales_order_items'), 'inventory_movements', type_='foreignkey')
    op.drop_constraint(op.f('fk_inventory_movements_sales_return_item_id_sales_return_items'), 'inventory_movements', type_='foreignkey')
    op.drop_constraint(op.f('fk_inventory_movements_sales_shipment_item_id_sales_shipment_items'), 'inventory_movements', type_='foreignkey')
    op.drop_constraint(op.f('uq_inventory_movements_shipment_correction_item_id'), 'inventory_movements', type_='unique')
    op.drop_constraint(op.f('uq_inventory_movements_sales_shipment_item_id'), 'inventory_movements', type_='unique')
    op.drop_constraint(op.f('uq_inventory_movements_sales_return_item_id'), 'inventory_movements', type_='unique')
    op.drop_constraint(op.f('uq_inventory_movements_sales_order_item_id'), 'inventory_movements', type_='unique')
    op.drop_column('inventory_movements', 'shipment_correction_item_id')
    op.drop_column('inventory_movements', 'sales_return_item_id')
    op.drop_column('inventory_movements', 'sales_shipment_item_id')
    op.drop_column('inventory_movements', 'sales_order_item_id')
    op.drop_table('shipment_correction_items')
    op.drop_table('sales_return_items')
    op.drop_index(op.f('ix_shipment_corrections_shipment_id'), table_name='shipment_corrections')
    op.drop_table('shipment_corrections')
    op.drop_table('sales_shipment_items')
    op.drop_index(op.f('ix_sales_returns_shipment_id'), table_name='sales_returns')
    op.drop_table('sales_returns')
    op.drop_index(op.f('ix_sales_shipments_order_id'), table_name='sales_shipments')
    op.drop_table('sales_shipments')
    op.drop_index(op.f('ix_sales_order_items_product_id'), table_name='sales_order_items')
    op.drop_table('sales_order_items')
    op.drop_index('ix_sales_orders_status_date', table_name='sales_orders')
    op.drop_table('sales_orders')
