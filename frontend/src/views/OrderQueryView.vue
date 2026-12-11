<script setup lang="ts">
import { Search } from '@element-plus/icons-vue'
import PageHeading from '../components/PageHeading.vue'
import { formatDateTime } from '../dateTime'
import { useOrderListing } from '../orderListing'
import { purchaseStatusLabels } from '../purchase'
import { salesStatusLabels, type SalesStatus } from '../sales'
import { can } from '../session'

interface OrderRow {
  id: number
  order_type: 'sales' | 'purchase'
  number: string
  status: SalesStatus
  business_date: string
  created_at: string
  partner: string
  item_count: number
}

const { filters, rows, page, pageSize, total, error, loading, refresh, search, changePage, openFromList }
  = useOrderListing<OrderRow>('orders')
const statuses = {
  draft: '草稿', confirmed: '已确认', partial: '部分履约', completed: '已完成', closed: '已关闭',
}

function statusLabel(row: OrderRow) {
  return row.order_type === 'purchase' ? purchaseStatusLabels[row.status] : salesStatusLabels[row.status]
}
</script>

<template>
  <PageHeading title="订单查询" summary="按单号、状态和日期查询岗位有权查看的订单。" />
  <section class="panel">
    <form class="toolbar" @submit.prevent="search">
      <el-input v-model="filters.keyword" :prefix-icon="Search" placeholder="单号、供应商或客户" aria-label="搜索订单" clearable @clear="search" />
      <el-select v-model="filters.kind" aria-label="订单类型" @change="search">
        <el-option label="全部可见类型" value="" />
        <el-option v-if="can('purchase:read')" label="采购订单" value="purchase" />
        <el-option v-if="can('sales:read')" label="销售订单" value="sales" />
      </el-select>
      <el-select v-model="filters.status" aria-label="订单状态" @change="search">
        <el-option label="全部状态" value="" />
        <el-option v-for="(label, value) in statuses" :key="value" :label="label" :value="value" />
      </el-select>
      <input v-model="filters.fromDate" class="native-input toolbar-date" type="date" aria-label="下单起始日期" :max="filters.toDate || undefined" />
      <input v-model="filters.toDate" class="native-input toolbar-date" type="date" aria-label="下单结束日期" :min="filters.fromDate || undefined" />
      <el-button native-type="submit">查询</el-button>
    </form>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="table-alert">
      <el-button text @click="refresh">重试</el-button>
    </el-alert>
    <el-table v-loading="loading" :aria-busy="loading" element-loading-text="加载中…"
      :data="rows" :row-key="(row: OrderRow) => row.order_type + ':' + row.id" class="data-table" empty-text="暂无符合条件的订单">
      <el-table-column label="订单编号" min-width="127">
        <template #default="{ row }"><RouterLink class="table-link" :to="openFromList('/' + row.order_type + '/orders/' + row.id)">{{ row.number }}</RouterLink></template>
      </el-table-column>
      <el-table-column label="类型" min-width="95">
        <template #default="{ row }">{{ row.order_type === 'purchase' ? '采购' : '销售' }}</template>
      </el-table-column>
      <el-table-column label="供应商或客户" min-width="157"><template #default="{ row }">{{ row.partner || '散客' }}</template></el-table-column>
      <el-table-column label="下单日期 / 建单时间" min-width="164">
        <template #default="{ row }">{{ row.business_date }}<small class="field-hint">{{ formatDateTime(row.created_at) }}</small></template>
      </el-table-column>
      <el-table-column prop="item_count" label="商品行数" min-width="90" align="right" />
      <el-table-column label="状态" min-width="105">
        <template #default="{ row }"><span class="status" :class="{ 'status-active': row.status === 'completed', 'status-attention': row.status === 'partial' }">{{ statusLabel(row) }}</span></template>
      </el-table-column>
    </el-table>
    <div class="table-footer">
      <span>{{ total }} 张订单</span>
      <el-pagination :current-page="page" :page-size="pageSize" :total="total" :pager-count="5" :disabled="loading"
        layout="prev, pager, next" @update:current-page="changePage" />
    </div>
  </section>
</template>
