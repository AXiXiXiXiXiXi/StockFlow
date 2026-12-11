<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ElEmpty } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import { Delete, Plus } from '@element-plus/icons-vue'
import { api, ApiError, errorMessage, getPage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import ReceiptDialog from '../components/ReceiptDialog.vue'
import { formatDateTime } from '../dateTime'
import { focusMovementSource, movementReturn } from '../movementNavigation'
import { orderLink, orderReturn } from '../orderNavigation'
import { purchaseStatusLabels } from '../purchase'
import { localBusinessDate, usePostingRequest } from '../posting'
import type { DraftCopyPreview, PurchaseDetail, PurchaseOrderItem, PurchasePackaging, PurchaseProduct, Receipt } from '../purchase'
import { can } from '../session'
import type { Supplier } from '../types'

type Action = 'confirm' | 'close' | 'return' | 'correct'
type ActionLine = {
  id: number; name: string; base: string; limit: number; quantity: number | undefined
}
type OrderLine = {
  key: number
  product_id?: number
  packages?: number | null
  unit_price?: number | null
  packaging?: PurchasePackaging
  historical?: PurchaseOrderItem
  warning?: string
}

const route = useRoute()
const router = useRouter()
const returnInfo = computed(() => orderReturn('purchase', route.query))
const inventoryReturn = computed(() => movementReturn(route.query))
const copyFrom = computed(() => route.name === 'purchase-new' ? route.query.copy_from : undefined)
const post = usePostingRequest()
const order = ref<PurchaseDetail>()
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const editorError = ref('')
const editing = ref(route.name === 'purchase-new')
const copyLoading = ref(false)
const copyError = ref('')
const copyPreview = ref<DraftCopyPreview>()
const supplierWarning = ref('')
const skippedProducts = computed(() => {
  const previews = copyPreview.value
  if (!previews) return []
  const enabled = new Set(previews.products.map((product) => product.id))
  return previews.items.filter((item) => !enabled.has(item.product_id))
})
const today = localBusinessDate()
const supplierId = ref<number>()
const suppliers = ref<Pick<Supplier, 'id' | 'name'>[]>([])
const products = ref<PurchaseProduct[]>([])
const date = ref(today)
const note = ref('')
let rowKey = 0
let productSearch = 0
let supplierSearch = 0
let copyRequest = 0
const emptyLine = (): OrderLine => ({ key: ++rowKey, packages: copyFrom.value === undefined ? 1 : undefined })
const orderLines = ref([emptyLine()])
const lineInfo = computed(() => new Map(order.value?.items.map((item) => [item.id, item]) ?? []))
const selected = computed(() => new Set(orderLines.value.map((line) => line.product_id)))
const canReceive = computed(() => order.value?.status === 'confirmed' || order.value?.status === 'partial')
const copyLink = computed(() => {
  const current = order.value
  if (!current || (current.status !== 'completed' && current.status !== 'closed')) return undefined
  const origin = returnInfo.value
  const target = orderLink('/purchase/orders/new', origin.from, origin.to.query)
  return { ...target, query: { ...target.query, copy_from: String(current.id) } }
})

const receiptDialog = ref(false)
const action = ref<Action>('confirm')
const actionDialog = ref(false)
const actionError = ref('')
const actionRows = ref<ActionLine[]>([])
const actionDate = ref(today)
const actionNote = ref('')
const sourceReceipt = ref<Receipt>()
const actionLabels = {
  confirm: '确认采购单', close: '关闭余量', return: '采购退货', correct: '差额更正',
}

async function loadOrder() {
  if (route.name === 'purchase-new') return
  loading.value = true
  error.value = ''
  try {
    order.value = await api<PurchaseDetail>('/purchase/orders/' + route.params.orderId)
    void focusMovementSource(route.query, route.hash)
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    loading.value = false
  }
}
watch(() => route.params.orderId, () => {
  receiptDialog.value = false
  void loadOrder()
})

async function searchProducts(query = '') {
  const search = ++productSearch
  try {
    const result = await getPage<PurchaseProduct>('/products', { q: query, active: true, page_size: 30 })
    if (search !== productSearch) return
    const related = products.value.filter((item) => selected.value.has(item.id))
    products.value = [...new Map([...related, ...result.data].map((item) => [item.id, item])).values()]
  } catch (failure) {
    if (search === productSearch) editorError.value = errorMessage(failure)
  }
}

async function searchSuppliers(query = '') {
  const search = ++supplierSearch
  try {
    const result = await getPage<Supplier>('/suppliers', { q: query, active: true, page_size: 30 })
    if (search !== supplierSearch) return
    const related = suppliers.value.filter((entry) => entry.id === supplierId.value)
    suppliers.value = [...new Map([...related, ...result.data].map((entry) => [entry.id, entry])).values()]
  } catch (failure) {
    if (search === supplierSearch) editorError.value = errorMessage(failure)
  }
}

function packaging(row: OrderLine) {
  if (row.packaging) return row.packaging
  const snapshot = order.value?.items.find((item) => item.product_id === row.product_id)
  const current = products.value.find((item) => item.id === row.product_id)
  return snapshot && (!current || current.base_unit === snapshot.base_unit) ? snapshot : current
}

function selectedPackaging(product: PurchasePackaging): PurchasePackaging {
  return { base_unit: product.base_unit, purchase_unit: product.purchase_unit, pack_size: product.pack_size }
}

function samePackaging(left: PurchasePackaging, right: PurchasePackaging) {
  return left.base_unit === right.base_unit && left.purchase_unit === right.purchase_unit && left.pack_size === right.pack_size
}

function productChanged(row: OrderLine) {
  if (!copyPreview.value) return
  const product = products.value.find((entry) => entry.id === row.product_id)
  row.historical = copyPreview.value.items.find((item) => item.product_id === row.product_id)
  row.packaging = product && selectedPackaging(product)
  row.packages = undefined
  row.unit_price = undefined
  row.warning = undefined
}

async function loadNewDraft() {
  const request = ++copyRequest
  const source = copyFrom.value
  ++productSearch
  ++supplierSearch
  copyPreview.value = undefined
  copyError.value = ''
  copyLoading.value = false
  supplierWarning.value = ''
  editorError.value = ''
  supplierId.value = undefined
  suppliers.value = []
  products.value = []
  orderLines.value = [emptyLine()]
  date.value = today
  note.value = ''
  if (source === undefined) {
    editOrder()
    return
  }
  if (typeof source !== 'string' || !/^[1-9]\d{0,17}$/.test(source)) {
    copyError.value = '来源采购单编号无效'
    return
  }

  copyLoading.value = true
  try {
    const preview = await api<DraftCopyPreview>('/purchase/orders/' + source + '/draft-copy-preview')
    if (request !== copyRequest || source !== copyFrom.value) return
    copyPreview.value = preview
    supplierId.value = preview.supplier?.id
    suppliers.value = preview.supplier ? [preview.supplier] : []
    if (!preview.supplier) supplierWarning.value = `原供应商「${preview.supplier_name}」已停用，请选择启用的供应商。`
    products.value = preview.products
    const available = new Map(preview.products.map((product) => [product.id, product]))
    const lines = preview.items.flatMap((item) => {
      const product = available.get(item.product_id)
      return product ? [{
        key: ++rowKey, product_id: product.id, historical: item, packaging: selectedPackaging(product),
        packages: samePackaging(item, product) ? item.packages : undefined,
      }] : []
    })
    orderLines.value = lines.length ? lines : [emptyLine()]
    void searchProducts()
    void searchSuppliers()
  } catch (failure) {
    if (request === copyRequest && source === copyFrom.value) copyError.value = errorMessage(failure)
  } finally {
    if (request === copyRequest) copyLoading.value = false
  }
}

function editOrder() {
  editing.value = true
  editorError.value = ''
  if (order.value) {
    supplierId.value = order.value.supplier_id
    suppliers.value = [{ id: order.value.supplier_id, name: order.value.supplier_name }]
    date.value = order.value.business_date
    note.value = order.value.note
    orderLines.value = order.value.items.map((line) => ({
      key: ++rowKey, product_id: line.product_id, packages: line.packages, unit_price: Number(line.unit_price),
    }))
  }
  void searchProducts()
  void searchSuppliers()
}

function refreshChangedCopyFields(failure: unknown) {
  if (!copyPreview.value || !(failure instanceof ApiError)) return
  if (failure.code === 'SUPPLIER_UNAVAILABLE') {
    suppliers.value = suppliers.value.filter((entry) => entry.id !== supplierId.value)
    supplierId.value = undefined
    supplierWarning.value = '所选供应商已停用，请重新选择。'
    return
  }
  const details = failure.details as { product_id?: number; packaging?: PurchasePackaging } | undefined
  if (!details?.product_id) return
  const row = orderLines.value.find((line) => line.product_id === details.product_id)
  if (!row) return
  if (failure.code === 'PACKAGING_CHANGED' && details?.packaging) {
    row.packaging = details.packaging
    row.warning = '商品包装已更新，请按当前包装重新填写数量和单价。'
  } else if (failure.code === 'PRODUCT_UNAVAILABLE') {
    products.value = products.value.filter((entry) => entry.id !== row.product_id)
    row.product_id = undefined
    row.packaging = undefined
    row.historical = undefined
    row.warning = '所选商品已停用，请选择其他商品，或移除此行。'
  } else {
    return
  }
  row.packages = undefined
  row.unit_price = undefined
}

async function saveDraft() {
  if (busy.value || copyLoading.value || copyError.value) return
  editorError.value = ''
  if (!supplierId.value || !date.value || orderLines.value.some((line) =>
    !line.product_id || !line.packages || line.unit_price == null || line.unit_price < 0,
  )) {
    editorError.value = '请填写供应商、日期、商品、订购数量和采购单价'
    return
  }
  busy.value = true
  const original = order.value
  const origin = returnInfo.value
  try {
    const updated = await post<PurchaseDetail>(
      original ? '/purchase/orders/' + original.id : '/purchase/orders', {
        supplier_id: supplierId.value, business_date: date.value, note: note.value,
        items: orderLines.value.map((line) => ({
          product_id: line.product_id, packages: line.packages, unit_price: line.unit_price?.toFixed(2),
          ...(line.packaging ? { expected_packaging: line.packaging } : {}),
        })),
        ...(original ? { revision: original.revision } : {}),
      }, original ? 'PUT' : 'POST',
    )
    editing.value = false
    order.value = updated
    notice.value = '采购草稿已保存'
    if (!original) await router.replace(orderLink('/purchase/orders/' + updated.id, origin.from, origin.to.query))
  } catch (failure) {
    editorError.value = errorMessage(failure)
    refreshChangedCopyFields(failure)
  } finally {
    busy.value = false
  }
}

function openAction(value: Action, receipt?: Receipt) {
  action.value = value
  actionError.value = ''
  actionNote.value = ''
  actionDate.value = today
  sourceReceipt.value = receipt
  actionRows.value = receipt
    ? receipt.items.filter((item) => value !== 'return' || item.effective_quantity > item.returned_quantity)
      .map((item) => ({
        id: item.id, name: lineInfo.value.get(item.order_item_id)?.product_name ?? '商品',
        base: lineInfo.value.get(item.order_item_id)?.base_unit ?? '',
        limit: item.effective_quantity - item.returned_quantity, quantity: undefined,
      }))
    : []
  actionDialog.value = true
}

function upperLimit(row: ActionLine) {
  return action.value === 'correct' ? 999_999_999 : row.limit
}

async function submitAction() {
  const current = order.value
  if (busy.value || !current) return
  actionError.value = ''
  const chosen = actionRows.value.filter((item) => item.quantity)
  if (
    (['return', 'correct'].includes(action.value) && !chosen.length)
    || (action.value === 'return' && !actionDate.value)
    || (['close', 'return', 'correct'].includes(action.value) && !actionNote.value.trim())
  ) {
    actionError.value = '请填写本次操作的必填内容'
    return
  }
  if (chosen.some((row) => !Number.isInteger(row.quantity) || row.quantity! > upperLimit(row)
    || row.quantity! < (action.value === 'correct' ? -row.limit : 1))) {
    actionError.value = '请核对数量和可处理范围'
    return
  }
  const path = '/purchase/orders/' + current.id
  const reason = actionNote.value.trim()
  const receipt = sourceReceipt.value
  busy.value = true
  try {
    if (action.value === 'confirm' || action.value === 'close') {
      order.value = await post<PurchaseDetail>(path + (action.value === 'confirm' ? '/confirm' : '/close-remaining'), {
        revision: current.revision, ...(action.value === 'close' ? { note: reason } : {}),
      })
    } else if (action.value === 'return' && receipt) {
      await post('/purchase/returns', {
        receipt_id: receipt.id, business_date: actionDate.value, note: reason,
        items: chosen.map((row) => ({ receipt_item_id: row.id, quantity: row.quantity })),
      })
    } else if (receipt) {
      await post('/purchase/receipts/' + receipt.id + '/corrections', {
        note: reason, items: chosen.map((row) => ({ receipt_item_id: row.id, quantity_delta: row.quantity })),
      })
    }
    notice.value = actionLabels[action.value] + '已完成'
    actionDialog.value = false
    await loadOrder()
  } catch (failure) {
    actionError.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}

async function receiptPosted() {
  notice.value = '登记入库已完成'
  await loadOrder()
}

onMounted(() => {
  if (route.name === 'purchase-new') void loadNewDraft()
  else void loadOrder()
})
watch(copyFrom, () => { if (route.name === 'purchase-new') void loadNewDraft() })
</script>

<template>
  <PageHeading :title="editing ? (order ? '编辑采购草稿' : '新建采购单') : order?.number ?? '采购单详情'"
    :summary="order && !editing ? order.supplier_name + ' · ' + purchaseStatusLabels[order.status] : '按采购包装录入数量，系统换算为库存基础单位。'">
    <template #actions>
      <RouterLink class="secondary-link" :to="inventoryReturn ?? returnInfo.to">{{ inventoryReturn ? '返回库存流水' : returnInfo.label }}</RouterLink>
      <template v-if="order && !editing">
        <RouterLink v-if="copyLink && can('purchase:write')" class="secondary-link" :to="copyLink">按此单新建草稿</RouterLink>
        <el-button v-if="order.status === 'draft' && can('purchase:write')" @click="editOrder">编辑草稿</el-button>
        <el-button v-if="order.status === 'draft' && can('purchase:write')" type="primary" @click="openAction('confirm')">确认采购单</el-button>
        <el-button v-if="canReceive && can('purchase:write')" @click="openAction('close')">关闭余量</el-button>
        <el-button v-if="canReceive && can('purchase:post')" type="primary" @click="receiptDialog = true">登记入库</el-button>
      </template>
    </template>
  </PageHeading>
  <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="block-alert"><el-button text @click="loadOrder">刷新</el-button></el-alert>
  <el-alert v-if="notice" :title="notice" type="success" show-icon class="block-alert" @close="notice = ''" />
  <section v-if="editing" class="panel" v-loading="busy || copyLoading">
    <header class="panel-heading"><h2>订购信息</h2><span v-if="copyPreview">来源 {{ copyPreview.number }}</span></header>
    <div v-if="copyError" class="opening-form">
      <el-alert :title="copyError" type="error" show-icon :closable="false" class="block-alert">
        <el-button text @click="loadNewDraft">重新加载来源采购单</el-button>
      </el-alert>
      <RouterLink class="secondary-link" :to="returnInfo.to">取消新建</RouterLink>
    </div>
    <el-form v-else class="opening-form" label-position="top" :disabled="busy || copyLoading" @submit.prevent="saveDraft">
      <el-alert v-if="editorError" :title="editorError" type="error" show-icon :closable="false" class="block-alert" />
      <el-alert v-if="skippedProducts.length" title="以下商品已停用，未带入草稿" type="warning" show-icon :closable="false" class="block-alert">
        <ul class="copy-skipped-products">
          <li v-for="item in skippedProducts" :key="item.id">{{ item.product_name }} · {{ item.sku }}</li>
        </ul>
      </el-alert>
      <div class="form-grid">
        <el-form-item label="供应商" required>
          <el-select v-model="supplierId" filterable remote :remote-method="searchSuppliers" placeholder="搜索或选择供应商" @change="supplierWarning = ''">
            <el-option v-for="entry in suppliers" :key="entry.id" :value="entry.id" :label="entry.name" />
          </el-select>
          <small v-if="supplierWarning" class="field-hint" role="status">{{ supplierWarning }}</small>
        </el-form-item>
        <el-form-item label="下单日期" required><input v-model="date" type="date" class="native-input" aria-label="下单日期" :max="today" :disabled="busy || copyLoading" /></el-form-item>
      </div>
      <el-form-item label="备注"><el-input v-model="note" maxlength="500" /></el-form-item>
      <h3>商品明细</h3>
      <div v-for="(row, index) in orderLines" :key="row.key" class="order-line-form">
        <el-form-item :label="'商品 ' + (index + 1)" required>
          <el-select v-model="row.product_id" filterable remote :remote-method="searchProducts" placeholder="搜索商品名称或编号" @change="productChanged(row)">
            <el-option v-for="item in products" :key="item.id" :value="item.id" :label="item.name + ' · ' + item.sku"
              :disabled="selected.has(item.id) && row.product_id !== item.id" />
            <el-option v-if="row.product_id && !products.some((item) => item.id === row.product_id) && packaging(row)"
              :value="row.product_id" :label="order?.items.find((item) => item.product_id === row.product_id)?.product_name ?? ''" />
          </el-select>
          <small v-if="packaging(row)" class="field-hint">
            1 {{ packaging(row)?.purchase_unit }} = {{ packaging(row)?.pack_size }} {{ packaging(row)?.base_unit }}
            <template v-if="row.packages"> · 合计 {{ row.packages * (packaging(row)?.pack_size ?? 1) }} {{ packaging(row)?.base_unit }}</template>
          </small>
          <small v-if="row.historical && row.packaging && !samePackaging(row.historical, row.packaging)" class="field-hint">
            原包装 1 {{ row.historical.purchase_unit }} = {{ row.historical.pack_size }} {{ row.historical.base_unit }}，请按当前包装核对数量。
          </small>
          <small v-if="row.warning" class="field-hint" role="status">{{ row.warning }}</small>
        </el-form-item>
        <el-form-item :label="'订购数量' + (packaging(row) ? '（' + packaging(row)?.purchase_unit + '）' : '')" required>
          <el-input-number v-model="row.packages" :min="1" :max="999999999" :precision="0" controls-position="right" />
        </el-form-item>
        <el-form-item label="每采购单位单价（元）" required>
          <el-input-number v-model="row.unit_price" :min="0" :max="9999999999.99" :step="0.01" :precision="2" controls-position="right" />
          <small v-if="copyPreview && row.historical" class="field-hint">
            原单价 ¥{{ row.historical.unit_price }} / {{ row.historical.purchase_unit }}
            （{{ row.historical.pack_size }} {{ row.historical.base_unit }}） · {{ copyPreview.supplier_name }}
          </small>
        </el-form-item>
        <el-button :icon="Delete" text :disabled="orderLines.length === 1" :aria-label="'移除商品 ' + (index + 1)" @click="orderLines.splice(index, 1)" />
      </div>
      <el-button :icon="Plus" :disabled="orderLines.length >= 100" @click="orderLines.push(emptyLine())">添加商品</el-button>
      <div class="form-footer">
        <span>草稿保存后可继续编辑。</span>
        <div>
          <el-button v-if="order" :disabled="busy" @click="editing = false">取消</el-button>
          <el-button v-else :disabled="busy" @click="router.push(returnInfo.to)">取消新建</el-button>
          <el-button type="primary" native-type="submit" :loading="busy">保存草稿</el-button>
        </div>
      </div>
    </el-form>
  </section>
  <template v-else-if="order">
    <section v-loading="loading" class="panel block-panel">
      <header class="panel-heading"><h2>订单明细</h2><span class="status">{{ purchaseStatusLabels[order.status] }}</span></header>
      <dl class="document-facts order-facts">
        <dt>下单日期</dt><dd>{{ order.business_date }}</dd>
        <dt>建单时间</dt><dd>{{ formatDateTime(order.created_at) }}</dd>
        <template v-if="order.confirmed_at"><dt>确认时间</dt><dd>{{ formatDateTime(order.confirmed_at) }}</dd></template>
        <template v-if="order.closed_at"><dt>关闭时间</dt><dd>{{ formatDateTime(order.closed_at) }}</dd></template>
        <template v-if="order.note"><dt>备注</dt><dd>{{ order.note }}</dd></template>
        <template v-if="order.close_reason"><dt>关闭原因</dt><dd>{{ order.close_reason }}</dd></template>
      </dl>
      <el-table :data="order.items" row-key="id" class="data-table desktop-order-table">
        <el-table-column prop="product_name" label="商品" min-width="150" />
        <el-table-column label="原订" min-width="135">
          <template #default="{ row }">{{ row.packages }} {{ row.purchase_unit }} / {{ row.ordered_quantity }} {{ row.base_unit }}</template>
        </el-table-column>
        <el-table-column label="采购单价" min-width="120" align="right"><template #default="{ row }">¥{{ row.unit_price }} / {{ row.purchase_unit }}</template></el-table-column>
        <el-table-column prop="received_quantity" label="实收" width="75" align="right" />
        <el-table-column prop="remaining_quantity" label="待收" width="75" align="right" />
        <el-table-column prop="closed_quantity" label="已关闭" width="85" align="right" />
        <el-table-column prop="returned_quantity" label="已退货" width="85" align="right" />
      </el-table>
      <div class="mobile-detail-list">
        <article v-for="line in order.items" :key="line.id" class="mobile-detail-row">
          <h3>{{ line.product_name }}</h3>
          <dl>
            <div><dt>原订</dt><dd>{{ line.packages }} {{ line.purchase_unit }} / {{ line.ordered_quantity }} {{ line.base_unit }}</dd></div>
            <div><dt>采购单价</dt><dd>¥{{ line.unit_price }} / {{ line.purchase_unit }}</dd></div>
            <div><dt>实收</dt><dd>{{ line.received_quantity }} {{ line.base_unit }}</dd></div>
            <div><dt>待收</dt><dd>{{ line.remaining_quantity }} {{ line.base_unit }}</dd></div>
            <div><dt>已关闭</dt><dd>{{ line.closed_quantity }} {{ line.base_unit }}</dd></div>
            <div><dt>已退货</dt><dd>{{ line.returned_quantity }} {{ line.base_unit }}</dd></div>
          </dl>
        </article>
      </div>
    </section>
    <section class="panel block-panel">
      <header class="panel-heading"><h2>分批入库记录</h2><span>{{ order.receipts.length }} 批</span></header>
      <ElEmpty v-if="!order.receipts.length" description="登记收货后会在这里显示每一批明细。" :image-size="64" />
      <article v-for="receipt in order.receipts" :id="'receipt-' + receipt.id" :key="receipt.id" class="receipt-block" tabindex="-1">
        <header class="receipt-title">
          <div>
            <h3>入库单 #{{ receipt.id }}</h3>
            <p>业务 {{ receipt.business_date }} · 入账 {{ formatDateTime(receipt.created_at) }}<template v-if="receipt.note"> · {{ receipt.note }}</template></p>
          </div>
          <div v-if="can('purchase:post')" class="inline-actions">
            <el-button :disabled="receipt.items.every((item) => item.effective_quantity <= item.returned_quantity)" @click="openAction('return', receipt)">采购退货</el-button>
            <el-button @click="openAction('correct', receipt)">差额更正</el-button>
          </div>
        </header>
        <el-table :data="receipt.items" row-key="id" class="data-table desktop-order-table">
          <el-table-column label="商品" min-width="145"><template #default="{ row }">{{ lineInfo.get(row.order_item_id)?.product_name }}</template></el-table-column>
          <el-table-column label="原登记数量" min-width="108"><template #default="{ row }">{{ row.input_quantity }} {{ row.input_unit }}</template></el-table-column>
          <el-table-column label="原入库量" min-width="95" align="right"><template #default="{ row }">{{ row.quantity }} {{ lineInfo.get(row.order_item_id)?.base_unit }}</template></el-table-column>
          <el-table-column prop="effective_quantity" label="更正后实收" min-width="98" align="right" />
          <el-table-column prop="returned_quantity" label="累计退回" min-width="93" align="right" />
          <el-table-column label="原入库金额" min-width="105" align="right"><template #default="{ row }">¥{{ row.amount }}</template></el-table-column>
        </el-table>
        <div class="mobile-detail-list">
          <article v-for="line in receipt.items" :key="line.id" class="mobile-detail-row">
            <h3>{{ lineInfo.get(line.order_item_id)?.product_name }}</h3>
            <dl>
              <div><dt>原登记</dt><dd>{{ line.input_quantity }} {{ line.input_unit }}</dd></div>
              <div><dt>原入库量</dt><dd>{{ line.quantity }} {{ lineInfo.get(line.order_item_id)?.base_unit }}</dd></div>
              <div><dt>更正后实收</dt><dd>{{ line.effective_quantity }} {{ lineInfo.get(line.order_item_id)?.base_unit }}</dd></div>
              <div><dt>累计退回</dt><dd>{{ line.returned_quantity }} {{ lineInfo.get(line.order_item_id)?.base_unit }}</dd></div>
              <div><dt>原入库金额</dt><dd>¥{{ line.amount }}</dd></div>
            </dl>
          </article>
        </div>
      </article>
    </section>
    <section v-if="order.returns.length || order.corrections.length" class="panel block-panel">
      <header class="panel-heading"><h2>退货与更正记录</h2></header>
      <div v-for="entry in order.returns" :id="'purchase-return-' + entry.id" :key="'r' + entry.id" class="history-row" tabindex="-1">
        <strong>退货单 #{{ entry.id }}</strong><span>原入库 #{{ entry.receipt_id }} · 业务 {{ entry.business_date }} · 入账 {{ formatDateTime(entry.created_at) }}</span>
        <span>{{ entry.items.map((item) => '退 ' + item.quantity).join(' / ') }} · {{ entry.note }}</span>
      </div>
      <div v-for="entry in order.corrections" :id="'receipt-correction-' + entry.id" :key="'c' + entry.id" class="history-row" tabindex="-1">
        <strong>更正单 #{{ entry.id }}</strong><span>原入库 #{{ entry.receipt_id }} · 归属 {{ entry.business_date }} · 更正 {{ formatDateTime(entry.created_at) }}</span>
        <span>{{ entry.items.map((item) => item.quantity_delta > 0 ? '+' + item.quantity_delta : item.quantity_delta).join(' / ') }} · {{ entry.note }}</span>
      </div>
    </section>
  </template>
  <ReceiptDialog v-if="order && can('purchase:post')" :key="order.id" v-model="receiptDialog" :order="order"
    @refreshed="order = $event" @posted="receiptPosted" />
  <el-dialog v-model="actionDialog" :title="actionLabels[action]" width="min(660px, 94vw)" :close-on-click-modal="false" :show-close="!busy">
    <el-alert v-if="actionError" :title="actionError" type="error" show-icon :closable="false" class="block-alert"><el-button text @click="actionDialog = false; loadOrder()">返回并刷新</el-button></el-alert>
    <p v-if="action === 'confirm'">确认后可按采购单登记每批到货。</p>
    <p v-if="action === 'close'">确定不再收货时，可关闭本单剩余数量。</p>
    <template v-if="action === 'close'">
      <ul class="confirmation-list"><template v-for="line in order?.items" :key="line.id"><li v-if="line.remaining_quantity"><span>{{ line.product_name }}</span><strong>{{ line.remaining_quantity }} {{ line.base_unit }}</strong></li></template></ul>
    </template>
    <el-form v-if="action !== 'confirm'" label-position="top" class="action-form" @submit.prevent="submitAction">
      <el-form-item v-if="action === 'return'" label="业务日期" required>
        <input v-model="actionDate" type="date" class="native-input" aria-label="业务日期" :max="today" />
      </el-form-item>
      <el-form-item label="原因" required>
        <el-input v-model="actionNote" maxlength="500" />
      </el-form-item>
      <div v-for="row in actionRows" :key="row.id" class="posting-line">
        <div><strong>{{ row.name }}</strong><small v-if="action !== 'correct'">可退 {{ row.limit }} {{ row.base }}</small>
          <small v-else>少收填写负数，多收填写正数。</small></div>
        <el-input-number v-model="row.quantity" :aria-label="row.name + '数量'" :min="action === 'correct' ? -row.limit : 0"
          :max="upperLimit(row)" :precision="0" :placeholder="action === 'correct' ? '差额' : '数量'" controls-position="right" />
      </div>
    </el-form>
    <template #footer>
      <el-button :disabled="busy" @click="actionDialog = false">取消</el-button>
      <el-button type="primary" :loading="busy" @click="submitAction">{{ actionLabels[action] }}</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.copy-skipped-products { margin: 4px 0 0; padding-inline-start: 18px; }
</style>
