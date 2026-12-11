<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ElEmpty } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import { Delete, Plus } from '@element-plus/icons-vue'
import { api, ApiError, errorMessage, getPage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import SalesProductPicker from '../components/SalesProductPicker.vue'
import SalesShipmentProgress from '../components/SalesShipmentProgress.vue'
import { formatDateTime } from '../dateTime'
import { focusMovementSource, movementReturn } from '../movementNavigation'
import { orderLink, orderReturn } from '../orderNavigation'
import ShipmentDialog from '../components/ShipmentDialog.vue'
import { localBusinessDate, usePostingRequest } from '../posting'
import { salesProgressLabels, salesProgressSummary } from '../sales'
import type { SalesDetail, Shipment, StockIssue } from '../sales'
import { can } from '../session'
import type { Balance } from '../types'

type Action = 'confirm' | 'close' | 'return' | 'correct'
type PostingLine = {
  id: number; name: string; unit: string; limit: number
  quantity?: number; restocked?: number; damageReason: string
}

const route = useRoute()
const router = useRouter()
const adjustmentId = computed(() => {
  const { from, adjustment } = route.query
  return from === 'adjustment' && typeof adjustment === 'string' && /^[1-9]\d{0,17}$/.test(adjustment)
    ? adjustment : undefined
})
const returnInfo = computed(() => orderReturn('sales', route.query))
const inventoryReturn = computed(() => movementReturn(route.query))
const adjustmentReturn = computed(() => adjustmentId.value ? {
  path: '/inventory/adjustments', query: {
    status: 'pending', adjustment: adjustmentId.value, conflicts: route.query.conflicts === '1' ? '1' : undefined,
  },
} : undefined)
const post = usePostingRequest()
const order = ref<SalesDetail>()
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const editorError = ref('')
const editing = ref(route.name === 'sales-new')
const today = localBusinessDate()
const customer = ref('')
const date = ref(today)
const note = ref('')
const balances = ref<Balance[]>([])
const balanceById = computed(() => new Map(balances.value.map((row) => [row.product_id, row])))
const pickerOpen = ref(false)
const lineLimit = 100
let rowKey = 0
let searchId = 0
let orderRequest = 0
const emptyLine = () => ({
  key: ++rowKey, product_id: undefined as number | undefined,
  quantity: 1 as number | null | undefined, unit_price: undefined as number | null | undefined,
})
const orderLines = ref([emptyLine()])
const selected = computed(() => new Set(orderLines.value.map((line) => line.product_id)))
const initialLine = computed(() => {
  const [first] = orderLines.value
  return orderLines.value.length === 1 && !first.product_id && first.quantity === 1 && first.unit_price == null
})
const remainingLines = computed(() => lineLimit - orderLines.value.length + Number(initialLine.value))
const lineInfo = computed(() => new Map(order.value?.items.map((item) => [item.id, item]) ?? []))
const shipmentLineInfo = computed(() => new Map(order.value?.shipments.flatMap((shipment) =>
  shipment.items.map((line) => [line.id, lineInfo.value.get(line.order_item_id)] as const),
) ?? []))
const canShip = computed(() => order.value?.status === 'confirmed' || order.value?.status === 'partial')

const action = ref<Action>('confirm')
const actionDialog = ref(false)
const shipmentDialog = ref(false)
const actionError = ref('')
const stockIssues = ref<StockIssue[]>([])
const actionRows = ref<PostingLine[]>([])
const actionDate = ref(today)
const actionNote = ref('')
const sourceShipment = ref<Shipment>()
const actionLabels = {
  confirm: '确认并预留', close: '关闭余量', return: '销售退货', correct: '差额更正',
}

async function loadOrder() {
  if (route.name === 'sales-new') return
  const request = ++orderRequest
  loading.value = true
  error.value = ''
  try {
    const result = await api<SalesDetail>('/sales/orders/' + route.params.orderId)
    if (request === orderRequest) {
      order.value = result
      void focusMovementSource(route.query, route.hash)
    }
  } catch (failure) {
    if (request === orderRequest) error.value = errorMessage(failure)
  } finally {
    if (request === orderRequest) loading.value = false
  }
}
watch(() => route.params.orderId, loadOrder)

async function searchProducts(q = '') {
  const request = ++searchId
  try {
    const result = await getPage<Balance>('/inventory/balances', { q, page_size: 30 })
    if (request !== searchId) return
    const kept = balances.value.filter((item) => selected.value.has(item.product_id))
    balances.value = [...new Map([...kept, ...result.data].map((item) => [item.product_id, item])).values()]
  } catch (failure) {
    if (request === searchId) editorError.value = errorMessage(failure)
  }
}

function unit(productId?: number) {
  if (!productId) return ''
  return balanceById.value.get(productId)?.product.base_unit
    ?? order.value?.items.find((item) => item.product_id === productId)?.base_unit ?? ''
}

function addProducts(items: Balance[]) {
  const fresh = [...new Map(items.filter((item) => !selected.value.has(item.product_id))
    .map((item) => [item.product_id, item])).values()]
  if (!fresh.length) return
  if (fresh.length > remainingLines.value) {
    editorError.value = '同一销售单最多添加 100 种商品'
    return
  }
  const current = initialLine.value ? [] : orderLines.value
  orderLines.value = [...current, ...fresh.map((item) => ({ ...emptyLine(), product_id: item.product_id }))]
  balances.value = [...new Map([...balances.value, ...fresh].map((item) => [item.product_id, item])).values()]
  editorError.value = ''
}

function shortageText(required: number, available: number, baseUnit: string) {
  return `需 ${required} ${baseUnit}，可售 ${available} ${baseUnit}，缺 ${required - available} ${baseUnit}`
}

function stockHint(balance: Balance, quantity: number) {
  if (balance.pending_adjustment_id) return '库存差异待处理，暂停预留'
  const baseUnit = balance.product.base_unit
  return quantity > balance.available ? shortageText(quantity, balance.available, baseUnit) : `当前可售 ${balance.available} ${baseUnit}`
}

function editOrder() {
  editing.value = true
  editorError.value = ''
  if (order.value) {
    customer.value = order.value.customer_name
    date.value = order.value.business_date
    note.value = order.value.note
    orderLines.value = order.value.items.map((line) => ({
      key: ++rowKey, product_id: line.product_id, quantity: line.ordered_quantity, unit_price: Number(line.unit_price),
    }))
  }
  void searchProducts()
}

async function saveDraft() {
  if (busy.value) return
  editorError.value = ''
  if (!date.value || orderLines.value.some((line) =>
    !line.product_id || !line.quantity || line.unit_price == null || line.unit_price < 0,
  )) {
    editorError.value = '请填写日期、商品、销售数量和单价'
    return
  }
  busy.value = true
  const original = order.value
  const origin = returnInfo.value
  try {
    const updated = await post<SalesDetail>(original ? '/sales/orders/' + original.id : '/sales/orders', {
      customer_name: customer.value, business_date: date.value, note: note.value,
      items: orderLines.value.map((line) => ({
        product_id: line.product_id, quantity: line.quantity, unit_price: line.unit_price?.toFixed(2),
      })),
      ...(original ? { revision: original.revision } : {}),
    }, original ? 'PUT' : 'POST')
    editing.value = false
    order.value = updated
    notice.value = '销售草稿已保存'
    if (!original) await router.replace(orderLink('/sales/orders/' + updated.id, origin.from, origin.to.query))
  } catch (failure) {
    editorError.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}

function openAction(target: Action, shipment?: Shipment) {
  action.value = target
  actionError.value = ''
  stockIssues.value = []
  actionNote.value = ''
  actionDate.value = today
  sourceShipment.value = shipment
  actionRows.value = []
  if (shipment) {
    actionRows.value = shipment.items.filter((line) => target !== 'return' || line.effective_quantity > line.returned_quantity)
      .map((line) => ({
        id: line.id, name: lineInfo.value.get(line.order_item_id)?.product_name ?? '商品',
        unit: lineInfo.value.get(line.order_item_id)?.base_unit ?? '',
        limit: line.effective_quantity - line.returned_quantity, damageReason: '',
      }))
  }
  actionDialog.value = true
}

async function submitAction() {
  const current = order.value
  const operation = action.value
  if (busy.value || !current) return
  actionError.value = ''
  stockIssues.value = []
  const chosen = actionRows.value.filter((line) => line.quantity)
  const reason = actionNote.value.trim()
  if (
    (['return', 'correct'].includes(operation) && !chosen.length)
    || (operation === 'return' && !actionDate.value)
    || (['close', 'return', 'correct'].includes(operation) && !reason)
  ) {
    actionError.value = '请填写本次操作的必填内容'
    return
  }
  if (operation === 'return' && chosen.some((line) =>
    line.restocked === undefined || line.restocked < 0 || line.restocked > line.quantity!
    || (line.restocked < line.quantity! && !line.damageReason.trim()),
  )) {
    actionError.value = '请填写可入库数量，并为坏品登记原因'
    return
  }
  const path = '/sales/orders/' + current.id
  const shipment = sourceShipment.value
  busy.value = true
  try {
    if (operation === 'confirm' || operation === 'close') {
      order.value = await post<SalesDetail>(path + (operation === 'confirm' ? '/confirm' : '/close-remaining'), {
        revision: current.revision, ...(operation === 'close' ? { note: reason } : {}),
      })
    } else if (operation === 'return' && shipment) {
      await post('/sales/returns', {
        shipment_id: shipment.id, business_date: actionDate.value, note: reason,
        items: chosen.map((row) => ({
          shipment_item_id: row.id, quantity: row.quantity, restocked_quantity: row.restocked,
          damage_reason: row.damageReason.trim(),
        })),
      })
    } else if (shipment) {
      await post('/sales/shipments/' + shipment.id + '/corrections', {
        note: reason, items: chosen.map((row) => ({ shipment_item_id: row.id, quantity_delta: row.quantity })),
      })
    }
    notice.value = operation === 'confirm' ? '销售单已确认，整单库存已预留' : actionLabels[operation] + '已完成'
    actionDialog.value = false
    await loadOrder()
  } catch (failure) {
    actionError.value = errorMessage(failure)
    if (failure instanceof ApiError && failure.code === 'INSUFFICIENT_STOCK' && Array.isArray(failure.details)) {
      stockIssues.value = failure.details as StockIssue[]
    }
  } finally {
    busy.value = false
  }
}

function shipmentPosted() {
  notice.value = '登记出库已完成'
  return loadOrder()
}

onMounted(() => {
  if (route.name === 'sales-new') editOrder()
  else void loadOrder()
})
</script>

<template>
  <PageHeading :title="editing ? (order ? '编辑销售草稿' : '新建销售单') : order?.number ?? '销售单详情'"
    :summary="order && !editing ? (order.customer_name || '散客') + ' · ' + salesProgressLabels[order.status] : '按基础单位登记销售数量和单价。'">
    <template #actions>
      <RouterLink class="secondary-link" :to="inventoryReturn ?? adjustmentReturn ?? returnInfo.to">{{ inventoryReturn ? '返回库存流水' : adjustmentReturn ? '返回库存差异' : returnInfo.label }}</RouterLink>
      <template v-if="order && !editing">
        <el-button v-if="order.status === 'draft' && can('sales:write')" @click="editOrder">编辑草稿</el-button>
        <el-button v-if="order.status === 'draft' && can('sales:write')" type="primary" @click="openAction('confirm')">确认并预留</el-button>
        <el-button v-if="canShip && can('sales:write')" @click="openAction('close')">关闭余量</el-button>
        <el-button v-if="canShip && can('sales:post')" type="primary" @click="shipmentDialog = true">登记出库</el-button>
      </template>
    </template>
  </PageHeading>
  <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="block-alert"><el-button text @click="loadOrder">刷新</el-button></el-alert>
  <el-alert v-if="notice" :title="notice" type="success" show-icon class="block-alert" @close="notice = ''" />
  <section v-if="editing" class="panel" v-loading="busy">
    <header class="panel-heading"><h2>销售单据</h2></header>
    <el-form class="opening-form" label-position="top" @submit.prevent="saveDraft">
      <el-alert v-if="editorError" :title="editorError" type="error" show-icon :closable="false" class="block-alert" />
      <div class="form-grid">
        <el-form-item label="客户名称"><el-input v-model="customer" maxlength="120" placeholder="可选，留空为散客" /></el-form-item>
        <el-form-item label="下单日期" required><input v-model="date" type="date" class="native-input" aria-label="下单日期" :max="today" /></el-form-item>
      </div>
      <el-form-item label="备注"><el-input v-model="note" maxlength="500" /></el-form-item>
      <div class="sales-item-heading">
        <h3>商品明细</h3>
        <el-button :icon="Plus" :disabled="busy || remainingLines <= 0" @click="pickerOpen = true">批量选商品</el-button>
      </div>
      <div v-for="(row, index) in orderLines" :key="row.key" class="order-line-form">
        <el-form-item :label="'商品 ' + (index + 1)" required>
          <el-select v-model="row.product_id" filterable remote :remote-method="searchProducts" placeholder="搜索商品名称或编号">
            <el-option v-for="item in balances" :key="item.product_id" :value="item.product_id"
              :label="item.product.name + ' · ' + item.product.sku"
              :disabled="!item.product.active || (selected.has(item.product_id) && row.product_id !== item.product_id)" />
            <el-option v-if="row.product_id && !balanceById.has(row.product_id)" :value="row.product_id"
              :label="order?.items.find((item) => item.product_id === row.product_id)?.product_name ?? ''" />
          </el-select>
          <small v-if="row.product_id && balanceById.has(row.product_id)" class="field-hint"
            :class="{ 'sales-stock-warning': balanceById.get(row.product_id)!.pending_adjustment_id || (row.quantity ?? 0) > balanceById.get(row.product_id)!.available }">
            {{ stockHint(balanceById.get(row.product_id)!, row.quantity ?? 0) }}
          </small>
        </el-form-item>
        <el-form-item :label="'销售数量' + (unit(row.product_id) ? '（' + unit(row.product_id) + '）' : '')" required>
          <el-input-number v-model="row.quantity" :min="1" :max="999999999" :precision="0" controls-position="right" />
        </el-form-item>
        <el-form-item :label="unit(row.product_id) ? '单价（元 / ' + unit(row.product_id) + '）' : '单价（元）'" required>
          <el-input-number v-model="row.unit_price" :min="0" :max="9999999999.99" :step="0.01" :precision="2" controls-position="right" />
        </el-form-item>
        <el-button :icon="Delete" text :disabled="orderLines.length === 1" :aria-label="'移除商品 ' + (index + 1)" @click="orderLines.splice(index, 1)" />
      </div>
      <el-button :icon="Plus" :disabled="orderLines.length >= lineLimit" @click="orderLines.push(emptyLine())">添加商品</el-button>
      <div class="form-footer">
        <span>整单库存足量时，确认订单即预留。</span>
        <div>
          <el-button v-if="order" :disabled="busy" @click="editing = false">取消</el-button>
          <el-button v-else :disabled="busy" @click="router.push(returnInfo.to)">取消新建</el-button>
          <el-button type="primary" native-type="submit" :loading="busy">保存草稿</el-button>
        </div>
      </div>
    </el-form>
  </section>
  <template v-else-if="order">
    <section v-loading="loading" :aria-busy="loading" aria-labelledby="sales-progress-title" class="panel block-panel">
      <header class="panel-heading sales-detail-progress-heading">
        <div>
          <h2 id="sales-progress-title">发货进度</h2>
          <p class="sales-detail-progress-summary">
            <span class="status" :class="{ 'status-active': order.status === 'completed', 'status-attention': order.status === 'partial' }">
              {{ salesProgressLabels[order.status] }}
            </span>
            <span>{{ salesProgressSummary(order) }}</span>
          </p>
        </div>
        <el-button :loading="loading" :disabled="busy" @click="loadOrder">刷新进度</el-button>
      </header>
      <SalesShipmentProgress :order="order" show-order-terms />
      <dl class="document-facts order-facts sales-detail-progress-facts">
        <dt>下单日期</dt><dd>{{ order.business_date }}</dd>
        <dt>建单时间</dt><dd>{{ formatDateTime(order.created_at) }}</dd>
        <template v-if="order.confirmed_at"><dt>确认时间</dt><dd>{{ formatDateTime(order.confirmed_at) }}</dd></template>
        <template v-if="order.closed_at"><dt>关闭时间</dt><dd>{{ formatDateTime(order.closed_at) }}</dd></template>
        <template v-if="order.note"><dt>备注</dt><dd>{{ order.note }}</dd></template>
        <template v-if="order.close_reason"><dt>关闭原因</dt><dd>{{ order.close_reason }}</dd></template>
      </dl>
    </section>
    <section class="panel block-panel">
      <header class="panel-heading"><h2>分批出库记录</h2><span>{{ order.shipments.length }} 批</span></header>
      <ElEmpty v-if="!order.shipments.length" description="出库后在这里查看每一批发货记录。" :image-size="64" />
      <article v-for="shipment in order.shipments" :id="'shipment-' + shipment.id" :key="shipment.id" class="receipt-block" tabindex="-1">
        <header class="receipt-title">
          <div>
            <h3>出库单 #{{ shipment.id }}</h3>
            <p>业务日期 {{ shipment.business_date }} · 入账 {{ formatDateTime(shipment.created_at) }}<template v-if="shipment.note"> · {{ shipment.note }}</template></p>
          </div>
          <div v-if="can('sales:post')" class="inline-actions">
            <el-button :disabled="shipment.items.every((line) => line.effective_quantity <= line.returned_quantity)" @click="openAction('return', shipment)">销售退货</el-button>
            <el-button @click="openAction('correct', shipment)">差额更正</el-button>
          </div>
        </header>
        <el-table :data="shipment.items" row-key="id" class="data-table desktop-order-table">
          <el-table-column label="商品" min-width="145">
            <template #default="{ row }">{{ lineInfo.get(row.order_item_id)?.product_name }}<small class="field-hint">{{ lineInfo.get(row.order_item_id)?.sku }}</small></template>
          </el-table-column>
          <el-table-column label="本批实发" min-width="98" align="right">
            <template #default="{ row }"><strong>{{ row.effective_quantity }} {{ lineInfo.get(row.order_item_id)?.base_unit }}</strong></template>
          </el-table-column>
          <el-table-column label="原出库量" min-width="95" align="right"><template #default="{ row }">{{ row.quantity }} {{ lineInfo.get(row.order_item_id)?.base_unit }}</template></el-table-column>
          <el-table-column label="已退货" min-width="90" align="right">
            <template #default="{ row }">{{ row.returned_quantity }} {{ lineInfo.get(row.order_item_id)?.base_unit }}</template>
          </el-table-column>
          <el-table-column label="原出库金额" min-width="105" align="right"><template #default="{ row }">¥{{ row.amount }}</template></el-table-column>
        </el-table>
        <div class="mobile-detail-list">
          <article v-for="line in shipment.items" :key="line.id" class="mobile-detail-row">
            <h3>{{ lineInfo.get(line.order_item_id)?.product_name }}<small class="field-hint">{{ lineInfo.get(line.order_item_id)?.sku }}</small></h3>
            <dl>
              <div><dt>本批实发</dt><dd><strong>{{ line.effective_quantity }} {{ lineInfo.get(line.order_item_id)?.base_unit }}</strong></dd></div>
              <div><dt>原出库量</dt><dd>{{ line.quantity }} {{ lineInfo.get(line.order_item_id)?.base_unit }}</dd></div>
              <div><dt>已退货</dt><dd>{{ line.returned_quantity }} {{ lineInfo.get(line.order_item_id)?.base_unit }}</dd></div>
              <div><dt>原出库金额</dt><dd>¥{{ line.amount }}</dd></div>
            </dl>
          </article>
        </div>
      </article>
    </section>
    <section v-if="order.returns.length || order.corrections.length" class="panel block-panel">
      <header class="panel-heading"><h2>退货与更正记录</h2></header>
      <div v-for="entry in order.returns" :id="'sales-return-' + entry.id" :key="'r' + entry.id" class="history-row sales-history" tabindex="-1">
        <strong>退货单 #{{ entry.id }}</strong><span>原出库 #{{ entry.shipment_id }} · 业务 {{ entry.business_date }} · 入账 {{ formatDateTime(entry.created_at) }} · {{ entry.note }}</span>
        <ul>
          <li v-for="line in entry.items" :key="line.shipment_item_id">
            {{ shipmentLineInfo.get(line.shipment_item_id)?.product_name }} · 退 {{ line.quantity }} {{ shipmentLineInfo.get(line.shipment_item_id)?.base_unit }}
            · 入库 {{ line.restocked_quantity }}<template v-if="line.damaged_quantity"> · 坏品 {{ line.damaged_quantity }}（{{ line.damage_reason }}）</template>
          </li>
        </ul>
      </div>
      <div v-for="entry in order.corrections" :id="'shipment-correction-' + entry.id" :key="'c' + entry.id" class="history-row sales-history" tabindex="-1">
        <strong>更正单 #{{ entry.id }}</strong><span>原出库 #{{ entry.shipment_id }} · 归属 {{ entry.business_date }} · 更正 {{ formatDateTime(entry.created_at) }} · {{ entry.note }}</span>
        <ul>
          <li v-for="line in entry.items" :key="line.shipment_item_id">
            {{ shipmentLineInfo.get(line.shipment_item_id)?.product_name }} · 实发差额
            {{ line.quantity_delta > 0 ? '+' : '' }}{{ line.quantity_delta }} {{ shipmentLineInfo.get(line.shipment_item_id)?.base_unit }}
          </li>
        </ul>
      </div>
    </section>
  </template>
  <SalesProductPicker v-if="editing" v-model="pickerOpen" :existing-ids="selected" :remaining="remainingLines" @add="addProducts" />
  <ShipmentDialog v-if="order && can('sales:post')" :key="order.id" v-model="shipmentDialog" :order="order" @posted="shipmentPosted" />

  <el-dialog v-model="actionDialog" :title="actionLabels[action]" width="min(680px, 94vw)"
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy">
    <el-alert v-if="actionError" :title="actionError" type="error" show-icon :closable="false" class="block-alert">
      <el-button text @click="actionDialog = false; loadOrder()">返回并刷新</el-button>
    </el-alert>
    <p v-if="action === 'confirm'">整单商品有足量可售库存时，一次预留所有明细。</p>
    <ul v-if="stockIssues.length" class="confirmation-list">
      <li v-for="issue in stockIssues" :key="issue.sku">
        <span>{{ issue.product_name }} · {{ issue.sku }}</span>
        <strong>{{ issue.pending_adjustment_id ? '库存差异待处理，暂停预留' : shortageText(issue.required, issue.available, issue.base_unit) }}</strong>
      </li>
    </ul>
    <template v-if="action === 'close'">
      <p>关闭后，整张销售单以下所有未发商品的预留都会释放。</p>
      <ul class="confirmation-list">
        <template v-for="line in order?.items" :key="line.id"><li v-if="line.remaining_quantity"><span>{{ line.product_name }}</span><strong>{{ line.remaining_quantity }} {{ line.base_unit }}</strong></li></template>
      </ul>
    </template>
    <el-form v-if="action !== 'confirm'" label-position="top" class="action-form" @submit.prevent="submitAction">
      <el-form-item v-if="action === 'return'" label="业务日期" required>
        <input v-model="actionDate" type="date" class="native-input" aria-label="业务日期" :max="today" />
      </el-form-item>
      <el-form-item label="原因" required>
        <el-input v-model="actionNote" maxlength="500" />
      </el-form-item>
      <div v-for="row in actionRows" :key="row.id" class="sales-posting-row">
        <div class="posting-line">
          <div><strong>{{ row.name }}</strong><small v-if="action !== 'correct'">本批可退 {{ row.limit }} {{ row.unit }}</small>
            <small v-else>漏记填写正数，多记填写负数。</small></div>
          <el-input-number v-model="row.quantity" :aria-label="row.name + (action === 'return' ? '退货数量' : '数量')"
            :min="action === 'correct' ? -row.limit : 0" :max="action === 'correct' ? 999999999 : row.limit" :precision="0"
            :placeholder="action === 'correct' ? '实发差额' : '退货数量'" controls-position="right" />
          <el-input-number v-if="action === 'return'" v-model="row.restocked" :aria-label="row.name + '可入库数量'"
            :min="0" :max="row.quantity ?? 0" :precision="0" placeholder="可入库数量" controls-position="right" />
        </div>
        <el-form-item v-if="action === 'return' && row.quantity && row.restocked !== undefined && row.restocked < row.quantity" :label="row.name + '坏品原因'" required>
          <el-input v-model="row.damageReason" maxlength="500" />
        </el-form-item>
      </div>
    </el-form>
    <template #footer>
      <el-button :disabled="busy" @click="actionDialog = false">取消</el-button>
      <el-button type="primary" :loading="busy" @click="submitAction">{{ actionLabels[action] }}</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.sales-item-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 12px; }
.sales-item-heading h3 { margin: 0; }
.sales-stock-warning { color: #805414; }
.sales-detail-progress-heading { flex-wrap: wrap; }
.sales-detail-progress-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 10px; margin: 5px 0 0; color: var(--muted); }
.sales-detail-progress-facts { border-top: 1px solid var(--line-subtle); }
</style>
