<script setup lang="ts">
import { computed } from 'vue'
import type { SalesOrder } from '../sales'

const props = defineProps<{ order: SalesOrder; showOrderTerms?: boolean }>()
const draft = computed(() => props.order.status === 'draft')
const items = computed(() => [...props.order.items].sort(
  (first, second) => Number(second.remaining_quantity > 0) - Number(first.remaining_quantity > 0),
))
</script>

<template>
  <ul class="sales-progress-items" aria-label="商品发货进度">
    <li v-for="item in items" :key="item.id" class="sales-progress-item">
      <div class="sales-progress-product">
        <strong>{{ item.product_name }}</strong>
        <small>{{ item.sku }}</small>
        <small v-if="showOrderTerms">
          ¥{{ item.unit_price }}/{{ item.base_unit }}<template v-if="!draft"> · 预留 {{ item.reserved_quantity }} {{ item.base_unit }}</template>
        </small>
      </div>
      <dl class="sales-progress-amounts">
        <div><dt>订购</dt><dd>{{ item.ordered_quantity }} {{ item.base_unit }}</dd></div>
        <template v-if="!draft">
          <div><dt>累计已发</dt><dd>{{ item.shipped_quantity }} {{ item.base_unit }}</dd></div>
          <div :class="{ 'sales-progress-pending': item.remaining_quantity > 0 }">
            <dt>还待发</dt><dd>{{ item.remaining_quantity }} {{ item.base_unit }}</dd>
          </div>
          <div v-if="item.closed_quantity"><dt>不再发</dt><dd>{{ item.closed_quantity }} {{ item.base_unit }}</dd></div>
          <div v-if="item.returned_quantity"><dt>已退货</dt><dd>{{ item.returned_quantity }} {{ item.base_unit }}</dd></div>
        </template>
      </dl>
    </li>
  </ul>
</template>

<style scoped>
.sales-progress-items { margin: 0; padding: 0; list-style: none; }
.sales-progress-item {
  display: grid;
  grid-template-columns: minmax(130px, 1fr) minmax(0, 3fr);
  gap: 8px 20px;
  align-items: center;
  padding: 12px 16px;
}
.sales-progress-item + .sales-progress-item { border-top: 1px solid var(--line-subtle); }
.sales-progress-product { min-width: 0; overflow-wrap: anywhere; }
.sales-progress-product strong { color: var(--strong); }
.sales-progress-product small { display: block; color: var(--muted); }
.sales-progress-amounts { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px 12px; margin: 0; }
.sales-progress-amounts dt { font-size: 12px; color: var(--muted); }
.sales-progress-amounts dd { margin: 2px 0 0; color: var(--ink); font-size: 15px; font-weight: 600; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.sales-progress-pending dd { color: var(--blue-dark); }

@media (max-width: 800px) {
  .sales-progress-item { grid-template-columns: minmax(0, 1fr); }
  .sales-progress-amounts { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
</style>
