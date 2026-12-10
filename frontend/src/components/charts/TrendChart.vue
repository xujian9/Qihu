<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { graphic, init, use, type EChartsType } from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { useUi } from '../../stores/ui'

use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])
const props = defineProps<{ labels: string[]; series: { name: string; values: number[]; color?: string }[]; unit?: string }>()
const ui = useUi()
const host = ref<HTMLElement>()
let chart: EChartsType | undefined
let observer: ResizeObserver | undefined
let resizeFrame = 0

function scheduleResize() {
  if (resizeFrame) return
  resizeFrame = requestAnimationFrame(() => {
    resizeFrame = 0
    chart?.resize()
  })
}

function update() {
  if (!host.value || !chart) return
  const styles = getComputedStyle(host.value)
  const css = (name: string) => styles.getPropertyValue(name).trim()
  const colors = [css('--chart-primary'), css('--chart-secondary')]
  const axis = css('--muted')
  chart?.setOption({
    animation: !matchMedia('(prefers-reduced-motion: reduce)').matches,
    animationDuration: 360,
    animationEasing: 'cubicOut',
    animationDurationUpdate: 220,
    grid: { left: 36, right: 16, top: 18, bottom: 30, containLabel: true },
    tooltip: {
      trigger: 'axis',
      confine: true,
      backgroundColor: css('--surface-high'),
      borderColor: css('--line-strong'),
      borderWidth: 1,
      padding: [10, 14],
      extraCssText: 'border-radius: 14px; box-shadow: 0 12px 32px rgba(0,0,0,0.12);',
      textStyle: { color: css('--ink'), fontSize: 12.5, fontFamily: css('--font') },
      axisPointer: { lineStyle: { color: css('--line-strong'), type: 'dashed', width: 1.5 } },
      valueFormatter: (value: unknown) => String(value ?? '') + (props.unit || ''),
    },
    xAxis: { type: 'category', boundaryGap: false, data: props.labels, axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: axis, margin: 14, fontSize: 11.5, hideOverlap: true } },
    yAxis: { type: 'value', splitNumber: 4, axisLabel: { color: axis, fontSize: 11.5 }, splitLine: { lineStyle: { color: css('--line'), type: 'dashed' } } },
    series: props.series.map((item, index) => ({
      type: 'line',
      name: item.name,
      data: item.values,
      color: item.color || colors[index % colors.length],
      smooth: 0.36,
      symbol: 'circle',
      symbolSize: index === 0 ? 7 : 5,
      showSymbol: index === 0 && props.labels.length <= 7,
      itemStyle: { borderColor: css('--surface'), borderWidth: 2 },
      emphasis: { scale: 1.35 },
      lineStyle: { width: index ? 1.85 : 2.6, cap: 'round' },
      areaStyle: index ? undefined : {
        color: new graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: css('--chart-fill') },
          { offset: 1, color: css('--chart-fill-end') || 'rgba(15, 92, 86, 0)' },
        ]),
      },
    })),
  }, { notMerge: true })
}

onMounted(() => {
  if (!host.value) return
  chart = init(host.value)
  observer = new ResizeObserver(scheduleResize)
  observer.observe(host.value)
  update()
})
watch(() => [props.labels, props.series, ui.dark], update)
onBeforeUnmount(() => {
  if (resizeFrame) cancelAnimationFrame(resizeFrame)
  observer?.disconnect()
  chart?.dispose()
})
</script>

<template><div ref="host" class="trend-chart" role="img" :aria-label="series.map((item) => item.name + ' ' + item.values.join('、')).join('；')"></div></template>
