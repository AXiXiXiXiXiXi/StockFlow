<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, errorMessage, getPage } from '../api'
import type { Balance } from '../types'

type View = 'common' | 'all'
type Option = Balance & { order_count?: number }

const props = defineProps<{ existingIds: ReadonlySet<number | undefined>; remaining: number }>()
const emit = defineEmits<{ add: [items: Balance[]] }>()
const visible = defineModel<boolean>({ required: true })
const view = ref<View>('common')
const keyword = ref('')
const query = ref('')
const page = ref(1)
const pageSize = 20
const total = ref(0)
const rows = ref<Option[]>([])
const checked = ref(new Map<number, Balance>())
const loading = ref(false)
const error = ref('')
const fallback = ref(false)
let requestId = 0

const showingCommon = computed(() => view.value === 'common' && !query.value)
const chosen = computed(() => [...checked.value.values()].filter((row) => !props.existingIds.has(row.product_id)))
const canAdd = computed(() => !loading.value && chosen.value.length > 0 && chosen.value.length <= props.remaining)

watch(visible, (open) => {
  if (!open) {
    ++requestId
    return
  }
  rows.value = []
  total.value = 0
  checked.value.clear()
  switchView('common')
})

function switchView(next: View) {
  view.value = next
  keyword.value = ''
  search()
}

function search() {
  query.value = keyword.value.trim()
  page.value = 1
  void load()
}

function changePage(next: number) {
  if (loading.value || next === page.value) return
  page.value = next
  void load()
}

function showRows(items: Option[]) {
  rows.value = items
  for (const item of items) {
    if (checked.value.has(item.product_id)) checked.value.set(item.product_id, item)
  }
}

async function load() {
  const request = ++requestId
  const current = () => request === requestId && visible.value
  loading.value = true
  error.value = ''
  fallback.value = false
  try {
    if (showingCommon.value) {
      const common = await api<{ balance: Balance; order_count: number }[]>('/sales/common-products')
      if (!current()) return
      if (common.length) {
        showRows(common.map(({ balance, order_count }) => ({ ...balance, order_count })))
        total.value = common.length
        return
      }
      view.value = 'all'
      fallback.value = true
    }
    const result = await getPage<Balance>('/inventory/balances', { q: query.value, active: true, page: page.value, page_size: pageSize })
    if (!current()) return
    total.value = result.pagination.total
    const lastPage = Math.max(1, Math.ceil(total.value / pageSize))
    if (page.value > lastPage) {
      page.value = lastPage
      void load()
      return
    }
    showRows(result.data)
  } catch (failure) {
    if (!current()) return
    rows.value = []
    total.value = 0
    error.value = errorMessage(failure)
  } finally {
    if (current()) loading.value = false
  }
}

function toggle(row: Balance, select: boolean) {
  if (!select) {
    checked.value.delete(row.product_id)
  } else if (!props.existingIds.has(row.product_id) && chosen.value.length < props.remaining) {
    checked.value.set(row.product_id, row)
  }
}

function add() {
  if (!canAdd.value) return
  emit('add', chosen.value)
  checked.value.clear()
  visible.value = false
}
</script>

<template>
  <el-dialog v-model="visible" title="批量选商品" width="min(760px, calc(100vw - 24px))" class="sales-product-picker"
    align-center :close-on-click-modal="false" append-to-body>
    <div class="picker-toolbar">
      <el-button-group aria-label="商品范围">
        <el-button :type="showingCommon ? 'primary' : 'default'" :aria-pressed="showingCommon" @click="switchView('common')">常用商品</el-button>
        <el-button :type="showingCommon ? 'default' : 'primary'" :aria-pressed="!showingCommon" @click="switchView('all')">全部商品</el-button>
      </el-button-group>
      <form class="picker-search" @submit.prevent="search">
        <el-input v-model="keyword" clearable maxlength="120" placeholder="按名称或编号搜索全部商品" aria-label="搜索商品" @clear="search" />
        <el-button native-type="submit">搜索</el-button>
      </form>
    </div>
    <p v-if="fallback" class="picker-note" role="status">近 30 天暂无常用商品，已显示全部启用商品。</p>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false">
      <el-button text @click="load">重试</el-button>
    </el-alert>
    <section class="picker-results" :aria-busy="loading" aria-label="商品列表">
      <p v-if="loading && !rows.length" class="picker-note" role="status">正在读取商品…</p>
      <p v-else-if="!loading && !rows.length && !error" class="picker-note">暂无符合条件的商品。</p>
      <ul v-if="rows.length" v-loading="loading" role="list" class="picker-list">
        <li v-for="row in rows" :key="row.product_id" class="picker-row">
          <el-checkbox :model-value="checked.has(row.product_id)"
            :disabled="loading || existingIds.has(row.product_id) || (!checked.has(row.product_id) && chosen.length >= remaining)"
            @change="toggle(row, $event === true)">
            <strong>{{ row.product.name }}</strong><small>{{ row.product.sku }}</small>
          </el-checkbox>
          <div class="picker-stock">
            <span>可售 {{ row.available }} {{ row.product.base_unit }}</span>
            <small v-if="row.pending_adjustment_id" class="picker-warning">库存差异待处理</small>
            <small v-else-if="row.available === 0" class="picker-warning">缺货</small>
          </div>
          <small v-if="existingIds.has(row.product_id)" class="picker-added">已添加</small>
          <small v-else-if="showingCommon">近 30 天 {{ row.order_count }} 单</small>
        </li>
      </ul>
      <div v-if="!showingCommon && total > pageSize" class="picker-pagination">
        <el-pagination :current-page="page" :page-size="pageSize" :total="total" :pager-count="5"
          layout="prev, pager, next" :disabled="loading" @current-change="changePage" />
      </div>
    </section>
    <template #footer>
      <div class="picker-footer">
        <div><span role="status">已选 {{ chosen.length }} 种</span>
          <el-button v-if="chosen.length" text @click="checked.clear()">清空选择</el-button>
          <small v-if="chosen.length >= remaining" class="picker-warning">本单最多 100 种商品</small>
        </div>
        <div class="picker-actions">
          <el-button @click="visible = false">取消</el-button>
          <el-button type="primary" :disabled="!canAdd" @click="add">添加到订单</el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
:global(.sales-product-picker) { display: flex; flex-direction: column; max-height: calc(100dvh - 24px); }
:global(.sales-product-picker > .el-dialog__body) { overflow-y: auto; overscroll-behavior: contain; }
.picker-toolbar, .picker-footer { display: flex; align-items: center; flex-wrap: wrap; justify-content: space-between; gap: 8px 14px; }
.picker-search { display: flex; align-items: center; flex: 1 1 260px; gap: 8px; }
.picker-search .el-input { min-width: 0; }
.picker-results { margin-top: 12px; }
.picker-note { margin: 10px 0 0; color: var(--muted); }
.picker-list { list-style: none; padding: 0; margin: 0; border: 1px solid var(--line-subtle); border-radius: var(--radius-control); }
.picker-row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(95px, .38fr) minmax(78px, .25fr); align-items: center; gap: 8px 12px; padding: 7px 11px; }
.picker-row + .picker-row { border-top: 1px solid var(--line-subtle); }
.picker-row .el-checkbox { height: auto; min-height: 42px; margin: 0; min-width: 0; white-space: normal; overflow-wrap: anywhere; }
.picker-row small { display: block; color: var(--muted); }
.picker-row .picker-added { color: var(--blue-dark); }
.picker-row .picker-warning, .picker-warning { color: #805414; }
.picker-pagination { display: flex; justify-content: flex-end; margin-top: 10px; }
.picker-footer { text-align: start; padding-top: 10px; border-top: 1px solid var(--line-subtle); }
.picker-footer small { display: block; }
.picker-actions { margin-inline-start: auto; display: flex; flex-wrap: wrap; gap: 8px; }
.picker-actions .el-button { margin: 0; }
@media (max-width: 600px) {
  :global(.sales-product-picker) { --el-dialog-padding-primary: 16px; }
  .picker-row { grid-template-columns: minmax(0, 1fr) auto; gap: 2px 9px; }
  .picker-row > small { grid-column: 2; }
  .picker-pagination { justify-content: center; }
  .picker-actions .el-button { min-height: 44px; }
}
</style>
