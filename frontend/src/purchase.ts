export type PurchaseStatus = 'draft' | 'confirmed' | 'partial' | 'completed' | 'closed'

export const purchaseStatusLabels: Record<PurchaseStatus, string> = {
  draft: '草稿', confirmed: '待收货', partial: '部分收货', completed: '已完成', closed: '已关闭',
}

export interface PurchasePackaging {
  base_unit: string
  purchase_unit: string
  pack_size: number
}

export interface PurchaseProduct extends PurchasePackaging {
  id: number
  sku: string
  name: string
}

export interface PurchaseOrderItem extends PurchasePackaging {
  id: number
  product_id: number
  sku: string
  product_name: string
  packages: number
  unit_price: string
  ordered_quantity: number
  received_quantity: number
  closed_quantity: number
  returned_quantity: number
  remaining_quantity: number
  received_amount: string
  returned_amount: string
}

export interface DraftCopyPreview {
  number: string
  supplier_name: string
  supplier: { id: number; name: string } | null
  items: PurchaseOrderItem[]
  products: PurchaseProduct[]
}

export interface PurchaseOrder {
  id: number
  number: string
  supplier_id: number
  supplier_name: string
  business_date: string
  status: PurchaseStatus
  revision: number
  note: string
  created_at: string
  confirmed_at: string | null
  closed_at: string | null
  close_reason: string | null
  items: PurchaseOrderItem[]
}

export interface ReceiptItem {
  id: number
  order_item_id: number
  quantity: number
  input_quantity: number
  input_unit: string
  effective_quantity: number
  returned_quantity: number
  amount: string
}

interface Posting {
  id: number
  note: string
  business_date: string
  created_at: string
  created_by: number
}

export interface Receipt extends Posting {
  items: ReceiptItem[]
}

export interface PurchaseDetail extends PurchaseOrder {
  receipts: Receipt[]
  returns: (Posting & { receipt_id: number; items: { receipt_item_id: number; quantity: number; amount: string }[] })[]
  corrections: (Posting & { receipt_id: number; items: { receipt_item_id: number; quantity_delta: number; amount_delta: string }[] })[]
}

