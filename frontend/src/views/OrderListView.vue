<script setup lang="ts">
import { Plus, Search } from '@element-plus/icons-vue'
import PageHeading from '../components/PageHeading.vue'
import SalesProgressList from '../components/SalesProgressList.vue'
import WarehouseShipmentList from '../components/WarehouseShipmentList.vue'
import { formatDateTime } from '../dateTime'
import { useOrderListing } from '../orderListing'
import { orderListPath } from '../orderNavigation'
import { purchaseStatusLabels, type PurchaseOrder } from '../purchase'
import { salesProgressLabels, type SalesOrder } from '../sales'
import { can } from '../session'

const props = defineProps<{ kind: 'purchase' | 'sales' }>()
const purchase = props.kind === 'purchase'
const title = purchase ? '采购订单' : '销售订单'
const statusLabels = purchase ? purchaseStatusLabels : salesProgressLabels
const permission = props.kind + ':write'
const path = orderListPath(props.kind)
const { filters, rows, page, pageSize, total, error, loading, refresh, search, changePage, openFromList }
  = useOrderListing<PurchaseOrder | SalesOrder>(props.kind)
</script>

<template>
  <PageHeading :title="title" :summary="purchase ? '查看订购、分批收货、供应商退货和关闭余量。' : '查看销售草稿、库存预留、分批出库和客户退货。'">
    <template v-if="can(permission)" #actions>
      <RouterLink :to="openFromList(path + '/new')" class="action-link"><Plus aria-hidden="true" /> {{ purchase ? '新建采购单' : '新建销售单' }}</RouterLink>
    </template>
  </PageHeading>
  <section class="panel">
    <form class="toolbar" @submit.prevent="search">
      <el-input v-model="filters.keyword" :prefix-icon="Search" :placeholder="purchase ? '按单号或供应商搜索' : '按单号或客户搜索'" :aria-label="'搜索' + title" clearable @clear="search" />
      <el-select v-model="filters.status" :aria-label="purchase ? '采购状态' : '销售状态'" @change="search">
        <el-option label="全部状态" value="" />
        <el-option :label="purchase ? '待收货（含部分）' : '待发货（含部分）'" value="pending" />
        <el-option v-for="(label, key) in statusLabels" :key="key" :label="label" :value="key" />
      </el-select>
      <input v-model="filters.fromDate" class="native-input toolbar-date" type="date" aria-label="起始日期" :max="filters.toDate || undefined" />
      <input v-model="filters.toDate" class="native-input toolbar-date" type="date" aria-label="结束日期" :min="filters.fromDate || undefined" />
      <el-button native-type="submit">查询</el-button>
      <el-button v-if="!purchase" :loading="loading" @click="refresh">刷新进度</el-button>
    </form>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="table-alert">
      <el-button text @click="refresh">重试</el-button>
    </el-alert>
    <WarehouseShipmentList v-if="!purchase && can('sales:post') && ['pending', 'confirmed', 'partial'].includes(filters.status)"
      :orders="rows as SalesOrder[]" :loading="loading" :detail-link="(id) => openFromList(path + '/' + id)" @posted="refresh" />
    <SalesProgressList v-else-if="!purchase" :orders="rows as SalesOrder[]" :loading="loading"
      :detail-link="(id) => openFromList(path + '/' + id)" />
    <el-table v-else v-loading="loading" :aria-busy="loading" element-loading-text="加载中…"
      :data="rows" row-key="id" class="data-table" empty-text="暂无采购订单">
      <el-table-column label="采购单号" min-width="125">
        <template #default="{ row }"><RouterLink class="table-link" :to="openFromList(path + '/' + row.id)">{{ row.number }}</RouterLink></template>
      </el-table-column>
      <el-table-column label="供应商" prop="supplier_name" min-width="155" />
      <el-table-column label="下单日期 / 建单时间" min-width="164">
        <template #default="{ row }">{{ row.business_date }}<small class="field-hint">{{ formatDateTime(row.created_at) }}</small></template>
      </el-table-column>
      <el-table-column label="商品行数" width="95" align="right"><template #default="{ row }">{{ row.items.length }}</template></el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }"><span class="status" :class="{ 'status-active': row.status === 'completed', 'status-attention': row.status === 'partial' }">{{ statusLabels[row.status as keyof typeof statusLabels] }}</span></template>
      </el-table-column>
    </el-table>
    <div class="table-footer">
      <span>{{ total }} 条记录</span>
      <el-pagination :current-page="page" :page-size="pageSize" :total="total" :pager-count="5" :disabled="loading"
        layout="prev, pager, next" @update:current-page="changePage" />
    </div>
  </section>
</template>
