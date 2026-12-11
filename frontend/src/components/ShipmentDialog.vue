<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, ApiError, errorMessage } from '../api'
import { localBusinessDate, usePostingRequest } from '../posting'
import type { SalesOrder, ShipmentPreviewLine } from '../sales'

const props = defineProps<{ order: SalesOrder }>()
const emit = defineEmits<{ posted: [] }>()
const visible = defineModel<boolean>({ required: true })
const post = usePostingRequest()
const orderPath = computed(() => '/sales/orders/' + props.order.id)

type Line = ShipmentPreviewLine & { boxes?: number; loose?: number }
const rows = ref<Line[]>([])
const today = ref('')
const date = ref('')
const note = ref('')
const loading = ref(false)
const busy = ref(false)
const refreshRequired = ref(false)
const error = ref('')
const refreshNotice = ref('')
let previewRequest = 0

function shipmentQuantity(line: Line) {
  return (line.boxes ?? 0) * (line.pack_size ?? 0) + (line.loose ?? 0)
}

function invalidQuantity(line: Line) {
  const quantity = shipmentQuantity(line)
  return !Number.isSafeInteger(quantity) || quantity < 0 || quantity > line.shippable_quantity
}

const chosen = computed(() => rows.value.filter((line) => shipmentQuantity(line) > 0))
const hasInvalidQuantity = computed(() => rows.value.some(invalidQuantity))
const canEdit = computed(() => !busy.value && !loading.value && !refreshRequired.value)
const canFill = computed(() => canEdit.value && rows.value.some((line) => !shipmentQuantity(line) && line.shippable_quantity > 0))
const canSubmit = computed(() => canEdit.value && chosen.value.length > 0 && !hasInvalidQuantity.value)

watch(visible, (open) => {
  if (!open) {
    ++previewRequest
    return
  }
  rows.value = []
  today.value = localBusinessDate()
  date.value = today.value
  note.value = ''
  void refreshPreview()
}, { immediate: true })

async function refreshPreview() {
  const request = ++previewRequest
  loading.value = true
  error.value = ''
  refreshNotice.value = ''
  try {
    const preview = await api<ShipmentPreviewLine[]>(orderPath.value + '/shipment-preview')
    if (request !== previewRequest) return

    const previous = new Map(chosen.value.map((line) => [line.order_item_id, line]))
    const next: Line[] = preview.map((line) => {
      const before = previous.get(line.order_item_id)
      if (!before || (before.boxes && before.pack_size !== line.pack_size)) return line
      const updated = { ...line, boxes: before.boxes, loose: before.loose }
      return invalidQuantity(updated) ? line : updated
    })
    if (next.filter((line) => shipmentQuantity(line)).length < previous.size && next.length) {
      refreshNotice.value = '箱规、待发量或可发量已变化，受影响的填写项已清空，请重新核对实物。'
    }
    rows.value = next
    refreshRequired.value = false
  } catch (failure) {
    if (request !== previewRequest) return
    refreshRequired.value = true
    error.value = errorMessage(failure)
  } finally {
    if (request === previewRequest) loading.value = false
  }
}

function fillQuantities() {
  for (const line of rows.value) {
    if (!shipmentQuantity(line) && line.shippable_quantity > 0) line.loose = line.shippable_quantity
  }
}

async function submit() {
  if (!canSubmit.value) return
  error.value = ''
  if (!date.value || date.value < props.order.business_date || date.value > today.value) {
    error.value = '出库日期须介于下单日期与今天之间。'
    return
  }
  busy.value = true
  try {
    await post(orderPath.value + '/shipments', {
      business_date: date.value, note: note.value.trim(),
      items: chosen.value.map((line) => ({
        order_item_id: line.order_item_id,
        quantity: shipmentQuantity(line),
        ...(line.boxes ? { packaging: { boxes: line.boxes, loose_quantity: line.loose ?? 0, pack_size: line.pack_size } } : {}),
      })),
    })
    visible.value = false
    emit('posted')
  } catch (failure) {
    error.value = errorMessage(failure)
    refreshRequired.value = failure instanceof ApiError && [
      'ORDER_STATE', 'OVER_SHIPMENT', 'RESERVATION_MISMATCH', 'ADJUSTMENT_PENDING', 'MISSING_BALANCE', 'STOCK_SHORTAGE',
      'PACKAGING_CHANGED',
    ].includes(failure.code)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <el-dialog v-model="visible" title="发货出库" width="min(960px, calc(100vw - 24px))" class="shipment-dialog" align-center
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy">
    <div class="shipment-context">
      <div><strong>{{ order.number }}</strong><span>{{ order.customer_name || '散客' }}</span></div>
      <el-button size="small" :loading="loading" :disabled="busy" @click="refreshPreview">刷新库存</el-button>
    </div>

    <section class="shipment-lines" aria-label="待发货品" :aria-busy="loading">
      <div class="shipment-heading">
        <div>
          <h3>待发货品<span v-if="rows.length">{{ rows.length }} 种</span></h3>
          <p>按实物填写本批发货量。箱规不符时，直接填实际瓶数或包数。</p>
        </div>
        <el-button v-if="rows.length" size="small" :disabled="!canFill" @click="fillQuantities">填入可发量</el-button>
      </div>

      <p v-if="loading && !rows.length" class="shipment-empty" role="status">正在核对待发货品和库存…</p>
      <p v-else-if="refreshRequired && !rows.length" class="shipment-empty">库存暂不可用，请刷新后重试。</p>
      <p v-else-if="!rows.length" class="shipment-empty">这张订单当前没有待发货品。</p>
      <template v-else>
        <el-alert v-if="refreshNotice" type="warning" :title="refreshNotice" :closable="false" show-icon />
        <div class="shipment-grid shipment-table-heading" aria-hidden="true">
          <span>商品</span><span>本单待发</span><span>仓库现有</span><span>本次发货</span><span>出库后预计库存</span>
        </div>
        <ul class="shipment-list" role="list">
          <li v-for="row in rows" :key="row.order_item_id" class="shipment-grid shipment-row">
            <div class="shipment-product">
              <strong>{{ row.product_name }}</strong><small>{{ row.sku }}</small>
              <small v-if="row.pack_size">1 箱 = {{ row.pack_size }} {{ row.base_unit }}</small>
            </div>
            <div class="shipment-value">
              <span class="shipment-label">本单待发</span><strong>{{ row.remaining_quantity }} <small>{{ row.base_unit }}</small></strong>
              <small class="shipment-secondary">当前最多可发 {{ row.shippable_quantity }} {{ row.base_unit }}</small>
            </div>
            <div class="shipment-value"><span class="shipment-label">仓库现有</span><strong>{{ row.on_hand ?? '—' }} <small v-if="row.on_hand !== null">{{ row.base_unit }}</small></strong></div>
            <div class="shipment-quantity">
              <span class="shipment-label">本次发货</span>
              <div class="shipment-inputs">
                <label v-if="row.pack_size" class="shipment-input">
                  <el-input-number v-model="row.boxes" :aria-label="row.product_name + ' 本次发货（箱）'"
                    :min="0" :precision="0" :disabled="!canEdit || !row.shippable_quantity" :controls="false" placeholder="0" />
                  <span>箱</span>
                </label>
                <label class="shipment-input">
                  <el-input-number v-model="row.loose" :aria-label="row.product_name + ' 本次发货（' + row.base_unit + '）'"
                    :min="0" :precision="0" :disabled="!canEdit || !row.shippable_quantity" :controls="false" placeholder="0" />
                  <span>{{ row.base_unit }}</span>
                </label>
              </div>
              <small v-if="row.pack_size" class="shipment-total">本次合计 {{ shipmentQuantity(row) }} {{ row.base_unit }}</small>
              <small v-if="invalidQuantity(row)" role="alert" class="shipment-limit">最多可发 {{ row.shippable_quantity }} {{ row.base_unit }}，请减少本次发货量。</small>
            </div>
            <div class="shipment-value shipment-estimate">
              <span class="shipment-label">出库后预计库存</span>
              <strong>{{ row.on_hand === null || invalidQuantity(row) ? '—' : row.on_hand - shipmentQuantity(row) }} <small v-if="row.on_hand !== null && !invalidQuantity(row)">{{ row.base_unit }}</small></strong>
              <small v-if="!invalidQuantity(row)" class="shipment-secondary">发后待发 {{ row.remaining_quantity - shipmentQuantity(row) }} {{ row.base_unit }}</small>
            </div>
            <p v-if="row.stock_note" class="shipment-stock-note">{{ row.stock_note }}</p>
          </li>
        </ul>
      </template>
    </section>

    <el-form v-if="rows.length" label-position="top" class="shipment-fields" @submit.prevent="submit">
      <el-form-item label="出库日期" required>
        <input v-model="date" type="date" class="native-input" aria-label="出库日期" :min="order.business_date" :max="today" :disabled="busy" />
      </el-form-item>
      <el-form-item label="出库备注">
        <el-input v-model="note" aria-label="出库备注" maxlength="500" :disabled="busy" />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon class="shipment-error">
        <el-button v-if="refreshRequired" text size="small" :loading="loading" @click="refreshPreview">重新核对库存</el-button>
      </el-alert>
      <div class="shipment-footer">
        <span role="status">本次发货 <strong>{{ chosen.length }}</strong> 种商品</span>
        <div class="shipment-actions">
          <el-button :disabled="busy" @click="visible = false">取消</el-button>
          <el-button type="primary" :loading="busy" :disabled="!canSubmit" @click="submit">确认出库</el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
:global(.shipment-dialog) {
  display: flex;
  flex-direction: column;
  max-height: calc(100dvh - 24px);
}

:global(.shipment-dialog > .el-dialog__body) {
  overflow-y: auto;
  overscroll-behavior: contain;
}

.shipment-context, .shipment-heading, .shipment-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.shipment-context {
  padding: 10px 12px;
  border: 1px solid var(--line-subtle);
  border-radius: var(--radius-control);
  background: var(--canvas);
}

.shipment-context div { display: flex; flex-wrap: wrap; gap: 2px 10px; min-width: 0; overflow-wrap: anywhere; }
.shipment-context strong, .shipment-heading h3, .shipment-product strong, .shipment-value strong { color: var(--strong); }
.shipment-context span, .shipment-heading p, .shipment-product small, .shipment-value small, .shipment-input span { color: var(--muted); }
.shipment-lines { margin-top: 16px; }
.shipment-heading { margin-bottom: 10px; }
.shipment-heading h3 { margin: 0; font-size: 16px; }
.shipment-heading h3 span { margin-inline-start: 8px; color: var(--muted); font-size: 13px; font-weight: 500; }
.shipment-heading p { margin: 4px 0 0; line-height: 1.5; }
.shipment-context .el-button, .shipment-heading .el-button { flex: none; }

.shipment-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr) minmax(0, .85fr) minmax(0, 1.7fr) minmax(0, 1.1fr);
  align-items: center;
  gap: 8px 14px;
  padding: 11px 13px;
}

.shipment-table-heading { background: var(--canvas); border-radius: var(--radius-control) var(--radius-control) 0 0; font-weight: 600; }
.shipment-list { margin: 0; padding: 0; list-style: none; border: 1px solid var(--line-subtle); border-radius: 0 0 var(--radius-control) var(--radius-control); }
.shipment-row + .shipment-row { border-top: 1px solid var(--line-subtle); }
.shipment-product { overflow-wrap: anywhere; }
.shipment-product small { display: block; margin-top: 2px; }
.shipment-value strong { font-size: 17px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.shipment-value small { font-weight: 500; font-size: 13px; }
.shipment-estimate strong { color: var(--blue-dark); }
.shipment-secondary, .shipment-total, .shipment-limit { display: block; margin-top: 4px; overflow-wrap: anywhere; }
.shipment-total { color: var(--strong); font-weight: 600; }
.shipment-limit { color: var(--el-color-danger-dark-2); }
.shipment-inputs { display: flex; flex-wrap: wrap; gap: 5px 8px; }
.shipment-inputs > * { flex: 1 1 70px; min-width: 0; }
.shipment-input { display: flex; align-items: center; gap: 5px; }
.shipment-input .el-input-number { width: 100%; min-width: 0; }
.shipment-input span { flex: none; max-width: 35%; overflow-wrap: anywhere; }
.shipment-input :deep(.el-input__inner) { text-align: start; font-variant-numeric: tabular-nums; }
.shipment-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.shipment-stock-note { grid-column: 1 / -1; margin: 0; color: #805414; font-size: 13px; }
.shipment-empty { margin: 0; padding: 18px 12px; background: var(--canvas); border-radius: var(--radius-control); color: var(--muted); }

.shipment-fields { display: grid; grid-template-columns: minmax(155px, .6fr) minmax(0, 1.4fr); gap: 10px 14px; margin-top: 14px; }
.shipment-fields .el-form-item { min-width: 0; margin-bottom: 0; }
.shipment-error { margin-bottom: 10px; text-align: start; }
.shipment-footer { padding-top: 10px; border-top: 1px solid var(--line-subtle); color: var(--ink); text-align: start; flex-wrap: wrap; }
.shipment-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-inline-start: auto; }
.shipment-actions .el-button { margin: 0; }

@media (max-width: 680px) {
  .shipment-table-heading { display: none; }
  .shipment-list { display: grid; gap: 8px; border: 0; }
  .shipment-row, .shipment-row + .shipment-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    border: 1px solid var(--line);
    border-radius: var(--radius-control);
  }
  .shipment-product { grid-column: 1 / -1; border-bottom: 1px solid var(--line-subtle); padding-bottom: 6px; }
  .shipment-label { display: block; position: static; width: auto; height: auto; overflow: visible; clip-path: none; white-space: normal; color: var(--muted); font-size: 12px; margin-bottom: 3px; }
  .shipment-quantity, .shipment-estimate { grid-column: 1 / -1; }
  .shipment-input .el-input-number { --el-component-size: 44px; }
  .shipment-fields { grid-template-columns: minmax(0, 1fr); }
}
</style>
