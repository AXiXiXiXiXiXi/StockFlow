<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Delete, Plus } from '@element-plus/icons-vue'
import { api, ApiError, errorMessage, getPage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import { formatDateTime } from '../dateTime'
import { useListing } from '../listing'
import { localBusinessDate, usePostingRequest } from '../posting'
import { can } from '../session'
import type { Adjustment, Balance } from '../types'

const { rows, page, total, pageSize, loading, error, load } = useListing<Adjustment>('/inventory/adjustments')
const today = localBusinessDate()
const route = useRoute()
const status = ref(route.query.status === 'pending' ? 'pending' : '')
const conflictsOnly = ref(route.query.conflicts === '1')
const draftOpen = ref(false)
const documentOpen = ref(false)
const current = ref<Adjustment>()
const busy = ref(false)
const reading = ref(false)
const draftError = ref('')
const dialogError = ref('')
const notice = ref('')
const reason = ref('')
const date = ref(today)
const cancelling = ref(false)
const cancelReason = ref('')
const products = ref<Balance[]>([])
const post = usePostingRequest()
const statusLabels = { pending: '待处理', posted: '已入账', cancelled: '已取消' }
const actionLabels = { coordinate: '等销售协调', review: '待仓库复核入账' }
let lineKey = 0
let searchId = 0
let detailRequest = 0
type CountLine = { key: number; product_id?: number; counted?: number; balance?: Balance; stale?: boolean }
const emptyLine = (): CountLine => ({ key: ++lineKey })
const draft = ref([emptyLine()])
const selected = computed(() => new Set(draft.value.map((line) => line.product_id)))
const balanceById = computed(() => new Map(products.value.map((item) => [item.product_id, item])))
const detailLines = computed(() => {
  const preview = new Map(current.value?.preview.map((line) => [line.product_id, line]))
  return current.value?.items.map((line) => ({ ...line, preview: preview.get(line.product_id) })) ?? []
})

function refresh() {
  return load({ kind: 'adjustment', status: status.value, conflicts: conflictsOnly.value || undefined })
}
function search() {
  page.value = 1
  void refresh()
}
async function searchProducts(query = '') {
  const id = ++searchId
  try {
    const result = await getPage<Balance>('/inventory/balances', { q: query, page_size: 30 })
    if (id !== searchId) return
    const used = products.value.filter((item) => selected.value.has(item.product_id))
    products.value = [...new Map([...used, ...result.data].map((item) => [item.product_id, item])).values()]
  } catch (failure) {
    if (id === searchId) draftError.value = errorMessage(failure)
  }
}
function start() {
  draft.value = [emptyLine()]
  date.value = today
  reason.value = ''
  draftError.value = ''
  draftOpen.value = true
  void searchProducts()
}
function setCountProduct(row: CountLine) {
  row.balance = row.product_id ? balanceById.value.get(row.product_id) : undefined
  row.counted = undefined
  row.stale = false
}

async function reloadBook(row: CountLine) {
  if (!row.product_id || busy.value) return
  busy.value = true
  try {
    const result = await getPage<Balance>('/inventory/balances', { product_id: row.product_id })
    const updated = result.data[0]
    if (!updated) {
      draftError.value = '该商品的库存余额已不存在，请重新选择商品'
      return
    }
    row.balance = updated
    row.counted = undefined
    row.stale = false
    draftError.value = ''
  } catch (failure) {
    draftError.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}

async function save() {
  if (busy.value) return
  draftError.value = ''
  if (!date.value || !reason.value.trim() || draft.value.some((item) => !item.balance || item.stale
    || item.counted == null || item.counted === item.balance.on_hand)) {
    draftError.value = '请核对账面，填写商品的实际盘点数量、日期和原因。实盘与账面相同的商品可移除。'
    return
  }
  busy.value = true
  try {
    const result = await post<Adjustment>('/inventory/adjustments', {
      business_date: date.value, note: reason.value.trim(),
      items: draft.value.map(({ balance, counted }) => ({
        product_id: balance!.product_id, expected_on_hand: balance!.on_hand, counted_quantity: counted,
      })),
    })
    draftOpen.value = false
    notice.value = result.status === 'pending'
      ? '已登记差异。请先处理预留冲突，再继续入账。' : '库存调整已入账'
    await refresh()
  } catch (failure) {
    draftError.value = errorMessage(failure)
    if (failure instanceof ApiError && failure.code === 'STOCK_COUNT_CHANGED') {
      const product = (failure.details as { product_id: number }).product_id
      const item = draft.value.find((line) => line.product_id === product)
      if (item) item.stale = true
    }
  } finally {
    busy.value = false
  }
}
async function readDetail(id: number) {
  const request = ++detailRequest
  reading.value = true
  try {
    const result = await api<Adjustment>('/inventory/adjustments/' + id)
    if (request === detailRequest) current.value = result
  } catch (failure) {
    if (request === detailRequest) dialogError.value = errorMessage(failure)
  } finally {
    if (request === detailRequest) reading.value = false
  }
}
function show(id: number) {
  current.value = undefined
  cancelling.value = false
  cancelReason.value = ''
  dialogError.value = ''
  documentOpen.value = true
  void readDetail(id)
}
async function refreshDetail() {
  if (!current.value || reading.value || busy.value) return
  dialogError.value = ''
  await readDetail(current.value.id)
  await refresh()
}

function orderLink(orderId: number) {
  return { path: '/sales/orders/' + orderId, query: {
    from: 'adjustment', adjustment: String(current.value?.id), conflicts: conflictsOnly.value ? '1' : undefined,
  } }
}
async function resolve(cancel = false) {
  if (!current.value || busy.value || reading.value || (!cancel && !current.value.can_post)) return
  const id = current.value.id
  dialogError.value = ''
  if (cancel && !cancelReason.value.trim()) {
    dialogError.value = '请填写取消原因'
    return
  }
  busy.value = true
  try {
    current.value = await api<Adjustment>('/inventory/adjustments/' + id + (cancel ? '/cancel' : '/post'), {
      method: 'POST', ...(cancel ? { body: { note: cancelReason.value.trim() } } : {}),
    })
    notice.value = cancel ? '待处理调整已取消' : '库存调整已入账'
    documentOpen.value = false
    await refresh()
  } catch (failure) {
    dialogError.value = errorMessage(failure)
    await readDetail(id)
  } finally {
    busy.value = false
  }
}
onMounted(() => {
  void refresh()
  const adjustment = route.query.adjustment
  if (typeof adjustment === 'string' && /^\d+$/.test(adjustment)) {
    show(Number(adjustment))
  }
})
</script>

<template>
  <PageHeading title="库存调整" summary="登记盘点发现的账实差异。已知的损耗或内部领用使用「内部领用与报损」。">
    <template v-if="can('inventory:adjust')" #actions><el-button type="primary" :icon="Plus" @click="start">新建调整单</el-button></template>
  </PageHeading>
  <el-alert v-if="notice" :title="notice" type="success" show-icon class="block-alert" @close="notice = ''" />
  <section class="panel">
    <div class="toolbar">
      <el-select v-model="status" aria-label="库存调整状态" @change="search">
        <el-option label="全部状态" value="" />
        <el-option v-for="(label, key) in statusLabels" :key="key" :label="label" :value="key" />
      </el-select>
      <el-checkbox v-model="conflictsOnly" @change="search">仅显示预留冲突</el-checkbox>
      <el-button @click="refresh">刷新</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="table-alert"><el-button text @click="refresh">重试</el-button></el-alert>
    <el-table v-loading="loading" :aria-busy="loading" element-loading-text="加载中…"
      :data="rows" row-key="id" class="data-table" empty-text="暂无库存调整单">
      <el-table-column label="单据编号" min-width="96"><template #default="{ row }">#{{ row.id }}</template></el-table-column>
      <el-table-column label="业务日期 / 单据时间" min-width="177">
        <template #default="{ row }">
          {{ row.business_date }}<small class="field-hint">{{ row.posted_at ? '入账' : '录入' }} {{ formatDateTime(row.posted_at ?? row.created_at) }}</small>
        </template>
      </el-table-column>
      <el-table-column prop="note" label="调整原因" min-width="230" show-overflow-tooltip />
      <el-table-column label="状态" min-width="98">
        <template #default="{ row }"><span class="status" :class="{ 'status-active': row.status === 'posted', 'status-attention': row.status === 'pending' }">{{ statusLabels[row.status as keyof typeof statusLabels] }}</span></template>
      </el-table-column>
      <el-table-column label="下一步" min-width="142">
        <template #default="{ row }">{{ row.next_action ? actionLabels[row.next_action as keyof typeof actionLabels] : '—' }}</template>
      </el-table-column>
      <el-table-column label="操作" width="95" align="right"><template #default="{ row }"><el-button text type="primary" @click="show(row.id)">查看</el-button></template></el-table-column>
    </el-table>
    <div class="table-footer">
      <span>{{ total }} 条记录</span><el-pagination v-model:current-page="page" :page-size="pageSize" :total="total" :pager-count="5" layout="prev, pager, next" @current-change="refresh" />
    </div>
  </section>
  <el-dialog v-model="draftOpen" title="新建调整单" width="min(670px, 94vw)" :close-on-click-modal="false" :show-close="!busy">
    <el-alert v-if="draftError" :title="draftError" type="error" show-icon :closable="false" class="block-alert" />
    <el-form label-position="top" @submit.prevent="save">
      <div class="form-grid">
        <el-form-item label="业务日期" required><input v-model="date" type="date" class="native-input" aria-label="业务日期" :max="today" /></el-form-item>
        <el-form-item label="调整原因" required><el-input v-model="reason" maxlength="500" /></el-form-item>
      </div>
      <p class="field-hint block-alert">填写实际盘到的数量，系统会计算差额。</p>
      <div v-for="(row, index) in draft" :key="row.key" class="opening-line">
        <el-form-item :label="'商品 ' + (index + 1)" required>
          <el-select v-model="row.product_id" filterable remote :remote-method="searchProducts" placeholder="搜索商品名称或编号"
            :disabled="busy" @change="setCountProduct(row)">
            <el-option v-for="item in products" :key="item.product_id" :value="item.product_id" :label="item.product.name + ' · ' + item.product.sku"
              :disabled="Boolean(item.pending_adjustment_id || (selected.has(item.product_id) && row.product_id !== item.product_id))" />
          </el-select>
          <small v-if="row.balance" class="field-hint">
            账面 {{ row.balance.on_hand }} {{ row.balance.product.base_unit }} · 已预留 {{ row.balance.reserved }} {{ row.balance.product.base_unit }}
          </small>
          <el-button v-if="row.stale" text :disabled="busy" @click="reloadBook(row)">刷新账面并重新盘点</el-button>
        </el-form-item>
        <el-form-item :label="'实盘数量' + (row.balance ? '（' + row.balance.product.base_unit + '）' : '')" required>
          <el-input-number v-model="row.counted" :aria-label="'商品 ' + (index + 1) + ' 实盘数量'"
            :disabled="busy || !row.balance || row.stale" :min="0" :max="Number.MAX_SAFE_INTEGER" :precision="0" controls-position="right" />
          <small v-if="row.balance && row.counted != null" class="field-hint">
            差额 {{ row.counted - row.balance.on_hand }} {{ row.balance.product.base_unit }}
          </small>
        </el-form-item>
        <el-button text :icon="Delete" :disabled="draft.length === 1" :aria-label="'移除商品 ' + (index + 1)" @click="draft.splice(index, 1)" />
      </div>
      <el-button :icon="Plus" :disabled="draft.length >= 100" @click="draft.push(emptyLine())">添加商品</el-button>
      <div class="dialog-actions">
        <el-button :disabled="busy" @click="draftOpen = false">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy">确认调整</el-button>
      </div>
    </el-form>
  </el-dialog>
  <el-dialog v-model="documentOpen" :title="current ? '库存调整 #' + current.id : '库存调整详情'" width="min(750px, 94vw)" :show-close="!busy">
    <el-alert v-if="dialogError" :title="dialogError" type="error" show-icon :closable="false" class="block-alert" />
    <p v-if="reading" role="status">正在读取库存差异…</p>
    <template v-if="current">
      <dl class="document-facts">
        <dt>业务日期</dt><dd>{{ current.business_date }}</dd>
        <dt>录入时间</dt><dd>{{ formatDateTime(current.created_at) }}</dd>
        <template v-if="current.posted_at"><dt>入账时间</dt><dd>{{ formatDateTime(current.posted_at) }}</dd></template>
        <dt>调整原因</dt><dd>{{ current.note }}</dd>
        <dt>状态</dt><dd>{{ statusLabels[current.status] }}</dd>
        <template v-if="current.next_action"><dt>下一步</dt><dd>{{ actionLabels[current.next_action] }}</dd></template>
        <template v-if="current.cancel_reason"><dt>取消原因</dt><dd>{{ current.cancel_reason }}</dd></template>
      </dl>
      <section v-for="line in detailLines" :key="line.id" class="count-line">
        <h3>{{ line.product.name }} <small>{{ line.product.sku }} · {{ line.product.base_unit }}</small></h3>
        <small v-if="line.counted_quantity == null" class="field-hint">此单登记时仅记录了差额。</small>
        <dl class="count-values">
          <div><dt>盘点时账面</dt><dd>{{ line.book_quantity_at_count ?? '—' }}</dd></div>
          <div><dt>登记实盘</dt><dd>{{ line.counted_quantity ?? '—' }}</dd></div>
          <div><dt>登记差额</dt><dd>{{ line.quantity_delta > 0 ? '+' : '' }}{{ line.quantity_delta }}</dd></div>
        </dl>
        <template v-if="line.preview">
          <dl class="count-values">
            <div><dt>当前账面</dt><dd>{{ line.preview.on_hand }}</dd></div>
            <div><dt>当前已预留</dt><dd>{{ line.preview.reserved }}</dd></div>
            <div><dt>预计入账后库存</dt><dd>{{ line.preview.projected_on_hand }}</dd></div>
            <div><dt>预留缺口</dt><dd>{{ line.preview.reservation_gap }}</dd></div>
          </dl>
          <p v-if="line.preview.reservation_gap" class="count-warning">请销售先协调 {{ line.preview.reservation_gap }} {{ line.product.base_unit }}的预留缺口。</p>
          <p v-else-if="line.preview.projected_on_hand < 0" class="count-warning">预计库存低于零，请仓库重新盘点。</p>
          <ul v-if="line.preview.orders.length" class="count-orders" aria-label="占用预留的销售单">
            <li v-for="order in line.preview.orders" :key="order.order_id">
              <RouterLink class="table-link" :to="orderLink(order.order_id)">{{ order.order_number }}</RouterLink>
              <span>{{ order.customer_name || '散客' }} · 本商品预留 {{ order.quantity }} {{ line.product.base_unit }}</span>
            </li>
          </ul>
        </template>
      </section>
      <el-form v-if="cancelling" label-position="top" class="action-form" @submit.prevent="resolve(true)">
        <el-form-item label="取消原因" required><el-input v-model="cancelReason" maxlength="500" /></el-form-item>
      </el-form>
    </template>
    <template v-if="current?.status === 'pending'" #footer>
      <el-button :disabled="reading || busy" @click="refreshDetail">刷新核对</el-button>
      <template v-if="can('inventory:adjust')">
        <el-button v-if="!cancelling" :disabled="busy || reading" @click="cancelling = true">取消单据</el-button>
        <el-button v-if="cancelling" type="danger" :loading="busy" :disabled="reading" @click="resolve(true)">确认取消</el-button>
        <el-button v-else type="primary" :loading="busy" :disabled="reading || !!dialogError || !current.can_post" @click="resolve()">继续入账</el-button>
      </template>
    </template>
  </el-dialog>
</template>

<style scoped>
.count-line { margin: 12px 0 0; padding: 12px; border: 1px solid var(--line-subtle); border-radius: var(--radius-control); overflow-wrap: anywhere; }
.count-line h3 { margin: 0; color: var(--strong); }
.count-line h3 small, .count-values dt { color: var(--muted); font-size: 12px; font-weight: 500; }
.count-values { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100px, 100%), 1fr)); gap: 8px; margin: 9px 0; }
.count-values dd { margin: 2px 0 0; color: var(--strong); font-weight: 650; font-variant-numeric: tabular-nums; }
.count-warning { margin: 8px 0; color: var(--el-color-warning-dark-2); }
.count-orders { display: grid; gap: 6px; list-style: none; padding: 0; margin: 8px 0 0; }
.count-orders li { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; }
</style>
