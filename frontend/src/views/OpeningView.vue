<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Delete, Plus } from '@element-plus/icons-vue'
import { api, errorMessage, getPage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import { localBusinessDate } from '../posting'
import type { Adjustment, Balance } from '../types'

let rowKey = 0
const newRow = () => ({ key: ++rowKey, product_id: null as number | null, quantity: 1 })
const rows = ref([newRow()])
const date = ref(localBusinessDate())
const note = ref('')
const choices = ref<Balance[]>([])
const loading = ref(false)
const saving = ref(false)
const confirming = ref(false)
const error = ref('')
const searchError = ref('')
const saved = ref<Adjustment | null>(null)
const today = date.value
let searchRequest = 0
let lastRequest: { signature: string; key: string } | undefined

const selected = computed(() => new Set(rows.value.map((row) => row.product_id).filter(Boolean)))
const choiceMap = computed(() => new Map(choices.value.map((row) => [row.product_id, row])))

async function searchProducts(q = '') {
  const request = ++searchRequest
  loading.value = true
  searchError.value = ''
  try {
    const result = await getPage<Balance>('/inventory/balances', { q, opening_eligible: true, page_size: 35 })
    if (request !== searchRequest) return
    const kept = choices.value.filter((row) => selected.value.has(row.product_id))
    choices.value = [...new Map([...kept, ...result.data].map((row) => [row.product_id, row])).values()]
  } catch (failure) {
    if (request === searchRequest) searchError.value = errorMessage(failure)
  } finally {
    if (request === searchRequest) loading.value = false
  }
}

function requestConfirmation() {
  error.value = ''
  if (!date.value || date.value > today || !note.value.trim()
    || rows.value.some((row) => !row.product_id || !Number.isInteger(row.quantity) || row.quantity <= 0)) {
    error.value = '请选择有效的业务日期和商品，并填写正整数数量与录入依据'
    return
  }
  confirming.value = true
}

async function submit() {
  if (saving.value) return
  saving.value = true
  error.value = ''
  const body = {
    business_date: date.value,
    note: note.value.trim(),
    items: rows.value.map((row) => ({ product_id: row.product_id, quantity: row.quantity })),
  }
  const signature = JSON.stringify(body)
  if (lastRequest?.signature !== signature) lastRequest = { signature, key: crypto.randomUUID() }
  try {
    saved.value = await api<Adjustment>('/inventory/adjustments/opening', {
      method: 'POST', body: { ...body, idempotency_key: lastRequest.key },
    })
    confirming.value = false
    rows.value = [newRow()]
    note.value = ''
    lastRequest = undefined
    await searchProducts()
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    saving.value = false
  }
}
onMounted(() => searchProducts())
</script>

<template>
  <PageHeading title="期初录入" summary="将启用系统前已经存在的存货，按商品的基础单位登记入账。">
    <template #actions><RouterLink class="secondary-link" to="/inventory">查看库存余额</RouterLink></template>
  </PageHeading>
  <el-alert v-if="saved" :title="'期初库存已入账 · 单据 #' + saved.id" type="success" show-icon class="block-alert" @close="saved = null">
    <RouterLink class="table-link" to="/inventory/movements">查看库存流水</RouterLink>
  </el-alert>
  <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="block-alert" />
  <section class="panel opening-panel">
    <header class="panel-heading"><h2>期初单据</h2></header>
    <el-form label-position="top" class="opening-form" @submit.prevent="requestConfirmation">
      <div class="form-grid opening-fields">
        <el-form-item label="业务日期" required><input v-model="date" type="date" class="native-input" :max="today" aria-label="业务日期" /></el-form-item>
        <el-form-item label="录入依据" required><el-input v-model="note" placeholder="例如 门店上线实盘" maxlength="500" /></el-form-item>
      </div>
      <h3>商品明细</h3>
      <el-alert v-if="searchError" :title="searchError" type="error" show-icon :closable="false" class="block-alert">
        <el-button text @click="searchProducts()">重试</el-button>
      </el-alert>
      <div v-for="(row, index) in rows" :key="row.key" class="opening-line">
        <el-form-item :label="'商品 ' + (index + 1)" required>
          <el-select v-model="row.product_id" filterable remote :remote-method="searchProducts" :loading="loading"
            placeholder="搜索或选择尚未开账的商品" no-data-text="暂无符合条件的商品" @visible-change="(open: boolean) => open && searchProducts()">
            <el-option v-for="entry in choices" :key="entry.product_id" :value="entry.product_id"
              :disabled="selected.has(entry.product_id) && row.product_id !== entry.product_id"
              :label="entry.product.name + ' · ' + entry.product.sku" />
          </el-select>
        </el-form-item>
        <el-form-item :label="'实盘数量' + (row.product_id && choiceMap.has(row.product_id) ? '（' + choiceMap.get(row.product_id)?.product.base_unit + '）' : '')" required>
          <el-input-number v-model="row.quantity" :min="1" :max="999999999" :precision="0" controls-position="right" />
        </el-form-item>
        <el-button :icon="Delete" text :disabled="rows.length === 1" :aria-label="'移除商品 ' + (index + 1)" @click="rows.splice(index, 1)" />
      </div>
      <el-button :icon="Plus" :disabled="rows.length >= 100" @click="rows.push(newRow())">添加商品</el-button>
      <div class="form-footer">
        <span>每个商品可录入一次期初库存。</span>
        <el-button type="primary" native-type="submit">核对并入账</el-button>
      </div>
    </el-form>
  </section>
  <el-dialog v-model="confirming" title="确认期初入账" width="min(500px, 94vw)"
    :show-close="!saving" :close-on-click-modal="false" :close-on-press-escape="!saving">
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="block-alert" />
    <p class="confirmation-date">业务日期 {{ date }} · {{ rows.length }} 种商品</p>
    <ul class="confirmation-list">
      <li v-for="row in rows" :key="row.key">
        <span>{{ row.product_id ? choiceMap.get(row.product_id)?.product.name : '' }}</span>
        <strong>{{ row.quantity }} {{ row.product_id ? choiceMap.get(row.product_id)?.product.base_unit : '' }}</strong>
      </li>
    </ul>
    <template #footer>
      <el-button :disabled="saving" @click="confirming = false">返回修改</el-button>
      <el-button type="primary" :loading="saving" @click="submit">确认入账</el-button>
    </template>
  </el-dialog>
</template>
