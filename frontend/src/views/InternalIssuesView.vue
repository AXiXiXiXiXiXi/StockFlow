<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Plus, Delete } from '@element-plus/icons-vue'
import { ElMessageBox } from 'element-plus'
import { useRoute } from 'vue-router'
import { api, errorMessage, getPage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import { formatDateTime } from '../dateTime'
import { useListing } from '../listing'
import { movementReturn } from '../movementNavigation'
import { usePostingRequest } from '../posting'
import { can } from '../session'
import type { Balance } from '../types'

type IssueKind = 'internal_use' | 'internal_damage'
type IssueStatus = 'pending' | 'posted' | 'cancelled'
type IssueItem = {
  product_id: number; sku: string; product_name: string; base_unit: string; quantity: number
  available: number | null; blocked_reason: string | null
}
type Issue = {
  id: number; number: string; kind: IssueKind; status: IssueStatus; note: string
  applicant_name: string; handler_name: string | null; cancel_reason: string | null
  created_at: string; handled_at: string | null; items: IssueItem[]
}
type DraftLine = { key: number; product_id?: number; quantity?: number | null }

const path = '/inventory/internal-issues'
const kinds = { internal_use: '内部领用', internal_damage: '报损' } as const
const statuses = { pending: '待确认', posted: '已入账', cancelled: '已取消' } as const
const manager = computed(() => can('internal_issues:post'))
const { rows, page, pageSize, total, loading, error, load } = useListing<Issue>(path)
const route = useRoute()
const inventoryReturn = computed(() => movementReturn(route.query))
const status = ref<IssueStatus | ''>('')
const kind = ref<IssueKind | ''>('')
const notice = ref('')
const busy = ref(false)
const post = usePostingRequest()

async function refresh() {
  await load({ kind: kind.value, status: status.value })
  const lastPage = Math.max(1, Math.ceil(total.value / pageSize))
  if (!error.value && page.value > lastPage) {
    page.value = lastPage
    await load({ kind: kind.value, status: status.value })
  }
}
function filter() {
  page.value = 1
  void refresh()
}

const formOpen = ref(false)
const formError = ref('')
const formKind = ref<IssueKind>('internal_use')
const reason = ref('')
let lineKey = 0
const emptyLine = (): DraftLine => ({ key: ++lineKey })
const lines = ref<DraftLine[]>([])
const products = ref<Balance[]>([])
const productById = computed(() => new Map(products.value.map((row) => [row.product_id, row])))
let searchVersion = 0

async function searchProducts(q = '') {
  const request = ++searchVersion
  try {
    const result = await getPage<Balance>('/inventory/balances', { q, page_size: 30 })
    if (request !== searchVersion) return
    const selected = new Set(lines.value.map((line) => line.product_id))
    const kept = products.value.filter((row) => selected.has(row.product_id))
    products.value = [...new Map([...kept, ...result.data].map((row) => [row.product_id, row])).values()]
  } catch (failure) {
    if (request === searchVersion) formError.value = errorMessage(failure)
  }
}
function start(type: IssueKind) {
  formKind.value = type
  reason.value = ''
  formError.value = ''
  notice.value = ''
  lines.value = [emptyLine()]
  formOpen.value = true
  void searchProducts()
}
async function submit() {
  if (busy.value) return
  if (!reason.value.trim() || lines.value.some((item) => !item.product_id || !item.quantity)) {
    formError.value = '请选择商品，填写正整数数量及用途或报损原因。'
    return
  }
  busy.value = true
  formError.value = ''
  try {
    const issue = await post<Issue>(path, {
      kind: formKind.value, note: reason.value.trim(),
      items: lines.value.map(({ product_id, quantity }) => ({ product_id, quantity })),
    })
    formOpen.value = false
    notice.value = issue.number + ' 已提交，等待仓库确认。'
    filter()
  } catch (failure) {
    formError.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}

const detailOpen = ref(false)
const detail = ref<Issue>()
const detailError = ref('')
const detailLoading = ref(false)
const cancelling = ref(false)
const cancelReason = ref('')
let lastDetailRequest = 0

async function readDetail(id: number) {
  const request = ++lastDetailRequest
  detailLoading.value = true
  try {
    const response = await api<Issue>(path + '/' + id)
    if (request === lastDetailRequest) detail.value = response
  } catch (failure) {
    if (request === lastDetailRequest) detailError.value = errorMessage(failure)
  } finally {
    if (request === lastDetailRequest) detailLoading.value = false
  }
}
function show(id: number) {
  detail.value = undefined
  detailError.value = ''
  cancelling.value = false
  cancelReason.value = ''
  detailOpen.value = true
  void readDetail(id)
}
async function resolve(cancel: boolean) {
  const issue = detail.value
  if (!issue || busy.value || detailLoading.value || issue.status !== 'pending') return
  if (cancel && !cancelReason.value.trim()) {
    detailError.value = '请填写取消原因。'
    return
  }
  if (!cancel && (!manager.value || issue.items.some((line) => line.blocked_reason))) return
  busy.value = true
  detailError.value = ''
  try {
    detail.value = await post<Issue>(path + '/' + issue.id + (cancel ? '/cancel' : '/post'),
      cancel ? { reason: cancelReason.value.trim() } : {})
    notice.value = issue.number + (cancel ? ' 已取消。' : ' 已确认并扣减库存。')
    cancelling.value = false
    await refresh()
  } catch (failure) {
    detailError.value = errorMessage(failure)
    await readDetail(issue.id)
  } finally {
    busy.value = false
  }
}
async function confirm() {
  if (!detail.value || busy.value) return
  try {
    await ElMessageBox.confirm('确认后会按单据数量扣减库存。请确认实物及数量均已核对。', '确认内部出库', {
      confirmButtonText: '确认并扣库', cancelButtonText: '返回核对', type: 'warning',
    })
  } catch {
    return
  }
  await resolve(false)
}

watch(() => route.query, ({ status: state, issue }) => {
  if (route.name !== 'internal-issues') return
  status.value = state === 'pending' ? 'pending' : ''
  filter()
  if (typeof issue === 'string' && /^[1-9]\d{0,15}$/.test(issue) && Number.isSafeInteger(Number(issue))) show(Number(issue))
}, { immediate: true })
</script>

<template>
  <PageHeading title="内部领用与报损" summary="登记店内领用和已知损耗，由仓库或管理员核对后确认出库。">
    <template #actions>
      <RouterLink v-if="inventoryReturn" class="secondary-link" :to="inventoryReturn">返回库存流水</RouterLink>
      <el-button :icon="Plus" @click="start('internal_damage')">登记报损</el-button>
      <el-button type="primary" :icon="Plus" @click="start('internal_use')">登记领用</el-button>
    </template>
  </PageHeading>
  <el-alert v-if="notice" class="block-alert" type="success" :title="notice" show-icon @close="notice = ''" />
  <section class="panel">
    <div class="toolbar">
      <el-select v-model="kind" aria-label="单据类型" @change="filter">
        <el-option label="全部类型" value="" />
        <el-option v-for="(label, value) in kinds" :key="value" :label="label" :value="value" />
      </el-select>
      <el-select v-model="status" aria-label="单据状态" @change="filter">
        <el-option label="全部状态" value="" />
        <el-option v-for="(label, value) in statuses" :key="value" :label="label" :value="value" />
      </el-select>
      <el-button :loading="loading" @click="refresh">刷新</el-button>
    </div>
    <el-alert v-if="error" class="table-alert" type="error" :title="error" show-icon :closable="false" />
    <div v-loading="loading" :aria-busy="loading">
      <p v-if="!loading && !rows.length" class="issue-empty">{{ manager ? '暂无符合筛选的单据' : '暂无你登记的领用或报损单' }}</p>
      <ul v-else class="issue-list" aria-label="领用与报损单">
        <li v-for="row in rows" :key="row.id" class="issue-row">
          <div><strong>{{ row.number }}</strong><small>{{ kinds[row.kind] }} · {{ row.applicant_name }}</small></div>
          <div class="issue-note">{{ row.note }}<small>{{ row.items.length }} 种商品 · {{ formatDateTime(row.created_at) }}</small></div>
          <span class="status" :class="{ 'status-active': row.status === 'posted', 'status-attention': row.status === 'pending' }">{{ statuses[row.status] }}</span>
          <el-button @click="show(row.id)">查看</el-button>
        </li>
      </ul>
    </div>
    <div class="table-footer">
      <span>{{ total }} 条记录</span>
      <el-pagination v-model:current-page="page" :page-size="pageSize" :total="total" :pager-count="5"
        layout="prev, pager, next" @current-change="refresh" />
    </div>
  </section>

  <el-dialog v-model="formOpen" :title="formKind === 'internal_use' ? '登记领用' : '登记报损'"
    width="min(690px, 94vw)" :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy">
    <el-alert v-if="formError" type="error" class="block-alert" :title="formError" show-icon :closable="false" />
    <el-form label-position="top" :disabled="busy" @submit.prevent="submit">
      <el-form-item :label="formKind === 'internal_use' ? '领用用途' : '报损原因'" required>
        <el-input v-model="reason" maxlength="500" type="textarea" :rows="2" />
      </el-form-item>
      <p v-if="formKind === 'internal_damage'" class="field-hint block-alert">请将待报损商品单独放置。同一损耗已通过盘点扣库时，无需再登记。</p>
      <div v-for="(line, index) in lines" :key="line.key" class="opening-line">
        <el-form-item :label="'商品 ' + (index + 1)" required>
          <el-select v-model="line.product_id" filterable remote :remote-method="searchProducts" placeholder="搜索商品名称或编号">
            <el-option v-for="row in products" :key="row.product_id" :value="row.product_id"
              :label="row.product.name + ' · ' + row.product.sku"
              :disabled="lines.some((item) => item !== line && item.product_id === row.product_id)" />
          </el-select>
        </el-form-item>
        <el-form-item :label="'数量' + (productById.get(line.product_id ?? 0) ? '（' + productById.get(line.product_id ?? 0)?.product.base_unit + '）' : '')" required>
          <el-input-number v-model="line.quantity" :aria-label="'商品 ' + (index + 1) + ' 数量'"
            :min="1" :max="999999999" :precision="0" controls-position="right" />
        </el-form-item>
        <el-button text :icon="Delete" :disabled="lines.length === 1" :aria-label="'移除商品 ' + (index + 1)" @click="lines.splice(index, 1)" />
      </div>
      <el-button :icon="Plus" :disabled="lines.length >= 100" @click="lines.push(emptyLine())">添加商品</el-button>
      <div class="dialog-actions">
        <el-button @click="formOpen = false">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy">提交待确认</el-button>
      </div>
    </el-form>
  </el-dialog>

  <el-dialog v-model="detailOpen" :title="detail ? kinds[detail.kind] + ' ' + detail.number : '领用与报损详情'"
    width="min(690px, 94vw)" :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy">
    <el-alert v-if="detailError" type="error" class="block-alert" :title="detailError" show-icon :closable="false" />
    <div v-loading="detailLoading" :aria-busy="detailLoading">
      <template v-if="detail">
        <dl class="document-facts">
          <dt>状态</dt><dd>{{ statuses[detail.status] }}</dd>
          <dt>登记人 / 时间</dt><dd>{{ detail.applicant_name }} · {{ formatDateTime(detail.created_at) }}</dd>
          <dt>{{ detail.kind === 'internal_use' ? '领用用途' : '报损原因' }}</dt><dd>{{ detail.note }}</dd>
          <template v-if="detail.handled_at"><dt>经手人 / 时间</dt><dd>{{ detail.handler_name }} · {{ formatDateTime(detail.handled_at) }}</dd></template>
          <template v-if="detail.cancel_reason"><dt>取消原因</dt><dd>{{ detail.cancel_reason }}</dd></template>
        </dl>
        <ul class="issue-list" aria-label="商品明细">
          <li v-for="item in detail.items" :key="item.product_id" class="issue-detail-line">
            <div><strong>{{ item.product_name }}</strong><small>{{ item.sku }}</small></div>
            <div><strong>{{ item.quantity }} {{ item.base_unit }}</strong>
              <small v-if="item.available != null">未预留 {{ item.available }} {{ item.base_unit }}</small></div>
            <p v-if="item.blocked_reason" class="issue-block">{{ item.blocked_reason }}</p>
          </li>
        </ul>
        <el-form v-if="cancelling" label-position="top" class="action-form" @submit.prevent="resolve(true)">
          <el-form-item label="取消原因" required><el-input v-model="cancelReason" maxlength="500" :disabled="busy" /></el-form-item>
        </el-form>
      </template>
    </div>
    <template v-if="inventoryReturn || detail?.status === 'pending'" #footer>
      <RouterLink v-if="inventoryReturn" class="secondary-link" :to="inventoryReturn">返回库存流水</RouterLink>
      <template v-if="detail?.status === 'pending'">
        <el-button v-if="manager" :disabled="busy || detailLoading" @click="detailError = ''; readDetail(detail!.id)">刷新库存</el-button>
        <el-button :disabled="busy || detailLoading" @click="cancelling = !cancelling">{{ cancelling ? '返回' : '取消单据' }}</el-button>
        <el-button v-if="cancelling" type="danger" :loading="busy" @click="resolve(true)">确认取消</el-button>
        <el-button v-else-if="manager" type="primary" :loading="busy"
          :disabled="detailLoading || detail.items.some((item) => item.blocked_reason)" @click="confirm">确认出库</el-button>
      </template>
    </template>
  </el-dialog>
</template>

<style scoped>
.issue-list { list-style: none; padding: 0; margin: 0; }
.issue-row, .issue-detail-line { display: grid; align-items: center; gap: 8px 16px; padding: 11px 16px; border-bottom: 1px solid var(--line-subtle); overflow-wrap: anywhere; }
.issue-row { grid-template-columns: minmax(0, 1fr) minmax(0, 2fr) auto auto; }
.issue-detail-line { grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); padding-inline: 0; }
.issue-row small, .issue-detail-line small { display: block; color: var(--muted); }
.issue-empty { padding: 16px; margin: 0; color: var(--muted); }
.issue-block { grid-column: 1 / -1; margin: 0; color: var(--el-color-warning-dark-2); }
@media (max-width: 650px) {
  .issue-row { grid-template-columns: minmax(0, 1fr) auto; }
  .issue-note { grid-row: 2; }
  .issue-row .el-button { min-height: 44px; }
}
</style>
