"""Purchase and stock adjustments"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('operation_requests',
    sa.Column('actor_id', sa.BigInteger(), nullable=False),
    sa.Column('scope', sa.String(length=40), nullable=False),
    sa.Column('key', sa.String(length=36), nullable=False),
    sa.Column('request_digest', sa.String(length=64), nullable=False),
    sa.Column('result_id', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name=op.f('fk_operation_requests_actor_id_users')),
    sa.PrimaryKeyConstraint('actor_id', 'scope', 'key', name=op.f('pk_operation_requests'))
    )
    op.create_table('purchase_orders',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('supplier_id', sa.BigInteger(), nullable=False),
    sa.Column('supplier_name', sa.String(length=120), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('confirmed_at', sa.DateTime(), nullable=True),
    sa.Column('closed_at', sa.DateTime(), nullable=True),
    sa.Column('close_reason', sa.String(length=500), nullable=True),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_purchase_orders_created_by_users')),
    sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id'], name=op.f('fk_purchase_orders_supplier_id_suppliers')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_orders'))
    )
    op.create_index('ix_purchase_orders_status_date', 'purchase_orders', ['status', 'business_date'], unique=False)
    op.create_index(op.f('ix_purchase_orders_supplier_id'), 'purchase_orders', ['supplier_id'], unique=False)
    op.create_table('purchase_order_items',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('order_id', sa.BigInteger(), nullable=False),
    sa.Column('product_id', sa.BigInteger(), nullable=False),
    sa.Column('sku', sa.String(length=64), nullable=False),
    sa.Column('product_name', sa.String(length=120), nullable=False),
    sa.Column('base_unit', sa.String(length=20), nullable=False),
    sa.Column('purchase_unit', sa.String(length=20), nullable=False),
    sa.Column('pack_size', sa.BigInteger(), nullable=False),
    sa.Column('packages', sa.BigInteger(), nullable=False),
    sa.Column('unit_price', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('ordered_quantity', sa.BigInteger(), nullable=False),
    sa.Column('received_quantity', sa.BigInteger(), nullable=False),
    sa.Column('closed_quantity', sa.BigInteger(), nullable=False),
    sa.Column('returned_quantity', sa.BigInteger(), nullable=False),
    sa.Column('received_amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('returned_amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.CheckConstraint('ordered_quantity > 0 AND received_quantity >= 0 AND closed_quantity >= 0 AND received_quantity + closed_quantity <= ordered_quantity AND returned_quantity >= 0 AND returned_quantity <= received_quantity', name=op.f('ck_purchase_order_items_quantities')),
    sa.ForeignKeyConstraint(['order_id'], ['purchase_orders.id'], name=op.f('fk_purchase_order_items_order_id_purchase_orders')),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], name=op.f('fk_purchase_order_items_product_id_products')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_order_items')),
    sa.UniqueConstraint('order_id', 'product_id', name=op.f('uq_purchase_order_items_order_id'))
    )
    op.create_index(op.f('ix_purchase_order_items_product_id'), 'purchase_order_items', ['product_id'], unique=False)
    op.create_table('purchase_receipts',
    sa.Column('order_id', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_purchase_receipts_created_by_users')),
    sa.ForeignKeyConstraint(['order_id'], ['purchase_orders.id'], name=op.f('fk_purchase_receipts_order_id_purchase_orders')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_receipts'))
    )
    op.create_index(op.f('ix_purchase_receipts_order_id'), 'purchase_receipts', ['order_id'], unique=False)
    op.create_table('purchase_receipt_items',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('receipt_id', sa.BigInteger(), nullable=False),
    sa.Column('order_item_id', sa.BigInteger(), nullable=False),
    sa.Column('quantity', sa.BigInteger(), nullable=False),
    sa.Column('input_quantity', sa.BigInteger(), nullable=False),
    sa.Column('input_unit', sa.String(length=20), nullable=False),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('effective_quantity', sa.BigInteger(), nullable=False),
    sa.Column('returned_quantity', sa.BigInteger(), nullable=False),
    sa.CheckConstraint('quantity > 0 AND effective_quantity >= 0 AND returned_quantity >= 0 AND returned_quantity <= effective_quantity', name=op.f('ck_purchase_receipt_items_quantities')),
    sa.ForeignKeyConstraint(['order_item_id'], ['purchase_order_items.id'], name=op.f('fk_purchase_receipt_items_order_item_id_purchase_order_items')),
    sa.ForeignKeyConstraint(['receipt_id'], ['purchase_receipts.id'], name=op.f('fk_purchase_receipt_items_receipt_id_purchase_receipts')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_receipt_items')),
    sa.UniqueConstraint('receipt_id', 'order_item_id', name=op.f('uq_purchase_receipt_items_receipt_id'))
    )
    op.create_table('purchase_returns',
    sa.Column('receipt_id', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_purchase_returns_created_by_users')),
    sa.ForeignKeyConstraint(['receipt_id'], ['purchase_receipts.id'], name=op.f('fk_purchase_returns_receipt_id_purchase_receipts')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_returns'))
    )
    op.create_index(op.f('ix_purchase_returns_receipt_id'), 'purchase_returns', ['receipt_id'], unique=False)
    op.create_table('receipt_corrections',
    sa.Column('receipt_id', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_receipt_corrections_created_by_users')),
    sa.ForeignKeyConstraint(['receipt_id'], ['purchase_receipts.id'], name=op.f('fk_receipt_corrections_receipt_id_purchase_receipts')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_receipt_corrections'))
    )
    op.create_index(op.f('ix_receipt_corrections_receipt_id'), 'receipt_corrections', ['receipt_id'], unique=False)
    op.create_table('purchase_return_items',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('return_id', sa.BigInteger(), nullable=False),
    sa.Column('receipt_item_id', sa.BigInteger(), nullable=False),
    sa.Column('quantity', sa.BigInteger(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.CheckConstraint('quantity > 0', name=op.f('ck_purchase_return_items_positive_quantity')),
    sa.ForeignKeyConstraint(['receipt_item_id'], ['purchase_receipt_items.id'], name=op.f('fk_purchase_return_items_receipt_item_id_purchase_receipt_items')),
    sa.ForeignKeyConstraint(['return_id'], ['purchase_returns.id'], name=op.f('fk_purchase_return_items_return_id_purchase_returns')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_purchase_return_items')),
    sa.UniqueConstraint('return_id', 'receipt_item_id', name=op.f('uq_purchase_return_items_return_id'))
    )
    op.create_table('receipt_correction_items',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('correction_id', sa.BigInteger(), nullable=False),
    sa.Column('receipt_item_id', sa.BigInteger(), nullable=False),
    sa.Column('quantity_delta', sa.BigInteger(), nullable=False),
    sa.Column('amount_delta', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.CheckConstraint('quantity_delta <> 0', name=op.f('ck_receipt_correction_items_nonzero_delta')),
    sa.ForeignKeyConstraint(['correction_id'], ['receipt_corrections.id'], name=op.f('fk_receipt_correction_items_correction_id_receipt_corrections')),
    sa.ForeignKeyConstraint(['receipt_item_id'], ['purchase_receipt_items.id'], name=op.f('fk_receipt_correction_items_receipt_item_id_purchase_receipt_items')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_receipt_correction_items')),
    sa.UniqueConstraint('correction_id', 'receipt_item_id', name=op.f('uq_receipt_correction_items_correction_id'))
    )
    op.add_column('inventory_balances', sa.Column('pending_adjustment_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key(op.f('fk_inventory_balances_pending_adjustment_id_stock_adjustments'), 'inventory_balances', 'stock_adjustments', ['pending_adjustment_id'], ['id'])
    op.add_column('inventory_movements', sa.Column('purchase_receipt_item_id', sa.BigInteger(), nullable=True))
    op.add_column('inventory_movements', sa.Column('purchase_return_item_id', sa.BigInteger(), nullable=True))
    op.add_column('inventory_movements', sa.Column('receipt_correction_item_id', sa.BigInteger(), nullable=True))
    op.alter_column('inventory_movements', 'adjustment_item_id',
               existing_type=mysql.BIGINT(),
               nullable=True)
    op.create_unique_constraint(op.f('uq_inventory_movements_purchase_receipt_item_id'), 'inventory_movements', ['purchase_receipt_item_id'])
    op.create_unique_constraint(op.f('uq_inventory_movements_purchase_return_item_id'), 'inventory_movements', ['purchase_return_item_id'])
    op.create_unique_constraint(op.f('uq_inventory_movements_receipt_correction_item_id'), 'inventory_movements', ['receipt_correction_item_id'])
    op.create_foreign_key(op.f('fk_inventory_movements_receipt_correction_item_id_receipt_correction_items'), 'inventory_movements', 'receipt_correction_items', ['receipt_correction_item_id'], ['id'])
    op.create_foreign_key(op.f('fk_inventory_movements_purchase_receipt_item_id_purchase_receipt_items'), 'inventory_movements', 'purchase_receipt_items', ['purchase_receipt_item_id'], ['id'])
    op.create_foreign_key(op.f('fk_inventory_movements_purchase_return_item_id_purchase_return_items'), 'inventory_movements', 'purchase_return_items', ['purchase_return_item_id'], ['id'])
    op.create_check_constraint(
        op.f('ck_inventory_movements_one_source'), 'inventory_movements',
        '(adjustment_item_id IS NOT NULL) + (purchase_receipt_item_id IS NOT NULL) '
        '+ (purchase_return_item_id IS NOT NULL) + (receipt_correction_item_id IS NOT NULL) = 1',
    )
    op.add_column('stock_adjustments', sa.Column('status', sa.String(length=16), server_default='posted', nullable=False))
    op.add_column('stock_adjustments', sa.Column('posted_at', sa.DateTime(), nullable=True))
    op.add_column('stock_adjustments', sa.Column('posted_by', sa.BigInteger(), nullable=True))
    op.add_column('stock_adjustments', sa.Column('cancel_reason', sa.String(length=500), nullable=True))
    op.create_foreign_key(op.f('fk_stock_adjustments_posted_by_users'), 'stock_adjustments', 'users', ['posted_by'], ['id'])
    op.execute("UPDATE stock_adjustments SET posted_at = created_at, posted_by = created_by")


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0002 downgrade requires a live check for stage 2 business records")
    db = op.get_bind()
    has_orders = db.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM purchase_orders)"))
    has_adjustments = db.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM stock_adjustments WHERE kind <> 'opening')"))
    if has_orders or has_adjustments:
        raise RuntimeError("Revision 0002 cannot be downgraded while stage 2 business records exist")
    op.drop_constraint(op.f('ck_inventory_movements_one_source'), 'inventory_movements', type_='check')
    op.drop_constraint(op.f('fk_stock_adjustments_posted_by_users'), 'stock_adjustments', type_='foreignkey')
    op.drop_column('stock_adjustments', 'cancel_reason')
    op.drop_column('stock_adjustments', 'posted_by')
    op.drop_column('stock_adjustments', 'posted_at')
    op.drop_column('stock_adjustments', 'status')
    op.drop_constraint(op.f('fk_inventory_movements_purchase_return_item_id_purchase_return_items'), 'inventory_movements', type_='foreignkey')
    op.drop_constraint(op.f('fk_inventory_movements_purchase_receipt_item_id_purchase_receipt_items'), 'inventory_movements', type_='foreignkey')
    op.drop_constraint(op.f('fk_inventory_movements_receipt_correction_item_id_receipt_correction_items'), 'inventory_movements', type_='foreignkey')
    op.drop_constraint(op.f('uq_inventory_movements_receipt_correction_item_id'), 'inventory_movements', type_='unique')
    op.drop_constraint(op.f('uq_inventory_movements_purchase_return_item_id'), 'inventory_movements', type_='unique')
    op.drop_constraint(op.f('uq_inventory_movements_purchase_receipt_item_id'), 'inventory_movements', type_='unique')
    op.alter_column('inventory_movements', 'adjustment_item_id',
               existing_type=mysql.BIGINT(),
               nullable=False)
    op.drop_column('inventory_movements', 'receipt_correction_item_id')
    op.drop_column('inventory_movements', 'purchase_return_item_id')
    op.drop_column('inventory_movements', 'purchase_receipt_item_id')
    op.drop_constraint(op.f('fk_inventory_balances_pending_adjustment_id_stock_adjustments'), 'inventory_balances', type_='foreignkey')
    op.drop_column('inventory_balances', 'pending_adjustment_id')
    op.drop_table('receipt_correction_items')
    op.drop_table('purchase_return_items')
    op.drop_index(op.f('ix_receipt_corrections_receipt_id'), table_name='receipt_corrections')
    op.drop_table('receipt_corrections')
    op.drop_index(op.f('ix_purchase_returns_receipt_id'), table_name='purchase_returns')
    op.drop_table('purchase_returns')
    op.drop_table('purchase_receipt_items')
    op.drop_index(op.f('ix_purchase_receipts_order_id'), table_name='purchase_receipts')
    op.drop_table('purchase_receipts')
    op.drop_index(op.f('ix_purchase_order_items_product_id'), table_name='purchase_order_items')
    op.drop_table('purchase_order_items')
    op.drop_index(op.f('ix_purchase_orders_supplier_id'), table_name='purchase_orders')
    op.drop_index('ix_purchase_orders_status_date', table_name='purchase_orders')
    op.drop_table('purchase_orders')
    op.drop_table('operation_requests')
