<script setup lang="ts">
import { ref, watch } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { ArrowDown, ArrowUp } from '@element-plus/icons-vue'
import { formatDateTime } from '../dateTime'
import { salesProgressLabels, salesProgressSummary, type SalesOrder } from '../sales'
import SalesShipmentProgress from './SalesShipmentProgress.vue'

const props = defineProps<{
  orders: SalesOrder[]
  loading: boolean
  detailLink: (id: number) => RouteLocationRaw
}>()
const expanded = ref<number>()

watch(() => props.orders, (orders) => {
  if (!orders.some((order) => order.id === expanded.value)) expanded.value = undefined
})
</script>

<template>
  <div v-loading="loading" :aria-busy="loading" class="sales-progress-list">
    <p v-if="!orders.length && !loading" class="sales-list-empty">暂无销售订单</p>
    <template v-if="orders.length">
      <div class="sales-list-grid sales-list-heading" aria-hidden="true">
        <span>销售单号 / 客户</span><span>下单日期 / 建单时间</span><span>发货进度</span><span></span>
      </div>
      <ul aria-label="销售订单" class="sales-list-orders">
        <li v-for="order in orders" :key="order.id" class="sales-list-order">
          <div class="sales-list-grid sales-list-summary">
            <div class="sales-list-customer">
              <RouterLink class="table-link" :to="detailLink(order.id)">{{ order.number }}</RouterLink>
              <small>{{ order.customer_name || '散客' }}</small>
            </div>
            <div class="sales-list-date">
              {{ order.business_date }}<small>建单 {{ formatDateTime(order.created_at) }}</small>
            </div>
            <div class="sales-list-progress">
              <span class="status" :class="{ 'status-active': order.status === 'completed', 'status-attention': order.status === 'partial' }">
                {{ salesProgressLabels[order.status] }}
              </span>
              <small>{{ salesProgressSummary(order) }}</small>
            </div>
            <el-button class="sales-list-toggle" :icon="expanded === order.id ? ArrowUp : ArrowDown"
              :aria-expanded="expanded === order.id" :aria-controls="expanded === order.id ? 'sales-progress-' + order.id : undefined"
              @click="expanded = expanded === order.id ? undefined : order.id">
              {{ expanded === order.id ? '收起发货进度' : '查看发货进度' }}
            </el-button>
          </div>
          <section v-if="expanded === order.id" :id="'sales-progress-' + order.id" :aria-label="order.number + ' 发货进度'" class="sales-list-expanded">
            <SalesShipmentProgress :order="order" />
            <div class="sales-list-expanded-footer">
              <RouterLink class="table-link" :to="detailLink(order.id)">查看订单详情</RouterLink>
            </div>
          </section>
        </li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.sales-progress-list { min-height: 72px; }
.sales-list-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.45fr) 145px; align-items: center; gap: 6px 16px; padding: 11px 16px; }
.sales-list-heading { color: var(--muted); background: var(--canvas); font-weight: 650; }
.sales-list-orders { margin: 0; padding: 0; list-style: none; }
.sales-list-order { border-bottom: 1px solid var(--line-subtle); }
.sales-list-summary > div { min-width: 0; overflow-wrap: anywhere; }
.sales-list-summary small { display: block; color: var(--muted); margin-top: 3px; }
.sales-list-toggle { justify-self: end; }
.sales-list-expanded { margin: 0 16px 12px; border: 1px solid var(--line-subtle); border-radius: var(--radius-control); background: var(--canvas); }
.sales-list-expanded-footer { display: flex; justify-content: flex-end; padding: 8px 16px; border-top: 1px solid var(--line-subtle); }
.sales-list-expanded-footer a { display: inline-flex; align-items: center; min-height: 32px; }
.sales-list-empty { margin: 0; padding: 18px 16px; color: var(--muted); }

@media (max-width: 800px) {
  .sales-list-grid { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
  .sales-list-heading { display: none; }
  .sales-list-date { text-align: right; }
  .sales-list-toggle { min-height: 44px; }
  .sales-list-expanded-footer a { min-height: 44px; }
}

@media (max-width: 380px) {
  .sales-list-grid { gap: 6px 10px; padding-inline: 12px; }
  .sales-list-expanded { margin-inline: 12px; }
}
</style>
