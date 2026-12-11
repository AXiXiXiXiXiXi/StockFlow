<script setup lang="ts">
import { onMounted, ref } from 'vue'
import PageHeading from '../components/PageHeading.vue'
import { formatDateTime } from '../dateTime'
import { useListing } from '../listing'
import type { Audit } from '../types'

const labels: Record<string, string> = {
  'auth.login': '登录', 'auth.logout': '退出', 'user.create': '新增员工', 'user.update': '更新员工', 'user.delete': '删除员工',
  'category.create': '新增分类', 'category.update': '更新分类', 'category.delete': '删除分类',
  'product.create': '新增商品', 'product.update': '更新商品', 'product.delete': '删除商品',
  'product_request.submit': '提交新品申请', 'product_request.resubmit': '重提新品申请',
  'product_request.approve': '通过新品申请', 'product_request.return': '退回新品申请',
  'supplier.create': '新增供应商', 'supplier.update': '更新供应商',
  'inventory.opening': '期初入账',
  'inventory.adjustment': '库存调整', 'inventory.adjustment.posted': '确认调整', 'inventory.adjustment.cancelled': '取消调整',
  'internal_issue.create': '登记领用或报损', 'internal_issue.post': '确认领用或报损出库', 'internal_issue.cancel': '取消领用或报损单',
  'purchase.create': '新增采购单', 'purchase.update': '更新采购单', 'purchase.confirm': '确认采购单',
  'purchase.receive': '采购入库', 'purchase.close': '关闭采购余量', 'purchase.return': '采购退货', 'purchase.correct': '收货更正',
  'sales.create': '新增销售单', 'sales.update': '编辑销售单', 'sales.confirm': '确认并预留',
  'sales.ship': '销售出库', 'sales.close': '关闭销售余量', 'sales.return': '销售退货', 'sales.correct': '出库更正',
}
const { rows, page, pageSize, total, error, loading, load } = useListing<Audit>('/audit-logs')
const action = ref('')
const selected = ref<Audit | null>(null)
const detailOpen = ref(false)
function refresh() {
  return load({ action: action.value })
}
function filter() {
  page.value = 1
  void refresh()
}
function details(row: Audit) {
  selected.value = row
  detailOpen.value = true
}
onMounted(refresh)
</script>

<template>
  <PageHeading title="操作日志" summary="追溯登录、资料维护和库存入账操作。" />
  <section class="panel">
    <div class="toolbar">
      <el-select v-model="action" aria-label="操作类型" @change="filter">
        <el-option label="全部操作" value="" />
        <el-option v-for="(label, value) in labels" :key="value" :label="label" :value="value" />
      </el-select>
      <el-button @click="refresh">刷新</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="table-alert">
      <el-button text @click="refresh">重试</el-button>
    </el-alert>
    <el-table v-loading="loading" :aria-busy="loading" element-loading-text="加载中…"
      :data="rows" row-key="id" class="data-table" empty-text="暂无操作日志">
      <el-table-column label="操作时间" min-width="164"><template #default="{ row }"><time :datetime="row.created_at">{{ formatDateTime(row.created_at) }}</time></template></el-table-column>
      <el-table-column label="操作" min-width="114"><template #default="{ row }">{{ labels[row.action] ?? row.action }}</template></el-table-column>
      <el-table-column label="操作者编号" min-width="105"><template #default="{ row }">{{ row.actor_id ?? '—' }}</template></el-table-column>
      <el-table-column label="对象编号" min-width="105"><template #default="{ row }">{{ row.target_id ?? '—' }}</template></el-table-column>
      <el-table-column label="结果" width="90">
        <template #default="{ row }"><span class="status" :class="row.result === 'success' ? 'status-active' : 'status-error'">{{ row.result === 'success' ? '成功' : '失败' }}</span></template>
      </el-table-column>
      <el-table-column label="详情" width="90" align="right">
        <template #default="{ row }"><el-button text type="primary" @click="details(row)">查看</el-button></template>
      </el-table-column>
    </el-table>
    <div class="table-footer">
      <span>{{ total }} 条记录</span>
      <el-pagination v-model:current-page="page" :page-size="pageSize" :total="total" :pager-count="5" layout="prev, pager, next" @current-change="refresh" />
    </div>
  </section>
  <el-dialog v-model="detailOpen" title="操作详情" width="min(490px, 94vw)">
    <dl v-if="selected" class="document-facts">
      <dt>操作时间</dt><dd>{{ formatDateTime(selected.created_at) }}</dd>
      <dt>操作</dt><dd>{{ labels[selected.action] ?? selected.action }}</dd>
      <dt>对象</dt><dd>{{ selected.target_type }} #{{ selected.target_id ?? '—' }}</dd>
      <dt v-if="Object.keys(selected.details).length">记录内容</dt>
      <dd v-if="Object.keys(selected.details).length"><pre class="audit-detail">{{ JSON.stringify(selected.details, null, 2) }}</pre></dd>
    </dl>
  </el-dialog>
</template>
