import { init, use, type ComposeOption } from 'echarts/core'
import { BarChart, LineChart, PieChart, type BarSeriesOption, type LineSeriesOption, type PieSeriesOption } from 'echarts/charts'
import {
  AriaComponent, GridComponent, LegendComponent, TooltipComponent,
  type AriaComponentOption, type GridComponentOption, type LegendComponentOption, type TooltipComponentOption,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { formatCount, formatMoney, type ReportCategory, type ReportDay, type ReportProduct } from './reporting'

use([BarChart, LineChart, PieChart, AriaComponent, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])
export { init }

export type ReportChartOption = ComposeOption<
  BarSeriesOption | LineSeriesOption | PieSeriesOption | GridComponentOption | LegendComponentOption | TooltipComponentOption | AriaComponentOption
>

const text = '#4e607c'
const line = '#dce6f2'
const blue = '#2e61a1'
const green = '#2d8269'
const compactCount = new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 })

function dayIndex(params: unknown): number | undefined {
  const first = Array.isArray(params) ? params[0] : params
  if (typeof first === 'object' && first !== null && 'dataIndex' in first && typeof first.dataIndex === 'number') {
    return first.dataIndex
  }
}

export function trendChart(days: ReportDay[]): ReportChartOption {
  return {
    animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    animationDuration: 360, animationDurationUpdate: 420, animationEasingUpdate: 'cubicOut',
    color: [blue, green],
    aria: { enabled: true, label: { description: '按实际业务日期统计的净销售额和净采购额折线图。可通过逐日统计表检查数值。' } },
    grid: { left: 18, right: 23, top: 43, bottom: 15, containLabel: true },
    legend: { top: 8, left: 17, textStyle: { color: text }, itemWidth: 18, itemHeight: 8 },
    xAxis: {
      type: 'category', boundaryGap: false, data: days.map((day) => day.business_date),
      axisLine: { lineStyle: { color: line } }, axisTick: { show: false },
      axisLabel: { color: text, formatter: (value: string) => value.slice(5), hideOverlap: true },
    },
    yAxis: {
      type: 'value', splitNumber: 5, axisLabel: { color: text, formatter: (value: number) => compactCount.format(value) },
      splitLine: { lineStyle: { color: line, type: 'dashed' } },
    },
    tooltip: {
      trigger: 'axis', renderMode: 'richText', confine: true,
      formatter(params: unknown) {
        const day = days[dayIndex(params) ?? -1]
        return day ? day.business_date + '\n净销售额 ' + formatMoney(day.net_sales_amount)
          + '\n净采购额 ' + formatMoney(day.net_purchase_amount)
          + '\n净销量 ' + formatCount(day.net_sales_quantity) : ''
      },
    },
    series: [
      { name: '净销售额', type: 'line', smooth: 0.2, smoothMonotone: 'x', data: days.map((day) => Number(day.net_sales_amount)), symbolSize: 8,
        showSymbol: days.length <= 31, lineStyle: { width: 2.4 }, areaStyle: { opacity: 0.08 } },
      { name: '净采购额', type: 'line', smooth: 0.2, smoothMonotone: 'x', data: days.map((day) => Number(day.net_purchase_amount)), symbolSize: 8,
        showSymbol: days.length <= 31, lineStyle: { width: 2, type: 'dashed' } },
    ],
  }
}

export function productChart(products: ReportProduct[]): ReportChartOption {
  const rows = [...products].reverse()
  const displayNames = new Map(rows.map((row) => [
    row.sku, rows.some((other) => other.sku !== row.sku && other.name === row.name) ? row.name + ' · ' + row.sku : row.name,
  ]))
  return {
    animation: false,
    aria: { enabled: true, label: { description: '商品净销量排行横向柱状图。退货量从实发量中扣除。' } },
    grid: { top: 12, bottom: 14, left: 12, right: 20, containLabel: true },
    xAxis: {
      type: 'value', minInterval: 1, axisLabel: { color: text, formatter: (value: number) => compactCount.format(value) },
      splitLine: { lineStyle: { color: line, type: 'dashed' } },
    },
    yAxis: {
      type: 'category', data: rows.map((product) => product.sku),
      axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: text, width: 105, overflow: 'truncate', formatter: (sku: string) => displayNames.get(sku) ?? sku },
    },
    tooltip: {
      trigger: 'axis', renderMode: 'richText', confine: true,
      formatter(params: unknown) {
        const row = rows[dayIndex(params) ?? -1]
        return row ? row.name + ' · ' + row.sku + '\n净销量 ' + formatCount(row.net_sales_quantity)
          + ' ' + row.base_unit : ''
      },
    },
    series: [{
      type: 'bar', name: '净销量', barMaxWidth: 21,
      data: rows.map((row) => ({
        value: row.net_sales_quantity, itemStyle: { color: row.net_sales_quantity < 0 ? '#aa6759' : blue, borderRadius: 5 },
      })),
    }],
  }
}

export const categoryColors = ['#456d9b', '#568a7b', '#b18550', '#786e9e', '#627a91', '#a66962', '#89985c', '#64849a']

export function categoryChart(categories: ReportCategory[], pie: boolean): ReportChartOption {
  return {
    animation: false,
    color: categoryColors,
    aria: { enabled: true, label: { description: '按商品当前分类统计的实发数量占比。图下方有逐项数值。' } },
    tooltip: { trigger: 'item', renderMode: 'richText', confine: true, formatter: '{b}\n实发 {c} · {d}%' },
    series: [{
      type: 'pie', name: '实发销量', radius: pie ? '72%' : ['52%', '76%'], center: ['50%', '50%'],
      data: categories.map((category) => ({ name: category.name, value: category.quantity })),
      label: { show: false }, labelLine: { show: false },
      itemStyle: { borderColor: '#fff', borderWidth: 2 },
    }],
  }
}
