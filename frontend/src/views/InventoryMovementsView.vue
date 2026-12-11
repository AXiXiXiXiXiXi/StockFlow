<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter, type RouteLocationRaw } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import { api, errorMessage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import { dateParam, formatDateTime } from '../dateTime'
import { useListing } from '../listing'
import { movementListQuery, readMovementList, type MovementFilters } from '../movementNavigation'
import { can } from '../session'
import { movementLabels, type Adjustment, type Movement, type MovementKind } from '../types'

const route = useRoute()
const router = useRouter()
const { rows, page: fetchedPage, total, pageSize, loading, error, load } = useListing<Movement>('/inventory/movements')
const applied = computed(() => readMovementList(route.query))
const filters = ref({ ...applied.value.filters })
const filterError = ref('')
const lastPage = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const page = computed(() => Math.min(fetchedPage.value, lastPage.value))
let loadVersion = 0

function location(criteria: MovementFilters, number: number) {
  return { name: 'movements', query: movementListQuery(criteria, number) }
}
async function refresh() {
  const version = ++loadVersion
  const state = applied.value
  const query = movementListQuery(state.filters, 1)
  if (state.filters.productId) delete query.q
  fetchedPage.value = state.page
  await load(query)
  if (loadVersion !== version || route.name !== 'movements' || applied.value !== state || error.value) return
  if (state.page > lastPage.value) await router.replace(location(state.filters, lastPage.value))
}
function search() {
  const { fromDate, toDate } = filters.value
  filterError.value = ''
  if ((fromDate && !dateParam(fromDate)) || (toDate && !dateParam(toDate))) {
    filterError.value = '请输入有效的业务日期。'
    return
  }
  if (fromDate && toDate && fromDate > toDate) {
    filterError.value = '开始日期不能晚于结束日期。'
    return
  }
  const target = location(filters.value, 1)
  if (router.resolve(target).fullPath === route.fullPath) return refresh()
  return router.replace(target)
}
function clearFilters() {
  filters.value = readMovementList({}).filters
  return search()
}
function changePage(number: number) {
  if (loading.value || number === applied.value.page) return
  return router.replace(location(applied.value.filters, number))
}
watch(() => route.name === 'movements' ? route.query : null, (query) => {
  if (!query) return
  filters.value = { ...applied.value.filters }
  filterError.value = ''
  void refresh()
}, { immediate: true })

const sources = {
  sales_shipment: ['出库单', 'shipment'],
  sales_return: ['销售退货单', 'sales-return'],
  shipment_correction: ['出库更正单', 'shipment-correction'],
  purchase_receipt: ['入库单', 'receipt'],
  purchase_return: ['采购退货单', 'purchase-return'],
  receipt_correction: ['收货更正单', 'receipt-correction'],
} as const

function number(prefix: string, id: number) {
  return prefix + '-' + String(id).padStart(6, '0')
}
function sourceFor(row: Movement): { label: string; parent?: string; to?: RouteLocationRaw } {
  const query = { ...movementListQuery(applied.value.filters, applied.value.page), from: 'movements' }
  const source = sources[row.kind as keyof typeof sources]
  const label = source ? source[0] + ' #' + row.source_id : '#' + row.source_id
  const hash = source ? '#' + source[1] + '-' + row.source_id : undefined
  if (row.sales_order_id) {
    const parent = number('SO', row.sales_order_id)
    return { label: source ? label : parent, parent: source ? parent : undefined, to: can('sales:read')
      ? { name: 'sales-order', params: { orderId: row.sales_order_id }, query, hash } : undefined }
  }
  if (row.purchase_order_id) {
    return { label, parent: number('PO', row.purchase_order_id), to: can('purchase:read')
      ? { name: 'purchase-order', params: { orderId: row.purchase_order_id }, query, hash } : undefined }
  }
  if (row.internal_issue_id) {
    return { label: number(row.kind === 'internal_use' ? 'LY' : 'BS', row.internal_issue_id),
      to: row.internal_issue_accessible ? { name: 'internal-issues', query: { ...query, issue: row.internal_issue_id } } : undefined }
  }
  if (row.adjustment_id) return { label: (row.kind === 'opening' ? '期初单 #' : '调整单 #') + row.adjustment_id }
  return { label }
}
const entries = computed(() => rows.value.map((row) => ({
  row, source: sourceFor(row), kindLabel: movementLabels[row.kind as MovementKind] ?? row.kind,
})))
const adjustment = ref<Adjustment>()
const adjustmentTitle = ref('')
const adjustmentOpen = ref(false)
const adjustmentLoading = ref(false)
const adjustmentError = ref('')
let detailVersion = 0

async function openAdjustment(id: number, title: string) {
  const version = ++detailVersion
  adjustment.value = undefined
  adjustmentTitle.value = title
  adjustmentError.value = ''
  adjustmentLoading.value = true
  adjustmentOpen.value = true
  try {
    const result = await api<Adjustment>('/inventory/adjustments/' + id)
    if (version === detailVersion) adjustment.value = result
  } catch (failure) {
    if (version === detailVersion) adjustmentError.value = errorMessage(failure)
  } finally {
    if (version === detailVersion) adjustmentLoading.value = false
  }
}
const signed = (value: number) => (value > 0 ? '+' : '') + value
</script>

<template>
  <PageHeading title="库存流水" summary="按商品、业务日期和业务类型追溯库存及预留，查看源单据。" />
  <section class="panel">
    <form class="toolbar movement-filters" @submit.prevent="search">
      <el-input v-model="filters.keyword" :prefix-icon="Search" maxlength="120" placeholder="按商品名称或编号搜索"
        aria-label="搜索商品" clearable @input="filters.productId = ''" @clear="filters.productId = ''; search()" />
      <label>开始日期<input v-model="filters.fromDate" type="date" class="native-input" aria-label="开始日期" /></label>
      <label>结束日期<input v-model="filters.toDate" type="date" class="native-input" aria-label="结束日期" /></label>
      <el-select v-model="filters.kind" aria-label="业务类型" placeholder="全部业务类型">
        <el-option label="全部业务类型" value="" />
        <el-option v-for="(label, kind) in movementLabels" :key="kind" :label="label" :value="kind" />
      </el-select>
      <el-button type="primary" native-type="submit">查询</el-button>
      <el-button @click="clearFilters">清空筛选</el-button>
      <small v-if="filters.productId" class="field-hint movement-selected">已锁定此商品。修改搜索词可查其他商品。</small>
    </form>
    <el-alert v-if="filterError || error" class="table-alert" type="error" show-icon :title="filterError || error" :closable="false">
      <el-button v-if="error && !filterError" text @click="refresh">重试</el-button>
    </el-alert>
    <div v-loading="loading" :aria-busy="loading">
      <p v-if="!entries.length && !loading && !error" class="movement-empty">暂无符合筛选的库存流水</p>
      <template v-if="entries.length">
        <div class="movement-grid movement-heading" aria-hidden="true">
          <span>业务日期 / 入账时间</span><span>商品 / 编号</span><span>业务类型</span>
          <span>实物变动</span><span>预留变动</span><span>库存 / 预留余额</span><span>操作人</span><span>来源单据</span>
        </div>
        <ul class="movement-list" aria-label="库存流水记录">
          <li v-for="{ row, source, kindLabel } in entries" :key="row.id" class="movement-grid movement-row">
            <div class="movement-date"><span class="movement-field">业务日期</span>{{ row.business_date }}<small>{{ formatDateTime(row.created_at) }}</small></div>
            <div class="movement-product"><strong>{{ row.product_name }}</strong><small>{{ row.sku }}</small></div>
            <div class="movement-kind">
              <span class="status" :class="{ 'status-attention': row.kind === 'internal_damage', 'status-active': row.kind === 'internal_use' }">{{ kindLabel }}</span>
            </div>
            <div class="movement-change"><span class="movement-field">实物变动</span><strong :class="{ positive: row.quantity_delta > 0 }">{{ signed(row.quantity_delta) }} {{ row.base_unit }}</strong></div>
            <div class="movement-change"><span class="movement-field">预留变动</span>{{ signed(row.reserved_delta) }} {{ row.base_unit }}</div>
            <div class="movement-balance"><span class="movement-field">库存 / 预留余额</span>{{ row.on_hand_after }} / {{ row.reserved_after }} {{ row.base_unit }}</div>
            <div class="movement-actor"><span class="movement-field">操作人</span>{{ row.actor_name }}</div>
            <div class="movement-source">
              <span class="movement-field">来源单据</span>
              <el-button v-if="row.adjustment_id" text type="primary" @click="openAdjustment(row.adjustment_id, source.label)">{{ source.label }}</el-button>
              <RouterLink v-else-if="source.to" class="table-link" :to="source.to">{{ source.label }}</RouterLink>
              <span v-else>{{ source.label }}</span>
              <small v-if="source.parent">{{ source.parent }}</small>
            </div>
          </li>
        </ul>
      </template>
    </div>
    <div class="table-footer">
      <span>{{ total }} 条记录</span>
      <el-pagination :current-page="page" :page-size="pageSize" :total="total" :pager-count="5" :disabled="loading"
        layout="prev, pager, next" @update:current-page="changePage" />
    </div>
  </section>
  <el-dialog v-model="adjustmentOpen" :title="adjustmentTitle" width="min(640px, 94vw)">
    <div v-loading="adjustmentLoading" :aria-busy="adjustmentLoading" class="movement-document">
      <el-alert v-if="adjustmentError" :title="adjustmentError" type="error" show-icon :closable="false" />
      <template v-if="adjustment">
        <dl class="document-facts">
          <dt>业务日期</dt><dd>{{ adjustment.business_date }}</dd>
          <dt>录入时间</dt><dd>{{ formatDateTime(adjustment.created_at) }}</dd>
          <template v-if="adjustment.posted_at"><dt>入账时间</dt><dd>{{ formatDateTime(adjustment.posted_at) }}</dd></template>
          <dt>录入依据</dt><dd>{{ adjustment.note }}</dd>
        </dl>
        <ul class="confirmation-list action-form" aria-label="来源商品明细">
          <li v-for="item in adjustment.items" :key="item.id">
            <span>{{ item.product.name }} · {{ item.product.sku }}</span>
            <strong>{{ signed(item.quantity_delta) }} {{ item.product.base_unit }}</strong>
          </li>
        </ul>
      </template>
    </div>
    <template #footer><el-button @click="adjustmentOpen = false">返回库存流水</el-button></template>
  </el-dialog>
</template>

<style scoped>
.movement-filters label { display: inline-flex; align-items: center; gap: 6px; color: var(--muted); }
.movement-selected { flex-basis: 100%; }
.movement-grid {
  display: grid; align-items: center; gap: 8px 14px; padding: 11px 16px;
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.3fr) minmax(0, .85fr) repeat(2, minmax(0, .7fr))
    minmax(0, 1fr) minmax(0, .7fr) minmax(0, 1.1fr);
}
.movement-heading { color: var(--muted); background: var(--canvas); font-weight: 650; }
.movement-list { list-style: none; padding: 0; margin: 0; }
.movement-row { border-bottom: 1px solid var(--line-subtle); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.movement-row small, .movement-field { display: block; color: var(--muted); font-size: 12px; }
.movement-field { display: none; }
.movement-source .el-button { padding-inline: 0; margin: 0; }
.movement-empty { margin: 0; padding: 16px; color: var(--muted); }
.movement-document { min-height: 60px; overflow-wrap: anywhere; }
@media (max-width: 1050px) {
  .movement-heading { display: none; }
  .movement-row { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
  .movement-product { grid-column: 1; grid-row: 1; }
  .movement-kind { grid-column: 2; grid-row: 1; justify-self: end; }
  .movement-field { display: block; }
  .movement-source { grid-column: 1 / -1; }
  .movement-source a { display: inline-flex; align-items: center; min-height: 36px; }
}
</style>
