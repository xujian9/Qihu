<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useUi } from '../../stores/ui'

const props = defineProps<{ points: number[] }>()
const ui = useUi()
const canvas = ref<HTMLCanvasElement>()
let observer: ResizeObserver | undefined
let drawFrame = 0

function scheduleDraw() {
  if (drawFrame) return
  drawFrame = requestAnimationFrame(() => {
    drawFrame = 0
    draw()
  })
}

function draw() {
  const element = canvas.value
  const context = element?.getContext('2d')
  if (!element || !context) return
  const width = element.clientWidth
  const height = element.clientHeight
  const scale = devicePixelRatio || 1
  element.width = width * scale
  element.height = height * scale
  if (props.points.length < 2 || !width || !height) return

  context.setTransform(scale, 0, 0, scale, 0, 0)
  const styles = getComputedStyle(element)
  const ceiling = Math.max(...props.points, 1)
  const floor = Math.min(...props.points)
  const coordinates = props.points.map((point, index) => ({
    x: 3 + (width - 6) * index / (props.points.length - 1),
    y: height - 8 - ((point - floor) / Math.max(ceiling - floor, 1)) * (height - 16),
  }))
  function path() {
    context!.beginPath()
    const [start, ...rest] = coordinates
    context!.moveTo(start.x, start.y)
    rest.forEach((point) => context!.lineTo(point.x, point.y))
  }

  const fill = context.createLinearGradient(0, 0, 0, height)
  fill.addColorStop(0, styles.getPropertyValue('--chart-fill').trim())
  fill.addColorStop(1, 'transparent')
  path()
  context.lineTo(coordinates.at(-1)!.x, height)
  context.lineTo(coordinates[0].x, height)
  context.closePath()
  context.fillStyle = fill
  context.fill()

  path()
  context.lineJoin = 'round'
  context.lineCap = 'round'
  context.strokeStyle = styles.getPropertyValue('--chart-primary').trim()
  context.lineWidth = 1.9
  context.stroke()
}

onMounted(() => {
  if (!canvas.value) return
  observer = new ResizeObserver(scheduleDraw)
  observer.observe(canvas.value)
  draw()
})
watch(() => [props.points, ui.dark], scheduleDraw)
onBeforeUnmount(() => {
  if (drawFrame) cancelAnimationFrame(drawFrame)
  observer?.disconnect()
})
</script>

<template><canvas ref="canvas" class="metric-sparkline" aria-hidden="true"></canvas></template>
