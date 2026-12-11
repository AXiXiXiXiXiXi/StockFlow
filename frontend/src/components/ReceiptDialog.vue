<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, ApiError, errorMessage } from '../api'
import { localBusinessDate, usePostingRequest } from '../posting'
import type { PurchaseDetail, PurchaseOrderItem } from '../purchase'

type ReceiptUnit = 'purchase' | 'base'
type Line = PurchaseOrderItem & { unit: ReceiptUnit; quantity?: number | null; warning?: string }

const props = defineProps<{ order: PurchaseDetail }>()
const emit = defineEmits<{ refreshed: [order: PurchaseDetail]; posted: [] }>()
const visible = defineModel<boolean>({ required: true })
const post = usePostingRequest()
const orderPath = computed(() => '/purchase/orders/' + props.order.id)
const rows = ref<Line[]>([])
const revision = ref<number>()
const today = ref('')
const date = ref('')
const note = ref('')
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const refreshNotice = ref('')
let previewRequest = 0

const chosen = computed(() => rows.value.filter((row) => (row.quantity ?? 0) > 0))
const canEdit = computed(() => !loading.value && !busy.value && revision.value !== undefined)
const canFill = computed(() => canEdit.value && rows.value.some((row) => row.remaining_quantity > 0 && row.quantity == null))
const canSubmit = computed(() => canEdit.value && chosen.value.length > 0 && !rows.value.some(invalidQuantity))

watch(visible, (open) => {
  if (!open) {
    ++previewRequest
    return
  }
  rows.value = []
  revision.value = undefined
  today.value = localBusinessDate()
  date.value = today.value
  note.value = ''
  refreshNotice.value = ''
  void refresh()
})

function hasPackaging(row: PurchaseOrderItem) {
  return row.purchase_unit !== row.base_unit
}

function receivedQuantity(row: Line) {
  return (row.quantity ?? 0) * (row.unit === 'purchase' ? row.pack_size : 1)
}

function invalidQuantity(row: Line) {
  const quantity = row.quantity ?? 0
  return !Number.isInteger(quantity) || quantity < 0 || receivedQuantity(row) > row.remaining_quantity
}

function updateUnit(row: Line, unit: ReceiptUnit) {
  const quantity = receivedQuantity(row)
  row.unit = unit
  if (row.quantity == null) return
  if (unit === 'purchase' && quantity % row.pack_size !== 0) {
    row.quantity = undefined
    row.warning = `原实收含零散数量，请按${row.purchase_unit}重新录入。`
    return
  }
  row.quantity = unit === 'purchase' ? quantity / row.pack_size : quantity
}

function packagingHint(row: PurchaseOrderItem) {
  const packages = Math.floor(row.remaining_quantity / row.pack_size)
  const loose = row.remaining_quantity % row.pack_size
  return `${packages} ${row.purchase_unit}${loose ? `零 ${loose} ${row.base_unit}` : ''}`
}

function fillQuantities() {
  if (!canFill.value) return
  for (const row of rows.value) {
    if (!row.remaining_quantity || row.quantity != null) continue
    const wholePackages = hasPackaging(row) && row.remaining_quantity % row.pack_size === 0
    row.unit = wholePackages ? 'purchase' : 'base'
    row.quantity = wholePackages ? row.remaining_quantity / row.pack_size : row.remaining_quantity
  }
}

async function refresh(review = false) {
  const request = ++previewRequest
  loading.value = true
  error.value = ''
  try {
    const latest = await api<PurchaseDetail>(orderPath.value)
    if (request !== previewRequest || !visible.value) return

    const receivable = latest.status === 'confirmed' || latest.status === 'partial'
    const previous = new Map(rows.value.map((row) => [row.id, row]))
    const changed = review || (revision.value !== undefined && latest.revision !== revision.value)
    rows.value = latest.items.flatMap((item) => {
      const before = previous.get(item.id)
      const remaining = item.remaining_quantity
      const discarded = before && receivedQuantity(before) > (receivable ? remaining : 0)
      if ((!receivable || !remaining) && !discarded) return []
      const unit = hasPackaging(item) && remaining >= item.pack_size ? before?.unit ?? 'purchase' : 'base'
      const warning = discarded
        ? '原填数量已超出当前待收量，请重新核对实收。'
        : before && before.remaining_quantity !== remaining ? '待收量已更新，请核对本次实收。' : undefined
      return [{ ...item, unit, quantity: discarded ? undefined : before?.quantity, warning }]
    })
    revision.value = receivable ? latest.revision : undefined
    if (changed) refreshNotice.value = receivable ? '采购单已更新，请核对当前待收量后再登记。' : '采购单已更新，当前没有可收货品。'
    emit('refreshed', latest)
  } catch (failure) {
    if (request !== previewRequest || !visible.value) return
    revision.value = undefined
    error.value = errorMessage(failure)
  } finally {
    if (request === previewRequest) loading.value = false
  }
}

async function submit() {
  if (!canSubmit.value) return
  error.value = ''
  if (!date.value || date.value < props.order.business_date || date.value > today.value) {
    error.value = '入库日期须介于下单日期与今天之间。'
    return
  }

  busy.value = true
  try {
    await post(orderPath.value + '/receipts', {
      business_date: date.value, note: note.value.trim(), revision: revision.value,
      items: chosen.value.map((row) => ({ order_item_id: row.id, quantity: row.quantity, unit: row.unit })),
    })
    visible.value = false
    emit('posted')
  } catch (failure) {
    if (failure instanceof ApiError && ['ORDER_UPDATED', 'ORDER_STATE', 'OVER_RECEIPT'].includes(failure.code)) {
      await refresh(true)
    } else {
      error.value = errorMessage(failure)
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <el-dialog v-model="visible" title="登记入库" width="min(900px, calc(100vw - 24px))" class="receipt-dialog" align-center
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy">
    <div class="receipt-context">
      <div><strong>{{ order.number }}</strong><span>{{ order.supplier_name }}</span></div>
      <el-button size="small" :disabled="loading || busy" :loading="loading" @click="refresh()">刷新待收量</el-button>
    </div>

    <section aria-label="待收货品" :aria-busy="loading" class="receipt-lines">
      <div class="receipt-heading">
        <div>
          <h3>待收货品</h3>
          <p v-if="rows.length">到货齐全时可填入空白项，分批到货请按实物录入。</p>
        </div>
        <el-button v-if="rows.length" :disabled="!canFill" @click="fillQuantities">填入待收量</el-button>
      </div>

      <p v-if="loading && !rows.length" class="receipt-empty" role="status">正在核对待收量…</p>
      <p v-else-if="!rows.length && !error && !refreshNotice" class="receipt-empty">当前没有可收货品。</p>
      <el-alert v-if="refreshNotice" type="warning" :title="refreshNotice" :closable="false" show-icon class="receipt-alert" />

      <ul v-if="rows.length" class="receipt-list" role="list">
        <li v-for="row in rows" :key="row.id" class="receipt-row">
          <div class="receipt-product">
            <strong>{{ row.product_name }}</strong>
            <small>{{ row.sku }}<template v-if="hasPackaging(row)"> · 1 {{ row.purchase_unit }} = {{ row.pack_size }} {{ row.base_unit }}</template></small>
          </div>
          <div class="receipt-value">
            <span>待收</span>
            <strong>{{ row.remaining_quantity }} {{ row.base_unit }}</strong>
            <small v-if="hasPackaging(row) && row.remaining_quantity >= row.pack_size">{{ packagingHint(row) }}</small>
          </div>
          <div class="receipt-entry">
            <span>本次实收</span>
            <div class="receipt-input">
              <el-input-number v-model="row.quantity" :controls="false" inputmode="numeric" placeholder="—"
                :aria-label="row.product_name + ' 本次实收（' + (row.unit === 'purchase' ? row.purchase_unit : row.base_unit) + '）'"
                :disabled="!canEdit || !row.remaining_quantity" @input="row.warning = undefined" />
              <el-select v-if="hasPackaging(row)" :model-value="row.unit" :aria-label="row.product_name + ' 录入单位'"
                :disabled="!canEdit || !row.remaining_quantity" @change="updateUnit(row, $event)">
                <el-option :label="row.purchase_unit" value="purchase" :disabled="row.remaining_quantity < row.pack_size" />
                <el-option :label="row.base_unit" value="base" />
              </el-select>
              <small v-else>{{ row.base_unit }}</small>
            </div>
            <small v-if="row.quantity && row.unit === 'purchase' && !invalidQuantity(row)">折合 {{ receivedQuantity(row) }} {{ row.base_unit }}</small>
          </div>
          <div class="receipt-value receipt-after">
            <span>入库后待收</span>
            <strong>{{ invalidQuantity(row) ? '—' : (row.remaining_quantity - receivedQuantity(row)) + ' ' + row.base_unit }}</strong>
          </div>
          <p v-if="invalidQuantity(row)" class="receipt-row-error" role="alert">请输入待收范围内的非负整数。</p>
          <p v-else-if="row.warning" class="receipt-row-warning">{{ row.warning }}</p>
        </li>
      </ul>
    </section>

    <el-form v-if="rows.length" label-position="top" class="receipt-fields" @submit.prevent>
      <el-form-item label="入库日期" required>
        <input v-model="date" type="date" class="native-input" aria-label="入库日期"
          :min="order.business_date" :max="today" :disabled="!canEdit" />
      </el-form-item>
      <el-form-item label="收货备注">
        <el-input v-model="note" aria-label="收货备注" maxlength="500" :disabled="!canEdit" />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon class="receipt-alert" />
      <div class="receipt-footer">
        <span role="status">本次入库 <strong>{{ chosen.length }}</strong> 种商品</span>
        <div class="receipt-actions">
          <el-button :disabled="busy" @click="visible = false">取消</el-button>
          <el-button type="primary" :loading="busy" :disabled="!canSubmit" @click="submit">登记入库</el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
:global(.receipt-dialog) { display: flex; flex-direction: column; max-height: calc(100dvh - 24px); }
:global(.receipt-dialog > .el-dialog__body) { overflow-y: auto; overscroll-behavior: contain; }

.receipt-context, .receipt-heading, .receipt-footer {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px;
}
.receipt-context { padding: 9px 12px; border: 1px solid var(--line-subtle); border-radius: var(--radius-control); background: var(--canvas); }
.receipt-context div { display: flex; flex-wrap: wrap; gap: 2px 10px; min-width: 0; overflow-wrap: anywhere; }
.receipt-context strong, .receipt-product strong, .receipt-heading h3 { color: var(--strong); }
.receipt-context span, .receipt-heading p, .receipt-row small, .receipt-row span, .receipt-empty { color: var(--muted); }
.receipt-lines { margin-top: 16px; }
.receipt-heading { margin-bottom: 10px; }
.receipt-heading h3 { margin: 0; font-size: 16px; }
.receipt-heading p { margin: 4px 0 0; }
.receipt-empty { margin: 0; padding: 12px; background: var(--canvas); border-radius: var(--radius-control); }
.receipt-list { margin: 0; padding: 0; list-style: none; border: 1px solid var(--line-subtle); border-radius: var(--radius-control); }
.receipt-row {
  display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, .8fr) minmax(145px, 1fr) minmax(0, .8fr);
  align-items: start; gap: 8px 14px; padding: 10px 12px; overflow-wrap: anywhere;
}
.receipt-row + .receipt-row { border-top: 1px solid var(--line-subtle); }
.receipt-row small, .receipt-value span, .receipt-entry > span { display: block; font-size: 12px; }
.receipt-value strong { font-size: 16px; font-variant-numeric: tabular-nums; }
.receipt-after strong { color: var(--blue-dark); }
.receipt-input { display: flex; align-items: center; gap: 6px; margin-top: 3px; }
.receipt-input .el-input-number { width: auto; flex: 1; min-width: 0; }
.receipt-input .el-select { flex: 0 0 68px; }
.receipt-input :deep(.el-input__inner) { text-align: start; font-variant-numeric: tabular-nums; }
.receipt-row-warning, .receipt-row-error { grid-column: 1 / -1; margin: 0; font-size: 13px; }
.receipt-row-warning { color: #805414; }
.receipt-row-error { color: var(--el-color-danger-dark-2); }
.receipt-fields { display: grid; grid-template-columns: minmax(155px, .6fr) minmax(0, 1.4fr); gap: 10px 14px; margin-top: 14px; }
.receipt-fields .el-form-item { min-width: 0; margin-bottom: 0; }
.receipt-alert { margin-bottom: 10px; text-align: start; }
.receipt-footer { padding-top: 10px; border-top: 1px solid var(--line-subtle); text-align: start; }
.receipt-actions { display: flex; gap: 8px; margin-inline-start: auto; }
.receipt-actions .el-button { margin: 0; }

@media (max-width: 680px) {
  :global(.receipt-dialog) { --el-dialog-padding-primary: 16px; }
  .receipt-list { display: grid; gap: 8px; border: 0; }
  .receipt-row, .receipt-row + .receipt-row {
    grid-template-columns: minmax(0, .8fr) minmax(0, 1.2fr);
    border: 1px solid var(--line-subtle); border-radius: var(--radius-control);
  }
  .receipt-product { grid-column: 1 / -1; padding-bottom: 6px; border-bottom: 1px solid var(--line-subtle); }
  .receipt-input .el-select { flex-basis: 60px; }
  .receipt-fields { grid-template-columns: minmax(0, 1fr); }
  .receipt-heading .el-button, .receipt-actions .el-button { min-height: 44px; }
}
</style>
