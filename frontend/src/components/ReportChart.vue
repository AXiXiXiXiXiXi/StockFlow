<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, type ReportChartOption } from '../reportCharts'

const props = defineProps<{ option: ReportChartOption; label: string }>()
const emit = defineEmits<{ select: [index: number] }>()
const container = ref<HTMLDivElement>()
let chart: ReturnType<typeof init> | undefined
let observer: ResizeObserver | undefined

onMounted(() => {
  if (!container.value) return
  chart = init(container.value)
  chart.setOption(props.option)
  chart.on('click', (event) => {
    if (event.componentType === 'series' && typeof event.dataIndex === 'number') emit('select', event.dataIndex)
  })
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(container.value)
})

watch(() => props.option, (option) => chart?.setOption(option, { replaceMerge: ['series'] }))

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>

<template>
  <div ref="container" class="report-chart" role="img" :aria-label="label"></div>
</template>
