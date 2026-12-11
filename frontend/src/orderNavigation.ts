import type { LocationQuery } from 'vue-router'
import { dateParam } from './dateTime'
import { salesStatusLabels } from './sales'
import type { SalesStatus } from './sales'

export type OrderKind = 'purchase' | 'sales'
export type OrderList = OrderKind | 'orders'
type OrderOrigin = OrderList | 'home'

const destinations = {
  purchase: { path: '/purchase/orders', label: '返回采购订单' },
  sales: { path: '/sales/orders', label: '返回销售订单' },
  orders: { path: '/orders', label: '返回订单查询' },
  home: { path: '/', label: '返回工作台' },
}

export const orderListPath = (list: OrderList) => destinations[list].path

export interface OrderFilters {
  keyword: string
  status: '' | SalesStatus | 'pending'
  kind: '' | OrderKind
  fromDate: string
  toDate: string
}

export function readOrderList(list: OrderList, query: LocationQuery) {
  const pendingParam = list === 'purchase' ? query.receivable : list === 'sales' ? query.fulfillable : null
  const status = typeof query.status === 'string' && Object.hasOwn(salesStatusLabels, query.status)
    ? query.status as SalesStatus : ''
  const filters: OrderFilters = {
    keyword: typeof query.q === 'string' ? query.q.trim().slice(0, 120) : '',
    status: pendingParam === '1' || pendingParam === 'true' ? 'pending' : status,
    kind: list === 'orders' && (query.kind === 'purchase' || query.kind === 'sales') ? query.kind : '',
    fromDate: dateParam(query.date_from),
    toDate: dateParam(query.date_to),
  }
  const page = typeof query.page === 'string' && /^[1-9]\d{0,5}$/.test(query.page) && Number(query.page) <= 100000
    ? Number(query.page) : 1
  return { filters, page }
}

export function orderListQuery(list: OrderList, filters: OrderFilters, page: number) {
  const query: Record<string, string> = {}
  if (filters.keyword.trim()) query.q = filters.keyword.trim()
  if (filters.fromDate) query.date_from = filters.fromDate
  if (filters.toDate) query.date_to = filters.toDate
  if (filters.status === 'pending') {
    if (list === 'purchase') query.receivable = '1'
    if (list === 'sales') query.fulfillable = '1'
  } else if (filters.status) {
    query.status = filters.status
  }
  if (list === 'orders' && filters.kind) query.kind = filters.kind
  if (page > 1) query.page = String(page)
  return query
}

export function orderLink(path: string, from: OrderOrigin, query: LocationQuery = {}) {
  if (from === 'home') return { path, query: { from } }
  const { filters, page } = readOrderList(from, query)
  return { path, query: { ...orderListQuery(from, filters, page), from } }
}

export function orderReturn(kind: OrderKind, query: LocationQuery) {
  let from: OrderOrigin = kind
  if (query.from === 'home') from = 'home'
  if (query.from === 'orders' && (query.kind === undefined || query.kind === kind)) from = 'orders'
  const params = from !== 'home' && query.from === from ? readOrderList(from, query) : null
  const destination = destinations[from]
  return {
    from,
    label: destination.label,
    to: {
      path: destination.path,
      query: params && from !== 'home' ? orderListQuery(from, params.filters, params.page) : {},
    },
  }
}
