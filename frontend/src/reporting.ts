import type { PageResult } from './api'
import type { RoleCode } from './types'

export const transactionLabels = {
  sales_shipment: '销售出库', shipment_correction: '出库更正', sales_return: '销售退货',
  purchase_receipt: '采购入库', receipt_correction: '收货更正', purchase_return: '采购退货',
}

export type TransactionKind = keyof typeof transactionLabels

export interface ReportMetrics {
  transaction_count: number
  shipped_quantity: number
  sales_return_quantity: number
  received_quantity: number
  purchase_return_quantity: number
  sales_amount: string
  sales_return_amount: string
  purchase_amount: string
  purchase_return_amount: string
  net_sales_quantity: number
  net_sales_amount: string
  net_purchase_amount: string
}

export interface ReportDay extends ReportMetrics {
  business_date: string
}

export interface ReportProduct extends ReportMetrics {
  product_id: number
  name: string
  sku: string
  base_unit: string
}

export interface ReportCategory {
  category_id: number | null
  name: string
  quantity: number
}

export interface ReportTransaction {
  kind: TransactionKind
  line_id: number
  order_type: 'purchase' | 'sales'
  order_id: number
  order_number: string
  document_id: number
  original_document_id: number
  business_date: string
  posted_at: string
  sku: string
  product_name: string
  base_unit: string
  quantity: number
  amount: string
  net_sales_quantity: number
  net_sales_amount: string
  net_purchase_amount: string
}

export interface ReportOverview {
  date_from: string
  date_to: string
  totals: ReportMetrics
  daily: ReportDay[]
  products: ReportProduct[]
  categories: ReportCategory[]
  transactions: PageResult<ReportTransaction>
}

export type QueueKey = 'pending_receipts' | 'pending_shipments' | 'draft_sales' | 'pending_adjustments' | 'adjustment_conflicts'
  | 'pending_product_requests' | 'pending_internal_issues'

export interface WorkQueue {
  key: QueueKey
  count: number
  items: { id: number; number: string; label: string; business_date?: string; created_at: string; status: string }[]
}

export interface WorkspaceData {
  role: RoleCode
  queues: WorkQueue[]
  stock_alert_count: number
}

const countFormat = new Intl.NumberFormat('zh-CN')

export function formatCount(value: number) {
  return countFormat.format(value)
}

export function formatMoney(amount: string) {
  const [integer, decimals = '00'] = amount.replace(/^-/, '').split('.')
  return (amount.startsWith('-') ? '-¥' : '¥') + integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + '.' + decimals
}
