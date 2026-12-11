<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { api, errorMessage } from '../api'
import { formatDateTime } from '../dateTime'
import { salesStatusLabels, type SalesOrder, type ShipmentPreviewLine } from '../sales'
import ShipmentDialog from './ShipmentDialog.vue'

const props = defineProps<{
  orders: SalesOrder[]
  loading: boolean
  detailLink: (id: number) => RouteLocationRaw
}>()
const emit = defineEmits<{ posted: [] }>()
const expandedId = ref<number>()
const expandedOrder = computed(() => props.orders.find((order) => order.id === expandedId.value))
const lines = shallowRef<ShipmentPreviewLine[]>([])
const previewLoading = ref(false)
const previewError = ref('')
const shipmentOrder = shallowRef<SalesOrder>()
const dialogOpen = ref(false)
const feedback = ref('')
let previewSequence = 0

async function loadPreview(order?: SalesOrder) {
  const sequence = ++previewSequence
  lines.value = []
  previewError.value = ''
  previewLoading.value = !!order
  if (!order) return

  try {
    const result = await api<ShipmentPreviewLine[]>(`/sales/orders/${order.id}/shipment-preview`)
    if (sequence === previewSequence) lines.value = result
  } catch (failure) {
    if (sequence === previewSequence) previewError.value = errorMessage(failure)
  } finally {
    if (sequence === previewSequence) previewLoading.value = false
  }
}

watch(expandedOrder, (order) => {
  if (!order) expandedId.value = undefined
  void loadPreview(order)
})

function toggle(order: SalesOrder) {
  expandedId.value = expandedId.value === order.id ? undefined : order.id
}

function openShipment(order: SalesOrder) {
  feedback.value = ''
  shipmentOrder.value = order
  dialogOpen.value = true
}

function posted() {
  feedback.value = `${shipmentOrder.value?.number} 已登记本批出库。`
  emit('posted')
}
</script>

<template>
  <div v-loading="loading" :aria-busy="loading" class="warehouse-shipments">
    <div class="warehouse-feedback" role="status">{{ feedback }}</div>
    <p v-if="!orders.length && !loading" class="warehouse-empty">暂无待发销售单</p>
    <ul v-else aria-label="待发销售单" class="warehouse-orders">
      <li v-for="order in orders" :key="order.id" class="warehouse-order">
        <div class="warehouse-order-summary">
          <div class="warehouse-order-name">
            <RouterLink class="table-link" :to="detailLink(order.id)">{{ order.number }}</RouterLink>
            <span>{{ order.customer_name || '散客' }}</span>
          </div>
          <small class="warehouse-order-time">建单 {{ formatDateTime(order.created_at) }}</small>
          <span class="status" :class="{ 'status-attention': order.status === 'partial' }">{{ salesStatusLabels[order.status] }}</span>
          <el-button class="warehouse-preview-toggle" :aria-expanded="expandedId === order.id"
            :aria-controls="expandedId === order.id ? 'warehouse-preview-' + order.id : undefined" @click="toggle(order)">
            {{ expandedId === order.id ? '收起待发货品' : '查看待发货品' }}
          </el-button>
        </div>
        <section v-if="expandedId === order.id" :id="'warehouse-preview-' + order.id"
          :aria-label="order.number + ' 待发货品'" :aria-busy="previewLoading" class="warehouse-preview">
          <p v-if="previewLoading" class="warehouse-empty" role="status">正在核对待发货品…</p>
          <el-alert v-else-if="previewError" :title="previewError" type="error" show-icon :closable="false">
            <el-button text @click="loadPreview(order)">重试</el-button>
          </el-alert>
          <p v-else-if="!lines.length" class="warehouse-empty">本单当前没有待发货品。</p>
          <ul v-else class="warehouse-products">
            <li v-for="line in lines" :key="line.order_item_id" class="warehouse-product">
              <div class="warehouse-product-name">
                <strong>{{ line.product_name }}</strong><small>{{ line.sku }}</small>
              </div>
              <div class="warehouse-quantity"><span>本单待发</span><strong>{{ line.remaining_quantity }} <small>{{ line.base_unit }}</small></strong></div>
              <div class="warehouse-quantity"><span>当前最多可发</span><strong>{{ line.shippable_quantity }} <small>{{ line.base_unit }}</small></strong></div>
              <p v-if="line.stock_note" class="warehouse-stock-note">{{ line.stock_note }}</p>
            </li>
          </ul>
          <div v-if="!previewLoading && !previewError" class="warehouse-actions">
            <el-button @click="loadPreview(order)">刷新库存</el-button>
            <el-button type="primary" :disabled="!lines.some((line) => line.shippable_quantity > 0)" @click="openShipment(order)">登记出库</el-button>
          </div>
        </section>
      </li>
    </ul>
    <ShipmentDialog v-if="shipmentOrder" :key="shipmentOrder.id" v-model="dialogOpen" :order="shipmentOrder" @posted="posted" />
  </div>
</template>

<style scoped>
.warehouse-shipments { min-height: 88px; }
.warehouse-orders, .warehouse-products { margin: 0; padding: 0; list-style: none; }
.warehouse-order + .warehouse-order { border-top: 1px solid var(--line-subtle); }
.warehouse-order-summary, .warehouse-product { display: grid; align-items: center; gap: 8px 16px; }
.warehouse-order-summary { grid-template-columns: minmax(0, 1fr) minmax(0, .65fr) auto auto; padding: 10px 16px; }
.warehouse-order-name { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 12px; min-width: 0; overflow-wrap: anywhere; }
.warehouse-order-time, .warehouse-product-name small, .warehouse-quantity > span { color: var(--muted); }
.warehouse-preview { margin: 0 16px 12px; padding: 4px 12px 12px; background: var(--canvas); border: 1px solid var(--line-subtle); border-radius: var(--radius-control); }
.warehouse-product { grid-template-columns: minmax(0, 1.5fr) repeat(2, minmax(0, 1fr)); padding: 9px 0; }
.warehouse-product + .warehouse-product { border-top: 1px solid var(--line); }
.warehouse-product-name { overflow-wrap: anywhere; }
.warehouse-product-name small { display: block; }
.warehouse-quantity { display: flex; flex-wrap: wrap; gap: 2px 8px; align-items: baseline; font-variant-numeric: tabular-nums; }
.warehouse-quantity strong { font-size: 16px; color: var(--strong); }
.warehouse-stock-note { grid-column: 1 / -1; margin: 0; font-size: 13px; color: var(--el-color-warning-dark-2); }
.warehouse-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; padding-top: 6px; }
.warehouse-actions .el-button { margin: 0; }
.warehouse-empty, .warehouse-feedback:not(:empty) { margin: 0; padding: 12px 16px; }
.warehouse-feedback:not(:empty) { background: var(--canvas); color: var(--strong); }

@media (max-width: 680px) {
  .warehouse-order-summary, .warehouse-product { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .warehouse-order-name, .warehouse-product-name { grid-column: 1 / -1; }
  .warehouse-order-summary .status { justify-self: end; }
  .warehouse-preview-toggle, .warehouse-actions .el-button { min-height: 44px; }
  .warehouse-preview-toggle { grid-column: 1 / -1; justify-self: start; }
  .warehouse-quantity { flex-direction: column; align-items: flex-start; }
}
</style>
