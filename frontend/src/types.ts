export type RoleCode = 'admin' | 'purchasing' | 'sales' | 'warehouse'

export interface Role {
  code: RoleCode
  name: string
}

export interface Account {
  id: number
  username: string
  display_name: string
  primary_role_code: RoleCode
  roles: Role[]
  active: boolean
  created_at: string
}

export interface UserSession {
  user: Account
  permissions: string[]
  csrf_token: string
}

export interface Category {
  id: number
  name: string
  active: boolean
}

export interface Product {
  id: number
  sku: string
  name: string
  category_id: number
  category: Category
  base_unit: string
  purchase_unit: string
  pack_size: number
  low_stock_threshold: number | null
  active: boolean
}

export interface Supplier {
  id: number
  code: string
  name: string
  contact_name: string
  phone: string
  note: string
  active: boolean
}

export interface Balance {
  product_id: number
  product: Product
  on_hand: number
  reserved: number
  available: number
  opened_at: string | null
  pending_adjustment_id: number | null
}

export interface Movement {
  id: number
  product_id: number
  sku: string
  product_name: string
  base_unit: string
  kind: string
  quantity_delta: number
  reserved_delta: number
  on_hand_after: number
  reserved_after: number
  business_date: string
  adjustment_id: number | null
  internal_issue_id: number | null
  internal_issue_accessible: boolean
  purchase_order_id: number | null
  sales_order_id: number | null
  source_id: number
  actor_name: string
  created_at: string
}

export const movementLabels = {
  sales_shipment: '销售出库', internal_use: '内部领用', internal_damage: '报损出库', adjustment: '库存调整',
  purchase_receipt: '采购入库', purchase_return: '采购退货', receipt_correction: '收货更正',
  sales_reserve: '销售预留', sales_release: '释放预留', sales_return: '销售退货', shipment_correction: '出库更正',
  opening: '期初录入',
} as const
export type MovementKind = keyof typeof movementLabels

export interface Adjustment {
  id: number
  kind: 'opening' | 'adjustment'
  status: 'posted' | 'pending' | 'cancelled'
  business_date: string
  created_at: string
  note: string
  created_by: number
  posted_at: string | null
  posted_by: number | null
  cancel_reason: string | null
  items: {
    id: number; product_id: number; quantity_delta: number
    book_quantity_at_count: number | null; counted_quantity: number | null
    product: Pick<Product, 'id' | 'sku' | 'name' | 'base_unit'>
  }[]
  next_action: 'coordinate' | 'review' | null
  can_post: boolean
  preview: {
    product_id: number; on_hand: number; reserved: number; projected_on_hand: number; reservation_gap: number
    orders: { order_id: number; order_number: string; customer_name: string; quantity: number }[]
  }[]
}

export interface Audit {
  id: number
  actor_id: number | null
  action: string
  target_type: string
  target_id: number | null
  result: 'success' | 'failure'
  details: Record<string, unknown>
  created_at: string
}
