<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Plus, Search } from '@element-plus/icons-vue'
import { ElRadioButton, ElRadioGroup } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError, errorMessage, getPage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import { formatDateTime } from '../dateTime'
import { useListing } from '../listing'
import { usePostingRequest } from '../posting'
import { can, session } from '../session'
import type { Category } from '../types'

const labels = { pending: '待审核', returned: '已退回', approved: '已通过' }
type RequestStatus = keyof typeof labels
interface ProductRequest {
  id: number
  sku: string
  name: string
  category_id: number | null
  category_name: string
  proposed_category_name: string | null
  base_unit: string
  purchase_unit: string
  pack_size: number
  low_stock_threshold: number | null
  status: RequestStatus
  revision: number
  applicant_id: number
  applicant_name: string
  submitted_at: string
  reviewed_at: string | null
  review_note: string | null
  product_id: number | null
}

const endpoint = '/product-requests'
const route = useRoute()
const router = useRouter()
const post = usePostingRequest()
const { rows, page, pageSize, total, error, loading, load } = useListing<ProductRequest>(endpoint)
const keyword = ref('')
const status = ref('')
const feedback = ref('')
const dialog = ref(false)
const mode = ref<'detail' | 'create' | 'resubmit' | 'return'>('detail')
const current = ref<ProductRequest>()
const detailId = ref<number>()
const detailLoading = ref(false)
const busy = ref(false)
const actionError = ref('')
const stale = ref(false)
const returnNote = ref('')
const categories = ref<Pick<Category, 'id' | 'name'>[]>([])
const categoryLoading = ref(false)
const categoryMode = ref<'existing' | 'proposed'>('existing')
let detailRequest = 0
let categoryRequest = 0

const emptyDraft = () => ({
  name: '', sku: '', category_id: null as number | null, proposed_category_name: '',
  base_unit: '', purchase_unit: '', pack_size: undefined as number | undefined,
  low_stock_threshold: undefined as number | undefined,
})
const draft = ref(emptyDraft())
const editing = computed(() => mode.value === 'create' || mode.value === 'resubmit')
const canReview = computed(() => can('product_requests:review') && current.value?.status === 'pending'
  && current.value.applicant_id !== session.value?.user.id)
const canResubmit = computed(() => can('product_requests:submit') && current.value?.status === 'returned'
  && current.value.applicant_id === session.value?.user.id)

function refresh() {
  return load({ status: status.value, q: keyword.value })
}

function search() {
  page.value = 1
  void refresh()
}

watch(() => route.query.status, (value) => {
  status.value = value === 'pending' || value === 'returned' || value === 'approved' ? value : ''
  search()
}, { immediate: true })

watch(() => route.query.request, (value) => {
  if (typeof value === 'string' && /^[1-9]\d*$/.test(value) && Number.isSafeInteger(Number(value))) {
    void show(Number(value))
  }
}, { immediate: true })

async function show(id: number) {
  const sequence = ++detailRequest
  detailId.value = id
  detailLoading.value = true
  dialog.value = true
  mode.value = 'detail'
  current.value = undefined
  actionError.value = ''
  stale.value = false
  try {
    const request = await api<ProductRequest>(endpoint + '/' + id)
    if (sequence === detailRequest) current.value = request
  } catch (failure) {
    if (sequence === detailRequest) {
      actionError.value = errorMessage(failure)
      stale.value = true
    }
  } finally {
    if (sequence === detailRequest) detailLoading.value = false
  }
}

function clearDetailLink() {
  if (dialog.value) return
  ++detailRequest
  ++categoryRequest
  if (route.name === 'product-requests' && route.query.request) {
    void router.replace({ query: { ...route.query, request: undefined } })
  }
}

async function searchCategories(q = '') {
  const sequence = ++categoryRequest
  categoryLoading.value = true
  try {
    const result = await getPage<Category>('/categories', { q, active: true, page_size: 30 })
    if (sequence !== categoryRequest) return
    const selected = categories.value.find((item) => item.id === draft.value.category_id)
    categories.value = selected && !result.data.some((item) => item.id === selected.id)
      ? [selected, ...result.data] : result.data
  } catch (failure) {
    if (sequence === categoryRequest) actionError.value = errorMessage(failure)
  } finally {
    if (sequence === categoryRequest) categoryLoading.value = false
  }
}

function edit(resubmitting = false) {
  const request = resubmitting ? current.value : undefined
  if (resubmitting && !canResubmit.value) return
  ++detailRequest
  detailLoading.value = false
  actionError.value = ''
  stale.value = false
  detailId.value = request?.id
  if (!request) current.value = undefined
  draft.value = request ? {
    name: request.name, sku: request.sku, category_id: request.category_id,
    proposed_category_name: request.proposed_category_name ?? '',
    base_unit: request.base_unit, purchase_unit: request.purchase_unit,
    pack_size: request.pack_size, low_stock_threshold: request.low_stock_threshold ?? undefined,
  } : emptyDraft()
  categories.value = request?.category_id ? [{ id: request.category_id, name: request.category_name }] : []
  categoryMode.value = request?.proposed_category_name ? 'proposed' : 'existing'
  mode.value = request ? 'resubmit' : 'create'
  dialog.value = true
  if (categoryMode.value === 'existing') void searchCategories()
}

async function send(path: string, body: Record<string, unknown>, message: string, method: 'PUT' | 'POST' = 'POST') {
  if (busy.value) return
  actionError.value = ''
  busy.value = true
  try {
    current.value = await post<ProductRequest>(path, body, method)
    detailId.value = current.value.id
    mode.value = 'detail'
    feedback.value = message
    await refresh()
  } catch (failure) {
    actionError.value = errorMessage(failure)
    stale.value = failure instanceof ApiError && failure.code === 'REQUEST_CHANGED'
  } finally {
    busy.value = false
  }
}

function submit() {
  if (!editing.value || stale.value) return
  const values = draft.value
  const proposingCategory = categoryMode.value === 'proposed'
  if (!values.name.trim() || !values.sku.trim() || !values.base_unit.trim()
      || !values.purchase_unit.trim() || !values.pack_size) {
    actionError.value = '请填写商品名称、编号、单位和换算数量。'
    return
  }
  if (proposingCategory ? !values.proposed_category_name.trim() : !values.category_id) {
    actionError.value = proposingCategory ? '请填写新分类名称。' : '请选择商品分类。'
    return
  }
  if (values.base_unit.trim() === values.purchase_unit.trim() && values.pack_size !== 1) {
    actionError.value = '采购单位与基础单位相同时，换算数量必须为 1。'
    return
  }
  const body = {
    ...values, low_stock_threshold: values.low_stock_threshold ?? null,
    category_id: proposingCategory ? null : values.category_id,
    proposed_category_name: proposingCategory ? values.proposed_category_name.trim() : null,
  }
  if (mode.value === 'resubmit' && current.value) {
    return send(endpoint + '/' + current.value.id, { ...body, revision: current.value.revision }, '新品申请已重新提交', 'PUT')
  }
  return send(endpoint, body, '新品申请已提交')
}

function review(returning: boolean) {
  const request = current.value
  if (!request || !canReview.value || stale.value) return
  const note = returnNote.value.trim()
  if (returning && !note) {
    actionError.value = '请填写退回原因。'
    return
  }
  return send(endpoint + '/' + request.id + (returning ? '/return' : '/approve'),
    { revision: request.revision, ...(returning ? { note } : {}) },
    returning ? '申请已退回给采购' : '申请已通过，商品已启用')
}
</script>

<template>
  <PageHeading title="新品申请" :summary="can('product_requests:review') ? '审核新品资料和采购包装规格。' : '提交新品资料并查看审核结果。'">
    <template v-if="can('product_requests:submit')" #actions>
      <el-button type="primary" :icon="Plus" @click="edit()">新建申请</el-button>
    </template>
  </PageHeading>
  <el-alert v-if="feedback" :title="feedback" type="success" show-icon class="block-alert" @close="feedback = ''" />
  <section class="panel">
    <form class="toolbar" @submit.prevent="search">
      <el-input v-model="keyword" :prefix-icon="Search" placeholder="按商品名称或编号搜索" aria-label="搜索新品申请" clearable @clear="search" />
      <el-select v-model="status" aria-label="审核状态" @change="search">
        <el-option label="全部状态" value="" />
        <el-option v-for="(label, key) in labels" :key="key" :label="label" :value="key" />
      </el-select>
      <el-button native-type="submit">查询</el-button>
    </form>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="table-alert">
      <el-button text @click="refresh">重试</el-button>
    </el-alert>
    <el-table v-loading="loading" :aria-busy="loading" :data="rows" row-key="id" class="data-table" empty-text="暂无新品申请">
      <el-table-column label="商品资料" min-width="180">
        <template #default="{ row }">
          <el-button text type="primary" class="request-link" @click="show(row.id)">{{ row.name }}</el-button>
          <small class="field-hint">{{ row.sku }}</small>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="98">
        <template #default="{ row }">
          <span class="status" :class="{ 'status-active': row.status === 'approved', 'status-attention': row.status === 'returned' }">
            {{ labels[row.status as RequestStatus] }}
          </span>
        </template>
      </el-table-column>
      <el-table-column v-if="can('product_requests:review')" prop="applicant_name" label="申请人" min-width="106" />
      <el-table-column label="采购包装" min-width="135">
        <template #default="{ row }">1 {{ row.purchase_unit }} = {{ row.pack_size }} {{ row.base_unit }}</template>
      </el-table-column>
      <el-table-column label="最近提交时间" min-width="164">
        <template #default="{ row }">{{ formatDateTime(row.submitted_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="85" align="right">
        <template #default="{ row }">
          <el-button text type="primary" @click="show(row.id)">{{ can('product_requests:review') && row.status === 'pending' ? '审核' : '查看' }}</el-button>
        </template>
      </el-table-column>
    </el-table>
    <div class="table-footer">
      <span>{{ total }} 条申请</span>
      <el-pagination v-model:current-page="page" :page-size="pageSize" :total="total" :pager-count="5" layout="prev, pager, next" @current-change="refresh" />
    </div>
  </section>

  <el-dialog v-model="dialog" :title="mode === 'create' ? '新建新品申请' : mode === 'resubmit' ? '修改新品申请' : '新品申请详情'"
    width="min(600px, calc(100vw - 24px))" class="product-request-dialog" align-center
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" @closed="clearDetailLink">
    <el-alert v-if="actionError" :title="actionError" type="error" show-icon :closable="false" class="block-alert">
      <el-button v-if="stale && detailId" text @click="show(detailId)">刷新详情</el-button>
    </el-alert>
    <p v-if="detailLoading" role="status">正在读取申请…</p>
    <template v-else-if="editing">
      <el-alert v-if="current?.review_note" :title="'退回原因：' + current.review_note" type="warning" show-icon :closable="false" class="block-alert" />
      <el-form label-position="top" class="request-form" :disabled="busy || stale" @submit.prevent="submit">
        <div class="form-grid">
          <el-form-item label="商品名称" required><el-input v-model="draft.name" aria-label="商品名称" maxlength="120" /></el-form-item>
          <el-form-item label="商品编号" required><el-input v-model="draft.sku" aria-label="商品编号" maxlength="64" /></el-form-item>
        </div>
        <el-form-item label="分类方式" required>
          <el-radio-group v-model="categoryMode" aria-label="分类方式" @change="categoryMode === 'existing' && searchCategories()">
            <el-radio-button value="existing">选择已有分类</el-radio-button>
            <el-radio-button value="proposed">申请新分类</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="categoryMode === 'existing'" label="商品分类" required>
          <el-select v-model="draft.category_id" aria-label="商品分类" placeholder="搜索或选择已启用分类" filterable remote
            no-data-text="未找到启用的分类，可切换为申请新分类" :remote-method="searchCategories" :loading="categoryLoading">
            <el-option v-for="item in categories" :key="item.id" :value="item.id" :label="item.name" />
          </el-select>
        </el-form-item>
        <el-form-item v-else label="新分类名称" required>
          <el-input v-model="draft.proposed_category_name" aria-label="新分类名称" maxlength="80" />
          <small class="field-hint">管理员通过新品申请后，分类和商品会一起建立。</small>
        </el-form-item>
        <div class="form-grid">
          <el-form-item label="基础单位" required><el-input v-model="draft.base_unit" aria-label="基础单位" maxlength="20" placeholder="例如 瓶" /></el-form-item>
          <el-form-item label="采购单位" required><el-input v-model="draft.purchase_unit" aria-label="采购单位" maxlength="20" placeholder="例如 箱" /></el-form-item>
          <el-form-item label="每采购单位含量" required>
            <el-input-number v-model="draft.pack_size" aria-label="每采购单位含量" :min="1" :max="999999999" :precision="0" controls-position="right" />
          </el-form-item>
          <el-form-item label="库存预警阈值">
            <el-input-number v-model="draft.low_stock_threshold" aria-label="库存预警阈值" :min="0" :max="999999999" :precision="0" controls-position="right" />
          </el-form-item>
        </div>
        <p v-if="draft.purchase_unit.trim() && draft.base_unit.trim() && draft.pack_size" class="packing-summary">
          1 {{ draft.purchase_unit.trim() }} = {{ draft.pack_size }} {{ draft.base_unit.trim() }}
        </p>
      </el-form>
    </template>
    <template v-else-if="current">
      <div class="request-heading">
        <div><strong>{{ current.name }}</strong><small class="field-hint">{{ current.sku }}</small></div>
        <span class="status" :class="{ 'status-active': current.status === 'approved', 'status-attention': current.status === 'returned' }">{{ labels[current.status] }}</span>
      </div>
      <dl class="document-facts request-facts">
        <dt>申请编号</dt><dd>#{{ current.id }}</dd>
        <dt>{{ current.proposed_category_name && current.status !== 'approved' ? '拟新增分类' : '商品分类' }}</dt>
        <dd>{{ current.category_name }}</dd>
        <dt>采购包装</dt><dd><strong>1 {{ current.purchase_unit }} = {{ current.pack_size }} {{ current.base_unit }}</strong></dd>
        <dt>库存预警阈值</dt><dd>{{ current.low_stock_threshold ?? '—' }}{{ current.low_stock_threshold !== null ? ' ' + current.base_unit : '' }}</dd>
        <dt>申请人</dt><dd>{{ current.applicant_name }}</dd>
        <dt>最近提交</dt><dd>{{ formatDateTime(current.submitted_at) }}</dd>
        <template v-if="current.reviewed_at"><dt>审核时间</dt><dd>{{ formatDateTime(current.reviewed_at) }}</dd></template>
        <template v-if="current.review_note"><dt>退回原因</dt><dd class="review-note">{{ current.review_note }}</dd></template>
        <template v-if="current.product_id"><dt>正式档案</dt><dd><RouterLink class="table-link" to="/products">商品管理 #{{ current.product_id }}</RouterLink></dd></template>
      </dl>
      <el-form v-if="mode === 'return'" label-position="top" class="return-form" :disabled="busy" @submit.prevent="review(true)">
        <el-form-item label="退回原因" required>
          <el-input v-model="returnNote" type="textarea" aria-label="退回原因" maxlength="500" :rows="3" placeholder="说明需要补充或更正的内容" />
        </el-form-item>
      </el-form>
    </template>
    <template #footer>
      <div class="request-actions">
        <el-button :disabled="busy" @click="dialog = false">{{ editing ? '取消' : '关闭' }}</el-button>
        <el-button v-if="editing" type="primary" :loading="busy" :disabled="stale" @click="submit">{{ mode === 'create' ? '提交审核' : '重新提交' }}</el-button>
        <el-button v-else-if="canResubmit" type="primary" :disabled="busy || stale" @click="edit(true)">修改并重提</el-button>
        <template v-if="mode === 'detail' && canReview">
          <el-button :disabled="busy || stale" @click="mode = 'return'; returnNote = ''; actionError = ''">退回修改</el-button>
          <el-button type="primary" :loading="busy" :disabled="stale" @click="review(false)">通过并启用</el-button>
        </template>
        <template v-if="mode === 'return' && canReview">
          <el-button :disabled="busy" @click="mode = 'detail'; actionError = ''">返回详情</el-button>
          <el-button type="primary" :loading="busy" :disabled="stale" @click="review(true)">确认退回</el-button>
        </template>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
:global(.product-request-dialog) { display: flex; flex-direction: column; max-height: calc(100dvh - 24px); }
:global(.product-request-dialog > .el-dialog__body) { overflow-y: auto; overscroll-behavior: contain; }
.request-link { height: auto; padding: 0; white-space: normal; justify-content: flex-start; text-align: start; }
.request-heading, .packing-summary {
  padding: 12px 14px;
  border: 1px solid var(--line-subtle);
  border-radius: var(--radius-control);
  background: var(--canvas);
  color: var(--strong);
}
.request-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; overflow-wrap: anywhere; }
.request-heading .status { flex: none; }
.request-facts, .return-form { margin-top: 14px; }
.review-note { white-space: pre-wrap; }
.packing-summary { margin: 0; font-weight: 600; }
.request-actions { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 8px; }
.request-actions .el-button { margin: 0; }
@media (max-width: 600px) {
  .request-form .form-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
