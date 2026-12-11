<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { ElEmpty } from 'element-plus'
import { ArrowRight, Box, DataLine, Refresh, ShoppingCart, Warning } from '@element-plus/icons-vue'
import { api, errorMessage } from '../api'
import PageHeading from '../components/PageHeading.vue'
import { formatDateTime } from '../dateTime'
import TrendDetails from '../components/TrendDetails.vue'
import ReportNumber from '../components/ReportNumber.vue'
import ReportChart from '../components/ReportChart.vue'
import { localBusinessDate } from '../posting'
import { categoryChart, categoryColors, productChart, trendChart } from '../reportCharts'
import { formatCount, formatMoney, transactionLabels, type ReportOverview, type ReportTransaction } from '../reporting'

defineProps<{ embedded?: boolean; stockAlertCount?: number }>()

const today = localBusinessDate()
function startFor(days: number) {
  return new Date(Date.parse(today + 'T00:00:00Z') - (days - 1) * 86_400_000).toISOString().slice(0, 10)
}

const start = ref(startFor(7))
const end = ref(today)
const activePeriod = ref({ start: start.value, end: end.value })
const report = shallowRef<ReportOverview>()
const loading = ref(false)
const error = ref('')
const detailDay = ref('')
const detailKind = ref('')
const detailKeyword = ref('')
const detailPage = ref(1)
const pie = ref(false)
const pageSize = 12
let requestId = 0
let lastQuery: Record<string, string | number> = {}

const trend = computed(() => trendChart(report.value?.daily ?? []))
const productRanking = computed(() => productChart(report.value?.products ?? []))
const categories = computed(() => categoryChart(report.value?.categories ?? [], pie.value))
const selectedPreset = computed(() => {
  if (activePeriod.value.end !== today) return null
  return [7, 30].find((days) => activePeriod.value.start === startFor(days)) ?? null
})

async function load(quiet = false) {
  const request = ++requestId
  if (!quiet) {
    loading.value = true
    error.value = ''
    lastQuery = {
      date_from: activePeriod.value.start, date_to: activePeriod.value.end,
      business_date: detailDay.value, kind: detailKind.value, q: detailKeyword.value,
      page: detailPage.value, page_size: pageSize,
    }
  }
  try {
    const result = await api<ReportOverview>('/reports/overview', { query: lastQuery })
    if (request === requestId) report.value = result
  } catch (failure) {
    if (!quiet && request === requestId) {
      error.value = errorMessage(failure)
      report.value = undefined
    }
  } finally {
    if (request === requestId) loading.value = false
  }
}

function applyPeriod() {
  if (!start.value || !end.value || start.value > end.value || end.value > today) {
    error.value = '请选择有效的起止日期，结束日期不能晚于今天'
    return
  }
  activePeriod.value = { start: start.value, end: end.value }
  detailDay.value = ''
  detailPage.value = 1
  void load()
}

function preset(days: number) {
  start.value = startFor(days)
  end.value = today
  applyPeriod()
}

function filterDetails() {
  detailPage.value = 1
  void load()
}

function openDay(day: string) {
  detailDay.value = day
  filterDetails()
  document.getElementById('report-transactions')?.scrollIntoView({ block: 'start' })
}

function chartDay(index: number) {
  const day = report.value?.daily[index]
  if (day) openDay(day.business_date)
}

function amountEffect(row: ReportTransaction) {
  return formatMoney(row.order_type === 'sales' ? row.net_sales_amount : row.net_purchase_amount)
}

let refreshTimer: number
let refreshing = false
async function refreshVisible() {
  if (document.hidden || !report.value || loading.value || refreshing) return
  refreshing = true
  try { await load(true) } finally { refreshing = false }
}
onMounted(() => {
  void load()
  refreshTimer = window.setInterval(refreshVisible, 60000)
})
onBeforeUnmount(() => {
  window.clearInterval(refreshTimer)
  requestId++
})
</script>

<template>
  <PageHeading title="经营总览" summary="按实际收发和退货日期统计，差额更正计入原业务日期。">
    <template #actions><el-button class="report-refresh" :icon="Refresh" :loading="loading" @click="load()">刷新数据</el-button></template>
  </PageHeading>
  <section class="panel report-controls">
    <form class="toolbar report-period" @submit.prevent="applyPeriod">
      <div class="range-presets" role="group" aria-label="快捷时间范围">
        <el-button :aria-pressed="selectedPreset === 7" @click="preset(7)">近 7 天</el-button>
        <el-button :aria-pressed="selectedPreset === 30" @click="preset(30)">近 30 天</el-button>
      </div>
      <div class="report-dates">
        <label><span>起始日期</span><input v-model="start" class="native-input" type="date" :max="end || today" aria-label="统计起始日期" /></label>
        <label><span>结束日期</span><input v-model="end" class="native-input" type="date" :min="start" :max="today" aria-label="统计结束日期" /></label>
      </div>
      <el-button class="report-apply" type="primary" native-type="submit">应用日期</el-button>
    </form>
  </section>
  <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="block-alert">
    <el-button text @click="load()">重试</el-button>
  </el-alert>
  <div v-if="loading && !report" class="panel report-loading" v-loading="true" aria-busy="true"
    element-loading-text="加载经营数据…" aria-label="加载经营数据"></div>
  <slot v-if="!report" />
  <div v-if="report" class="report-content">
    <section class="report-kpis" :class="{ 'report-kpis--overview': embedded }" aria-label="关键经营指标">
      <article class="metric report-kpi">
        <div class="metric-label"><span class="metric-icon"><ShoppingCart aria-hidden="true" /></span>净销售额</div>
        <strong data-testid="net-sales-amount"><ReportNumber :amount="report.totals.net_sales_amount" money /></strong>
        <small>出库 {{ formatMoney(report.totals.sales_amount) }} · 退货 {{ formatMoney(report.totals.sales_return_amount) }}</small>
      </article>
      <article class="metric report-kpi">
        <div class="metric-label"><span class="metric-icon report-icon-green"><Box aria-hidden="true" /></span>净采购额</div>
        <strong data-testid="net-purchase-amount"><ReportNumber :amount="report.totals.net_purchase_amount" money /></strong>
        <small>入库 {{ formatMoney(report.totals.purchase_amount) }} · 退货 {{ formatMoney(report.totals.purchase_return_amount) }}</small>
      </article>
      <article class="metric report-kpi">
        <div class="metric-label"><span class="metric-icon"><DataLine aria-hidden="true" /></span>净销量</div>
        <strong data-testid="net-sales-quantity"><ReportNumber :amount="report.totals.net_sales_quantity" /></strong>
        <small>实发 {{ formatCount(report.totals.shipped_quantity) }} · 退回 {{ formatCount(report.totals.sales_return_quantity) }}</small>
      </article>
      <RouterLink v-if="embedded" class="metric report-kpi warning-kpi" to="/inventory/alerts">
        <div class="metric-label"><span class="metric-icon report-icon-amber"><Warning aria-hidden="true" /></span>低库存商品</div>
        <strong><ReportNumber v-if="stockAlertCount != null" :amount="stockAlertCount" /><template v-else>—</template></strong>
        <small>查看当前预警 <ArrowRight aria-hidden="true" /></small>
      </RouterLink>
    </section>

    <section class="panel report-trend" aria-labelledby="report-trend-title">
      <header class="panel-heading">
        <div><h2 id="report-trend-title">净金额趋势</h2><p class="panel-subtitle">按日比较实际销售和采购金额 · 单位为元</p></div>
        <div class="trend-actions"><span class="report-period-caption">{{ report.date_from }} 至 {{ report.date_to }}</span><TrendDetails :days="report.daily" :totals="report.totals" /></div>
      </header>
      <ReportChart v-if="report.totals.transaction_count" :option="trend" label="净销售额与净采购额趋势" @select="chartDay" />
      <ElEmpty v-else description="该日期范围内暂无出入库或退货记录" :image-size="66" />
    </section>

    <div v-if="report.totals.transaction_count" class="report-breakdown">
      <section class="panel">
        <header class="panel-heading"><div><h2>商品净销量排行</h2><p class="panel-subtitle">按实发减退货排序，最多展示 8 种商品</p></div></header>
        <ReportChart v-if="report.products.length" :option="productRanking" label="商品净销量柱状图" />
        <ElEmpty v-else description="该日期范围内暂无销售记录" :image-size="64" />
      </section>
      <section class="panel">
        <header class="panel-heading">
          <div><h2>实发销量构成</h2><p class="panel-subtitle">按商品当前分类统计</p></div>
          <el-button v-if="report.categories.length" text @click="pie = !pie">{{ pie ? '切换环形图' : '切换饼图' }}</el-button>
        </header>
        <div v-if="report.categories.length" class="category-preview">
          <ReportChart :option="categories" :label="pie ? '实发销量分类饼图' : '实发销量分类环形图'" />
          <ul class="category-values">
            <li v-for="(category, index) in report.categories" :key="category.category_id ?? 'other'">
              <span class="category-swatch" :style="{ backgroundColor: categoryColors[index] }" aria-hidden="true"></span>
              <span>{{ category.name }}</span><strong>{{ formatCount(category.quantity) }}</strong>
            </li>
          </ul>
        </div>
        <ElEmpty v-else description="该日期范围内暂无发货数量" :image-size="64" />
      </section>
    </div>

    <details class="panel daily-report">
      <summary><strong>逐日数据</strong><span>{{ report.daily.length }} 天</span></summary>
      <div class="daily-table-scroll">
        <el-table :data="report.daily" row-key="business_date" class="data-table">
          <el-table-column prop="business_date" label="业务日期" min-width="110" />
          <el-table-column prop="net_sales_quantity" label="净销量" min-width="72" align="right" />
          <el-table-column label="净销售额" min-width="95" align="right"><template #default="{ row }">{{ formatMoney(row.net_sales_amount) }}</template></el-table-column>
          <el-table-column label="净采购额" min-width="95" align="right"><template #default="{ row }">{{ formatMoney(row.net_purchase_amount) }}</template></el-table-column>
          <el-table-column label="操作" min-width="100" align="right"><template #default="{ row }"><el-button text type="primary" @click="openDay(row.business_date)">查看当日</el-button></template></el-table-column>
        </el-table>
      </div>
    </details>
    <slot />
    <section id="report-transactions" v-loading="loading" :aria-busy="loading" element-loading-text="加载明细…"
      class="panel" aria-labelledby="report-transactions-title">
      <header class="panel-heading">
        <div><h2 id="report-transactions-title">单据统计明细</h2><p class="panel-subtitle">此处筛选明细，图表显示所选日期区间的全部业务。</p></div>
      </header>
      <form class="toolbar" @submit.prevent="filterDetails">
        <el-select v-model="detailDay" aria-label="明细业务日期" @change="filterDetails">
          <el-option label="区间内全部日期" value="" />
          <el-option v-for="day in report.daily" :key="day.business_date" :label="day.business_date" :value="day.business_date" />
        </el-select>
        <el-select v-model="detailKind" aria-label="单据类型" @change="filterDetails">
          <el-option label="全部单据类型" value="" />
          <el-option v-for="(label, value) in transactionLabels" :key="value" :label="label" :value="value" />
        </el-select>
        <el-input v-model="detailKeyword" placeholder="按商品名称或编号搜索" aria-label="搜索报表商品" clearable @clear="filterDetails" />
        <el-button native-type="submit">查询明细</el-button>
      </form>
      <el-table :data="report.transactions.data" :row-key="(row: ReportTransaction) => row.kind + ':' + row.line_id"
        class="data-table" empty-text="当前筛选下暂无单据明细">
        <el-table-column label="统计日期 / 入账时间" min-width="164">
          <template #default="{ row }">{{ row.business_date }}<small class="field-hint">{{ formatDateTime(row.posted_at) }}</small></template>
        </el-table-column>
        <el-table-column label="业务单据" min-width="135">
          <template #default="{ row }">
            <strong>{{ transactionLabels[row.kind as keyof typeof transactionLabels] }} #{{ row.document_id }}</strong>
            <small v-if="row.kind.endsWith('correction') || row.kind.endsWith('return')" class="field-hint">
              {{ row.order_type === 'sales' ? '原出库' : '原入库' }} #{{ row.original_document_id }}
            </small>
          </template>
        </el-table-column>
        <el-table-column label="订单" min-width="124">
          <template #default="{ row }"><RouterLink class="table-link" :to="'/' + row.order_type + '/orders/' + row.order_id">{{ row.order_number }}</RouterLink></template>
        </el-table-column>
        <el-table-column label="商品" min-width="165">
          <template #default="{ row }">{{ row.product_name }}<small class="field-hint">{{ row.sku }}</small></template>
        </el-table-column>
        <el-table-column label="单据数量" min-width="89" align="right">
          <template #default="{ row }">{{ row.quantity > 0 && row.kind.endsWith('correction') ? '+' : '' }}{{ row.quantity }} {{ row.base_unit }}</template>
        </el-table-column>
        <el-table-column label="净金额影响" min-width="112" align="right">
          <template #default="{ row }">{{ amountEffect(row) }}</template>
        </el-table-column>
      </el-table>
      <div class="table-footer">
        <span>{{ report.transactions.pagination.total }} 条明细</span>
        <el-pagination v-model:current-page="detailPage" :page-size="pageSize" :total="report.transactions.pagination.total" :pager-count="5" layout="prev, pager, next" @current-change="load()" />
      </div>
    </section>
  </div>
</template>
