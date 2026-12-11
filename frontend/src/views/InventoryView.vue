<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Plus, Search } from '@element-plus/icons-vue'
import PageHeading from '../components/PageHeading.vue'
import { formatDateTime } from '../dateTime'
import { useListing } from '../listing'
import { can } from '../session'
import type { Balance } from '../types'

const props = defineProps<{ mode: 'balances' | 'alerts' }>()
const isAlerts = props.mode === 'alerts'
const route = useRoute()
const path = '/inventory/' + props.mode
const { rows, page, total, pageSize, loading, error, load } = useListing<Balance>(path)
const keyword = ref(typeof route.query.q === 'string' ? route.query.q : '')

function refresh() {
  return load({ q: keyword.value })
}
function search() {
  page.value = 1
  void refresh()
}
onMounted(refresh)
</script>

<template>
  <PageHeading :title="isAlerts ? '库存预警' : '库存余额'"
    :summary="isAlerts ? '可售量达到或低于商品阈值时进入预警。' : '按商品查询实物、预留和可售数量。'">
    <template v-if="!isAlerts && can('inventory:opening')" #actions>
      <RouterLink to="/inventory/opening" class="action-link"><Plus aria-hidden="true" /> 期初录入</RouterLink>
    </template>
  </PageHeading>
  <section class="panel">
    <form class="toolbar" @submit.prevent="search">
      <el-input v-model="keyword" :prefix-icon="Search" placeholder="按商品名称或编号搜索" aria-label="搜索商品" clearable @clear="search" />
      <el-button native-type="submit">查询</el-button>
    </form>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="table-alert">
      <el-button text @click="refresh">重试</el-button>
    </el-alert>
    <el-table v-loading="loading" :aria-busy="loading" element-loading-text="加载中…"
      :data="rows" row-key="product_id" class="data-table"
      :empty-text="isAlerts ? '当前没有符合条件的低库存商品' : '暂无库存记录'">
      <el-table-column prop="product.sku" label="商品编号" min-width="132" />
      <el-table-column prop="product.name" label="商品" min-width="150" />
      <el-table-column prop="product.base_unit" label="单位" width="68" />
      <el-table-column prop="on_hand" label="实物库存" align="right" min-width="92" />
      <el-table-column prop="reserved" label="已预留" align="right" min-width="78" />
      <el-table-column prop="available" label="可售量" align="right" min-width="78" />
      <el-table-column v-if="isAlerts" prop="product.low_stock_threshold" label="预警阈值" align="right" min-width="89" />
      <el-table-column label="库存状态" min-width="110">
        <template #default="{ row }">
          <span class="status" :class="{ 'status-attention': isAlerts || row.pending_adjustment_id, 'status-active': !isAlerts && row.opened_at && !row.pending_adjustment_id }">
            {{ row.pending_adjustment_id ? '调整待处理' : isAlerts ? '低库存' : row.opened_at ? '已录期初' : '—' }}
          </span>
          <small v-if="!isAlerts && row.opened_at" class="field-hint">期初 {{ formatDateTime(row.opened_at) }}</small>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="96" align="right">
        <template #default="{ row }">
          <RouterLink class="table-link" :to="{ name: 'movements', query: { q: row.product.sku, product_id: row.product_id } }">查看流水</RouterLink>
        </template>
      </el-table-column>
    </el-table>
    <div class="table-footer">
      <span>{{ total }} 条记录</span>
      <el-pagination v-model:current-page="page" :page-size="pageSize" :total="total" :pager-count="5" layout="prev, pager, next" @current-change="refresh" />
    </div>
  </section>
</template>
