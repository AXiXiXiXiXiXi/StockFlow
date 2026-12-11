<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { formatCount, formatMoney } from '../reporting'
import { useSpring, reduceMotion } from '../spring'

const props = defineProps<{ amount: number | string; money?: boolean }>()
const display = useSpring(Number(props.amount), 300, 35, 0.001)
const el = ref<HTMLElement>()
let bounce: Animation | undefined
watch(() => props.amount, value => {
  display.to(Number(value))
  bounce?.cancel()
  if (!reduceMotion()) bounce = el.value?.animate([
    { transform: 'translateY(0)' }, { transform: 'translateY(-3px) scale(1.025)', offset: .35 },
    { transform: 'translateY(0.6px)', offset: .75 }, { transform: 'none' }
  ], { duration: 400, easing: 'ease-out' })
})
const formatted = computed(() => props.money
  ? formatMoney(display.value.value === Number(props.amount) ? String(props.amount) : display.value.value.toFixed(2))
  : formatCount(Math.round(display.value.value)))
</script>
<template><span ref="el" class="animated-figure">{{ formatted }}</span></template>
