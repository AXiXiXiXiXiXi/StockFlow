<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { ReportDay, ReportMetrics } from '../reporting'
import { useSpring, reduceMotion } from '../spring'
import ReportNumber from './ReportNumber.vue'

const props = defineProps<{ days: ReportDay[]; totals: ReportMetrics }>()
const dialog = ref<HTMLDialogElement>()
const visible = ref(false)
const selected = ref('')
const view = ref<'daily' | 'period'>('daily')
const index = computed(() => {
  const found = props.days.findIndex(day => day.business_date === selected.value)
  return found < 0 ? props.days.length - 1 : found
})
const day = computed(() => props.days[index.value])
const metrics = computed(() => view.value === 'daily' ? day.value : props.totals)
const share = computed(() => props.totals.shipped_quantity ? (day.value?.shipped_quantity ?? 0) / props.totals.shipped_quantity : 0)
const needle = useSpring(0, 200, 17)
watch(share, value => needle.to(value * 180), { immediate: true })
const offset = useSpring(0)
const stretch = useSpring(0, 350, 18)
let drag: { id: number; y: number; base: number; time: number; last: number; velocity: number } | undefined
function open() {
  offset.set(0)
  visible.value = true
}
function close() {
  drag = undefined
  offset.stop()
  visible.value = false
}
function enterDialog() {
  if (!dialog.value?.open) dialog.value?.showModal()
}
function finishClose() {
  dialog.value?.close()
  offset.set(0)
}
function grab(e: PointerEvent) {
  if (!visible.value || !e.isPrimary || e.button !== 0) return
  offset.stop()
  drag = { id: e.pointerId, y: e.clientY, base: offset.value.value, time: e.timeStamp, last: offset.value.value, velocity: offset.velocity() }
  const handle = e.currentTarget as HTMLElement
  handle.setPointerCapture(e.pointerId)
}
function move(e: PointerEvent) {
  if (!drag || drag.id !== e.pointerId) return
  const raw = drag.base + e.clientY - drag.y
  const limit = (dialog.value?.offsetHeight ?? 320) * .65
  let position = raw
  if (raw < 0) position = -54 * (1 - Math.exp(raw / 85))
  if (raw > limit) position = limit + 54 * (1 - Math.exp((limit - raw) / 85))
  const elapsed = Math.max(4, e.timeStamp - drag.time)
  drag.velocity = .3 * drag.velocity + .7 * (position - drag.last) * 1000 / elapsed
  offset.set(position, drag.velocity)
  drag.last = position
  drag.time = e.timeStamp
}
function release(e: PointerEvent) {
  if (!drag || drag.id !== e.pointerId) return
  const speed = drag.velocity * Math.exp(-Math.max(0, e.timeStamp - drag.time) / 90)
  drag = undefined
  if (e.type === 'pointerup' && offset.value.value + speed * .12 > 120) void close()
  else offset.to(0, speed)
}
function slide(e: PointerEvent) {
  if (!(e.currentTarget as HTMLElement).hasPointerCapture(e.pointerId) || reduceMotion()) return
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const beyond = e.clientX - Math.max(r.left, Math.min(r.right, e.clientX))
  stretch.set(Math.sign(beyond) * 14 * (1 - Math.exp(-Math.abs(beyond) / 40)))
}
function endSlide() { stretch.to(0, stretch.value.value ? 0 : 70) }
</script>
<template>
  <button class="trend-capsule" aria-haspopup="dialog" @click="open">趋势详情</button>
  <Transition name="dialog" @enter="enterDialog" @after-leave="finishClose">
    <dialog v-show="visible" ref="dialog" class="trend-sheet" aria-labelledby="sheet-title" :style="{ translate: '0 ' + offset.value.value + 'px' }"
      @cancel.prevent="close" @click.self="close">
      <div class="sheet-body">
        <div class="sheet-grip" aria-hidden="true" @pointerdown="grab" @pointermove="move" @pointerup="release" @pointercancel="release"><i /></div>
        <header><h2 id="sheet-title">趋势详情</h2><button class="sheet-close" aria-label="关闭趋势详情" @click="close">×</button></header>
        <div class="sheet-tabs" role="group" aria-label="统计范围">
          <button :aria-pressed="view === 'daily'" @click="view = 'daily'">逐日数据</button>
          <button :aria-pressed="view === 'period'" @click="view = 'period'">区间汇总</button>
        </div>
        <div class="sheet-stack"><Transition name="sf-layer"><section :key="view" class="sheet-page">
          <template v-if="view === 'daily' && day">
            <label for="trend-day">业务日期 <strong>{{ day.business_date }}</strong></label>
            <input id="trend-day" type="range" min="0" :max="days.length-1" :value="index" :disabled="days.length < 2"
              :aria-valuetext="day.business_date" :style="{ '--stretch': stretch.value.value + 'px' }"
              @input="e => selected = days[Number((e.target as HTMLInputElement).value)].business_date"
              @pointerdown="e => (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)" @pointermove="slide" @lostpointercapture="endSlide" />
            <div class="sheet-gauge"><svg viewBox="0 0 120 70" aria-hidden="true">
              <path d="M10 60 A50 50 0 0 1 110 60" fill="none" stroke="#dce8f3" stroke-width="9" stroke-linecap="round"/>
              <g :transform="'rotate('+needle.value.value+' 60 60)'"><path d="M13 60 L60 57 L60 63 Z" fill="#366695"/></g>
              <circle cx="60" cy="60" r="5" fill="#244c78"/></svg>
              <div>当日实发量占区间比例<strong>{{ (share*100).toFixed(1) }}%</strong></div>
            </div>
          </template>
          <p v-else-if="view === 'period'">{{ days[0]?.business_date }} 至 {{ days[days.length-1]?.business_date }}</p>
          <p v-else>暂无逐日数据</p>
          <dl v-if="metrics"><div><dt>净销售额</dt><dd><ReportNumber :amount="metrics.net_sales_amount" money /></dd></div>
          <div><dt>净采购额</dt><dd><ReportNumber :amount="metrics.net_purchase_amount" money /></dd></div></dl>
        </section></Transition></div>
      </div>
    </dialog>
  </Transition>
</template>
