export type SalesStatus = 'draft' | 'confirmed' | 'partial' | 'completed' | 'closed'

export const salesStatusLabels: Record<SalesStatus, string> = {
  draft: '草稿', confirmed: '待发货', partial: '部分出库', completed: '已完成', closed: '已关闭',
}

export const salesProgressLabels: Record<SalesStatus, string> = {
  draft: '草稿待确认', confirmed: '待发货', partial: '部分已发', completed: '全部发完', closed: '余量已关闭',
}

export interface SalesOrderItem {
  id: number
  product_id: number
  sku: string
  product_name: string
  base_unit: string
  unit_price: string
  ordered_quantity: number
  reserved_quantity: number
  shipped_quantity: number
  closed_quantity: number
  returned_quantity: number
  remaining_quantity: number
}

export interface SalesOrder {
  id: number
  number: string
  customer_name: string
  business_date: string
  status: SalesStatus
  revision: number
  note: string
  created_at: string
  confirmed_at: string | null
  closed_at: string | null
  close_reason: string | null
  items: SalesOrderItem[]
}

export function salesProgressSummary(order: SalesOrder) {
  if (order.status === 'draft') return `${order.items.length} 种商品`

  const shipped = order.items.filter((item) => item.shipped_quantity === item.ordered_quantity).length
  const pending = order.items.filter((item) => item.remaining_quantity > 0).length
  const closed = order.items.filter((item) => item.closed_quantity > 0).length
  return [
    shipped && `${shipped} 种已发齐`,
    pending && `${pending} 种仍待发`,
    closed && `${closed} 种余量已关闭`,
  ].filter(Boolean).join(' · ')
}

interface SalesPosting {
  id: number
  business_date: string
  created_at: string
  note: string
}

export interface ShipmentItem {
  id: number
  order_item_id: number
  quantity: number
  effective_quantity: number
  returned_quantity: number
  amount: string
}

export interface Shipment extends SalesPosting {
  items: ShipmentItem[]
}

export interface ShipmentPreviewLine {
  order_item_id: number
  sku: string
  product_name: string
  base_unit: string
  remaining_quantity: number
  on_hand: number | null
  shippable_quantity: number
  pack_size: number | null
  stock_note: string | null
}

export interface SalesDetail extends SalesOrder {
  shipments: Shipment[]
  returns: (SalesPosting & { shipment_id: number; items: {
    shipment_item_id: number; quantity: number; restocked_quantity: number; damaged_quantity: number; damage_reason: string; amount: string
  }[] })[]
  corrections: (SalesPosting & { shipment_id: number; items: {
    shipment_item_id: number; quantity_delta: number; amount_delta: string
  }[] })[]
}

export interface StockIssue {
  product_name: string
  sku: string
  base_unit: string
  required: number
  available: number
  pending_adjustment_id: number | null
}
