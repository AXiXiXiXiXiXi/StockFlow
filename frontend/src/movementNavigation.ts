import { nextTick } from 'vue'
import type { LocationQuery } from 'vue-router'
import { dateParam } from './dateTime'
import { movementLabels, type MovementKind } from './types'

export interface MovementFilters {
  keyword: string
  fromDate: string
  toDate: string
  kind: MovementKind | ''
  productId: string
}

export function readMovementList(query: LocationQuery) {
  const kind = typeof query.kind === 'string' && Object.hasOwn(movementLabels, query.kind) ? query.kind as MovementKind : ''
  const productId = typeof query.product_id === 'string' && /^[1-9]\d{0,17}$/.test(query.product_id) ? query.product_id : ''
  const page = typeof query.page === 'string' && /^[1-9]\d{0,5}$/.test(query.page) && Number(query.page) <= 100000
    ? Number(query.page) : 1
  const filters: MovementFilters = {
    kind, productId, fromDate: dateParam(query.date_from), toDate: dateParam(query.date_to),
    keyword: typeof query.q === 'string' ? query.q.trim().slice(0, 120) : '',
  }
  return { filters, page }
}

export function movementListQuery(filters: MovementFilters, page: number) {
  const query: Record<string, string> = {}
  if (filters.keyword.trim()) query.q = filters.keyword.trim()
  if (filters.productId) query.product_id = filters.productId
  if (filters.fromDate) query.date_from = filters.fromDate
  if (filters.toDate) query.date_to = filters.toDate
  if (filters.kind) query.kind = filters.kind
  if (page > 1) query.page = String(page)
  return query
}

export function movementReturn(query: LocationQuery) {
  if (query.from !== 'movements') return
  const state = readMovementList(query)
  return { name: 'movements', query: movementListQuery(state.filters, state.page) }
}

export async function focusMovementSource(query: LocationQuery, hash: string) {
  if (query.from !== 'movements' || !/^#(?:shipment|sales-return|shipment-correction|receipt|purchase-return|receipt-correction)-[1-9]\d*$/.test(hash)) return
  await nextTick()
  const source = document.getElementById(hash.slice(1))
  source?.focus({ preventScroll: true })
  source?.scrollIntoView({ block: 'start' })
}
