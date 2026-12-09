<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{ value: number }>()
const display = ref(props.value)
const format = new Intl.NumberFormat('zh-CN')
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)')
let frame = 0

function animate(value: number, from = display.value) {
  cancelAnimationFrame(frame)
  if (reduceMotion.matches || from === value) {
    display.value = value
    return
  }
  const start = performance.now()
  function tick(now: number) {
    const progress = Math.min((now - start) / 360, 1)
    display.value = Math.round(from + (value - from) * (1 - Math.pow(1 - progress, 3)))
    if (progress < 1) frame = requestAnimationFrame(tick)
  }
  display.value = from
  frame = requestAnimationFrame(tick)
}

function onPreferenceChange() {
  if (reduceMotion.matches) animate(props.value)
}

watch(() => props.value, (value) => animate(value))
onMounted(() => {
  reduceMotion.addEventListener('change', onPreferenceChange)
  animate(props.value, 0)
})
onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  reduceMotion.removeEventListener('change', onPreferenceChange)
})
</script>

<template><span class="animated-number"><span class="sr-only">{{ format.format(value) }}</span><span aria-hidden="true">{{ format.format(display) }}</span></span></template>
