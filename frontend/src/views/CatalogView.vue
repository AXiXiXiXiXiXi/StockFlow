<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Delete, Edit, Plus, Search } from '@element-plus/icons-vue'
import { api, errorMessage, getPage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import DeleteRecordDialog from '../components/DeleteRecordDialog.vue'
import { useListing } from '../listing'
import { can } from '../session'
import type { Category, Product, Supplier } from '../types'

const props = defineProps<{ kind: 'products' | 'categories' | 'suppliers' }>()
const settings = {
  products: { title: '商品管理', singular: '商品', summary: '维护商品编号、基础单位与采购包装规格。' },
  categories: { title: '商品分类', singular: '分类', summary: '维护门店商品的分类。' },
  suppliers: { title: '供应商', singular: '供应商', summary: '管理供应商资料和日常联系信息。' },
}[props.kind]
const path = '/' + props.kind
const canEdit = computed(() => can(props.kind === 'suppliers' ? 'suppliers:write' : 'products:write'))
const supportsDelete = props.kind !== 'suppliers'
type CatalogRow = Category | Product | Supplier
const { rows, page, total, pageSize, loading, error, load } = useListing<CatalogRow>(path)
const keyword = ref('')
const active = ref('')
const dialog = ref(false)
const editing = ref<number | null>(null)
const deleting = ref<{ id: number; name: string } | null>(null)
const saving = ref(false)
const formError = ref('')
const feedback = ref('')
const categoryOptions = ref<Category[]>([])
const categoryLoading = ref(false)
let categoryRequest = 0

const newDraft = () => ({
  name: '', active: true, sku: '', category_id: null as number | null,
  base_unit: '', purchase_unit: '', pack_size: 1, low_stock_threshold: null as number | null,
  code: '', contact_name: '', phone: '', note: '',
})
const draft = ref(newDraft())

function refresh() {
  return load({ q: keyword.value, active: active.value })
}
function search() {
  page.value = 1
  void refresh()
}

function afterDelete() {
  page.value = Math.min(page.value, Math.max(1, Math.ceil((total.value - 1) / pageSize)))
  feedback.value = settings.singular + '已删除'
  void refresh()
}

async function searchCategories(q = '') {
  if (props.kind !== 'products') return
  const request = ++categoryRequest
  categoryLoading.value = true
  try {
    const result = await getPage<Category>('/categories', { q, active: true, page_size: 30 })
    if (request !== categoryRequest) return
    const selected = categoryOptions.value.find((item) => item.id === draft.value.category_id)
    categoryOptions.value = selected && !result.data.some((item) => item.id === selected.id)
      ? [selected, ...result.data] : result.data
  } catch (failure) {
    if (request === categoryRequest) formError.value = errorMessage(failure)
  } finally {
    if (request === categoryRequest) categoryLoading.value = false
  }
}

let createButton: HTMLElement | null = null

function openCreate(event: MouseEvent) {
  createButton = event.currentTarget as HTMLElement
  openEditor()
}

function positionCreateTransition(overlay: Element) {
  const panel = overlay.querySelector<HTMLElement>('.el-dialog')
  if (!panel || !createButton) return
  // Measure around the panel centre so its initial scale does not shift the origin.
  panel.style.removeProperty('--create-x')
  panel.style.removeProperty('--create-y')
  const button = createButton.getBoundingClientRect()
  const form = panel.getBoundingClientRect()
  const dx = button.left + button.width / 2 - form.left - form.width / 2
  const dy = button.top + button.height / 2 - form.top - form.height / 2
  const distance = Math.min(1, 120 / (Math.hypot(dx, dy) || 1))
  panel.style.setProperty('--create-x', dx * distance + 'px')
  panel.style.setProperty('--create-y', dy * distance + 'px')
}

const createTransition = { name: 'dialog', onEnter: positionCreateTransition }

function openEditor(row?: CatalogRow) {
  editing.value = row?.id ?? null
  formError.value = ''
  draft.value = { ...newDraft(), ...row }
  if (row && 'category' in row) categoryOptions.value = [row.category]
  dialog.value = true
  void searchCategories()
}

async function save() {
  if (saving.value) return
  const values = draft.value
  formError.value = ''
  if (!values.name.trim() || (props.kind === 'products' && (
    !values.sku.trim() || !values.category_id || !values.base_unit.trim() || !values.purchase_unit.trim() || !values.pack_size
  )) || (props.kind === 'suppliers' && !values.code.trim())) {
    formError.value = '请填写所有必填字段'
    return
  }
  const basic = { name: values.name, active: values.active }
  const body = props.kind === 'products' ? {
    ...basic, sku: values.sku, category_id: values.category_id, base_unit: values.base_unit,
    purchase_unit: values.purchase_unit, pack_size: values.pack_size, low_stock_threshold: values.low_stock_threshold,
  } : props.kind === 'suppliers' ? {
    ...basic, code: values.code, contact_name: values.contact_name, phone: values.phone, note: values.note,
  } : basic
  saving.value = true
  try {
    await api(editing.value ? path + '/' + editing.value : path, { method: editing.value ? 'PUT' : 'POST', body })
    dialog.value = false
    feedback.value = settings.singular + '已保存'
    await refresh()
  } catch (failure) {
    formError.value = errorMessage(failure)
  } finally {
    saving.value = false
  }
}
onMounted(refresh)
</script>

<template>
  <PageHeading :title="settings.title" :summary="settings.summary">
    <template v-if="canEdit" #actions>
      <el-button type="primary" :icon="Plus" @click="openCreate">新建{{ settings.singular }}</el-button>
    </template>
  </PageHeading>
  <el-alert v-if="feedback" :title="feedback" type="success" show-icon class="block-alert" @close="feedback = ''" />
  <section class="panel">
    <form class="toolbar" @submit.prevent="search">
      <el-input v-model="keyword" :prefix-icon="Search" placeholder="按名称或编号搜索" aria-label="搜索" clearable @clear="search" />
      <el-select v-model="active" aria-label="状态" @change="search">
        <el-option label="全部状态" value="" />
        <el-option label="启用" value="true" />
        <el-option label="停用" value="false" />
      </el-select>
      <el-button native-type="submit">查询</el-button>
    </form>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="table-alert">
      <el-button text @click="refresh">重试</el-button>
    </el-alert>
    <el-table v-loading="loading" :aria-busy="loading" element-loading-text="加载中…"
      :data="rows" row-key="id" class="data-table" empty-text="暂无符合条件的记录">
      <el-table-column v-if="kind === 'products'" prop="sku" label="商品编号" min-width="130" />
      <el-table-column v-if="kind === 'suppliers'" prop="code" label="供应商编号" min-width="130" />
      <el-table-column prop="name" label="名称" min-width="160" />
      <el-table-column v-if="kind === 'products'" prop="category.name" label="分类" min-width="100" />
      <el-table-column v-if="kind === 'products'" label="采购包装" min-width="135">
        <template #default="{ row }">1 {{ row.purchase_unit }} = {{ row.pack_size }} {{ row.base_unit }}</template>
      </el-table-column>
      <el-table-column v-if="kind === 'products'" prop="low_stock_threshold" label="预警阈值" align="right" min-width="90">
        <template #default="{ row }">{{ row.low_stock_threshold ?? '—' }}</template>
      </el-table-column>
      <el-table-column v-if="kind === 'suppliers'" prop="contact_name" label="联系人" min-width="110" />
      <el-table-column v-if="kind === 'suppliers'" prop="phone" label="电话" min-width="130" />
      <el-table-column label="状态" width="88">
        <template #default="{ row }"><span class="status" :class="row.active ? 'status-active' : ''">{{ row.active ? '启用' : '停用' }}</span></template>
      </el-table-column>
      <el-table-column v-if="canEdit" label="操作" :width="supportsDelete ? 184 : 120" align="center">
        <template #default="{ row }">
          <div :class="{ 'table-row-actions': supportsDelete }">
            <el-button text type="primary" :icon="Edit" @click="openEditor(row)">编辑</el-button>
            <el-button v-if="supportsDelete" text type="danger" :icon="Delete"
              @click="deleting = { id: row.id, name: row.sku ? row.name + '（' + row.sku + '）' : row.name }">删除</el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <div class="table-footer">
      <span>{{ total }} 条记录</span>
      <el-pagination v-model:current-page="page" :page-size="pageSize" :total="total" :pager-count="5" layout="prev, pager, next" @current-change="refresh" />
    </div>
  </section>
  <DeleteRecordDialog v-if="supportsDelete" v-model="deleting" :endpoint="path" :kind="settings.singular" @deleted="afterDelete" />
  <el-dialog v-model="dialog" :transition="editing ? 'dialog' : createTransition"
    :modal-class="editing ? undefined : 'catalog-create-overlay'" :title="(editing ? '编辑' : '新建') + settings.singular"
    width="min(540px, 94vw)" :close-on-click-modal="false" :show-close="!saving">
    <el-alert v-if="formError" :title="formError" type="error" show-icon :closable="false" class="block-alert" />
    <el-form label-position="top" @submit.prevent="save">
      <el-form-item v-if="kind === 'products'" label="商品编号" required><el-input v-model="draft.sku" maxlength="64" /></el-form-item>
      <el-form-item v-if="kind === 'suppliers'" label="供应商编号" required><el-input v-model="draft.code" maxlength="64" /></el-form-item>
      <el-form-item :label="settings.singular + '名称'" required><el-input v-model="draft.name" :maxlength="kind === 'categories' ? 80 : 120" /></el-form-item>
      <template v-if="kind === 'products'">
        <el-form-item label="商品分类" required>
          <el-select v-model="draft.category_id" filterable remote :remote-method="searchCategories" :loading="categoryLoading" placeholder="搜索或选择分类">
            <el-option v-for="category in categoryOptions" :key="category.id" :label="category.name" :value="category.id" />
          </el-select>
          <small v-if="!categoryOptions.length && !categoryLoading" class="field-hint">可以先在商品分类中创建分类。</small>
        </el-form-item>
        <div class="form-grid">
          <el-form-item label="基础单位" required><el-input v-model="draft.base_unit" placeholder="例如 瓶" maxlength="20" /></el-form-item>
          <el-form-item label="采购单位" required><el-input v-model="draft.purchase_unit" placeholder="例如 箱" maxlength="20" /></el-form-item>
          <el-form-item label="每采购单位含量" required><el-input-number v-model="draft.pack_size" :min="1" :max="999999999" :precision="0" controls-position="right" /></el-form-item>
          <el-form-item label="低库存阈值"><el-input-number v-model="draft.low_stock_threshold" :min="0" :max="999999999" :precision="0" controls-position="right" placeholder="可选" /></el-form-item>
        </div>
      </template>
      <template v-if="kind === 'suppliers'">
        <div class="form-grid">
          <el-form-item label="联系人"><el-input v-model="draft.contact_name" maxlength="80" /></el-form-item>
          <el-form-item label="联系电话"><el-input v-model="draft.phone" maxlength="40" /></el-form-item>
        </div>
        <el-form-item label="备注"><el-input v-model="draft.note" type="textarea" maxlength="500" :rows="2" /></el-form-item>
      </template>
      <el-form-item label="启用"><el-switch v-model="draft.active" /></el-form-item>
      <div class="dialog-actions">
        <el-button :disabled="saving" @click="dialog = false">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="saving">保存</el-button>
      </div>
    </el-form>
  </el-dialog>
</template>
