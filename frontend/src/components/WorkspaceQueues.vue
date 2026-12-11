<script setup lang="ts">
import { ArrowRight } from '@element-plus/icons-vue'
import type { RouteLocationRaw } from 'vue-router'
import { formatDateTime } from '../dateTime'
import { orderLink } from '../orderNavigation'
import { purchaseStatusLabels } from '../purchase'
import type { QueueKey, WorkQueue } from '../reporting'
import { salesStatusLabels } from '../sales'

defineProps<{ queues: WorkQueue[] }>()

const entries: Record<QueueKey, { label: string; list: string; detail: (id: number) => RouteLocationRaw }> = {
  pending_receipts: { label: '待收货', list: '/purchase/orders?receivable=1', detail: (id) => orderLink('/purchase/orders/' + id, 'home') },
  pending_shipments: { label: '待发货', list: '/sales/orders?fulfillable=1', detail: (id) => orderLink('/sales/orders/' + id, 'home') },
  draft_sales: { label: '待确认销售单', list: '/sales/orders?status=draft', detail: (id) => orderLink('/sales/orders/' + id, 'home') },
  pending_adjustments: { label: '库存差异待处理', list: '/inventory/adjustments?status=pending',
    detail: (id) => '/inventory/adjustments?status=pending&adjustment=' + id },
  adjustment_conflicts: { label: '预留冲突待协调', list: '/inventory/adjustments?status=pending&conflicts=1',
    detail: (id) => '/inventory/adjustments?status=pending&conflicts=1&adjustment=' + id },
  pending_internal_issues: { label: '领用与报损待确认', list: '/inventory/internal-issues?status=pending',
    detail: (id) => '/inventory/internal-issues?status=pending&issue=' + id },
  pending_product_requests: { label: '待审新品', list: '/product-requests?status=pending',
    detail: (id) => '/product-requests?status=pending&request=' + id },
}

function statusLabel(key: QueueKey, status: string) {
  if (key === 'pending_adjustments' || key === 'adjustment_conflicts') {
    return status === 'coordinate' ? '等销售协调' : status === 'review' ? '待仓库复核入账' : '待处理'
  }
  if (key === 'pending_product_requests') return '待审核'
  if (key === 'pending_internal_issues') return '待确认'
  return key === 'pending_receipts' ? purchaseStatusLabels[status as keyof typeof purchaseStatusLabels]
    : salesStatusLabels[status as keyof typeof salesStatusLabels]
}
</script>

<template>
  <section class="workspace-queues" aria-labelledby="work-queues-title">
    <h2 id="work-queues-title">岗位待办</h2>
    <div class="task-grid">
      <article v-for="queue in queues" :key="queue.key" class="panel task-panel" :aria-label="entries[queue.key].label">
        <header class="panel-heading">
          <div class="task-heading"><h3>{{ entries[queue.key].label }}</h3><strong>{{ queue.count }}</strong></div>
          <RouterLink :to="entries[queue.key].list" :aria-label="'查看全部' + entries[queue.key].label">查看全部 <ArrowRight aria-hidden="true" /></RouterLink>
        </header>
        <p v-if="!queue.items.length" class="task-empty">暂无待办</p>
        <RouterLink v-for="item in queue.items" :key="item.id" :to="entries[queue.key].detail(item.id)" class="task-entry">
          <span><strong>{{ item.number }}</strong><small>{{ item.label }}</small></span>
          <span class="task-date">
            <small v-if="item.business_date">{{ item.business_date }}</small>
            <small v-if="item.created_at">{{ queue.key === 'pending_product_requests' ? '提交' : '录入' }} {{ formatDateTime(item.created_at) }}</small>
            <span class="status">{{ statusLabel(queue.key, item.status) }}</span>
          </span>
        </RouterLink>
      </article>
    </div>
  </section>
</template>
