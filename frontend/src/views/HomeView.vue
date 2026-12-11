<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref } from 'vue'
import { ArrowRight, Plus, Warning } from '@element-plus/icons-vue'
import { api, errorMessage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import WorkspaceQueues from '../components/WorkspaceQueues.vue'
import type { WorkspaceData } from '../reporting'
import { can, session } from '../session'
import type { RoleCode } from '../types'

const ReportsView = defineAsyncComponent(() => import('./ReportsView.vue'))
const labels: Record<RoleCode, { title: string; summary: string }> = {
  admin: { title: '经营总览', summary: '' },
  purchasing: { title: '采购工作台', summary: '查看采购到货进度和库存预警。' },
  sales: { title: '销售工作台', summary: '处理待确认的销售单，跟踪待发货订单。' },
  warehouse: { title: '仓库工作台', summary: '查看待收发货单据和需要处理的库存差异。' },
}
const data = ref<WorkspaceData>()
const busy = ref(false)
const error = ref('')
const role = computed(() => data.value?.role ?? session.value?.user.primary_role_code ?? 'sales')
const admin = computed(() => role.value === 'admin' && can('reports:read'))

async function loadWorkspace() {
  busy.value = true
  error.value = ''
  try {
    data.value = await api<WorkspaceData>('/workspace', { query: { stock_conflicts: true, internal_issues: true } })
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}
onMounted(loadWorkspace)
</script>

<template>
  <template v-if="admin">
    <ReportsView embedded :stock-alert-count="data?.stock_alert_count">
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false">
        <el-button text @click="loadWorkspace">重载待办</el-button>
      </el-alert>
      <WorkspaceQueues v-if="data?.queues.length" :queues="data.queues" />
    </ReportsView>
  </template>
  <template v-else>
    <PageHeading :title="labels[role].title" :summary="labels[role].summary">
      <template #actions>
        <RouterLink v-if="role === 'purchasing' && can('purchase:write')" class="action-link" to="/purchase/orders/new"><Plus aria-hidden="true" /> 新建采购单</RouterLink>
        <RouterLink v-if="role === 'sales' && can('sales:write')" class="action-link" to="/sales/orders/new"><Plus aria-hidden="true" /> 新建销售单</RouterLink>
        <RouterLink v-if="role === 'warehouse'" class="secondary-link" to="/inventory/adjustments">库存调整</RouterLink>
        <RouterLink v-if="can('internal_issues:submit')" class="secondary-link" to="/inventory/internal-issues">内部领用与报损</RouterLink>
      </template>
    </PageHeading>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="block-alert">
      <el-button text @click="loadWorkspace">重试</el-button>
    </el-alert>
    <RouterLink v-if="can('inventory:read')" class="panel workspace-alert" to="/inventory/alerts">
      <span class="metric-icon report-icon-amber"><Warning aria-hidden="true" /></span>
      <span><strong>库存预警</strong><small>可售量达到或低于阈值</small></span>
      <strong class="workspace-alert-count">{{ data?.stock_alert_count ?? '—' }}</strong>
      <ArrowRight aria-hidden="true" />
    </RouterLink>
    <div v-if="busy && !data" class="panel report-loading" v-loading="true" aria-busy="true"
      element-loading-text="加载待办…" aria-label="加载待办"></div>
    <WorkspaceQueues v-if="data?.queues.length" :queues="data.queues" />
  </template>
</template>
