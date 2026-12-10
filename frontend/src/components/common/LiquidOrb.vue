<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

const props = withDefaults(defineProps<{
  size?: number
  active?: boolean
}>(), {
  size: 160,
  active: false,
})

const canvasRef = ref<HTMLCanvasElement | null>(null)
const hovered = ref(false)
let rafId = 0

onMounted(() => {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  const dim = props.size
  canvas.width = dim * dpr
  canvas.height = dim * dpr
  ctx.scale(dpr, dpr)

  const cx = dim / 2
  const cy = dim / 2
  const r = dim * 0.43

  // Pine-Teal × Jade × Warm Sunlight Amber fluid plasma palette
  const blobs = [
    { angle: 0.4, speed: 0.52, dist: 0.34, rad: 0.64, color: 'rgba(45, 212, 191, 0.92)' },
    { angle: 2.0, speed: -0.46, dist: 0.36, rad: 0.68, color: 'rgba(15, 118, 110, 0.96)' },
    { angle: 3.8, speed: 0.58, dist: 0.32, rad: 0.62, color: 'rgba(224, 145, 50, 0.86)' },
    { angle: 5.1, speed: -0.36, dist: 0.28, rad: 0.54, color: 'rgba(253, 224, 152, 0.78)' },
    { angle: 1.2, speed: 0.68, dist: 0.22, rad: 0.48, color: 'rgba(153, 246, 228, 0.84)' },
  ]

  let t = 0
  let last = performance.now()

  function draw(now: number) {
    if (!ctx) return
    const dt = Math.min((now - last) / 1000, 0.05)
    last = now
    const speedMult = props.active ? 2.25 : hovered.value ? 1.55 : 0.95
    if (!reduceMotion) t += dt * speedMult

    ctx.clearRect(0, 0, dim, dim)

    // Soft ambient outer bloom (breathes gently when active)
    const pulse = props.active ? 1 + Math.sin(t * 2.4) * 0.05 : 1
    const bloom = ctx.createRadialGradient(cx, cy, r * 0.52, cx, cy, dim * 0.5 * pulse)
    bloom.addColorStop(0, props.active ? 'rgba(20, 184, 166, 0.38)' : 'rgba(15, 92, 86, 0.26)')
    bloom.addColorStop(0.58, props.active ? 'rgba(224, 145, 50, 0.2)' : 'rgba(201, 122, 43, 0.12)')
    bloom.addColorStop(1, 'rgba(15, 92, 86, 0)')
    ctx.fillStyle = bloom
    ctx.beginPath()
    ctx.arc(cx, cy, dim * 0.5, 0, Math.PI * 2)
    ctx.fill()

    // Clip to jade crystal sphere
    ctx.save()
    ctx.beginPath()
    ctx.arc(cx, cy, r, 0, Math.PI * 2)
    ctx.clip()

    // Deep pine-jade luminous base
    const base = ctx.createRadialGradient(cx - r * 0.24, cy - r * 0.26, r * 0.08, cx, cy, r * 1.18)
    base.addColorStop(0, '#5eead4')
    base.addColorStop(0.46, '#0f6d65')
    base.addColorStop(1, '#082c2a')
    ctx.fillStyle = base
    ctx.fillRect(0, 0, dim, dim)

    // Swirling jade & warm-amber fluid blobs
    ctx.globalCompositeOperation = 'screen'
    for (const b of blobs) {
      const a = b.angle + t * b.speed
      const bx = cx + Math.cos(a) * r * b.dist + Math.sin(t * 0.85 + b.angle) * r * 0.08
      const by = cy + Math.sin(a * 1.12) * r * b.dist + Math.cos(t * 0.78 + b.angle) * r * 0.08
      const br = r * b.rad
      const g = ctx.createRadialGradient(bx, by, 0, bx, by, br)
      g.addColorStop(0, b.color)
      g.addColorStop(0.55, b.color.replace(/[\d.]+\)$/, '0.34)'))
      g.addColorStop(1, 'rgba(255,255,255,0)')
      ctx.fillStyle = g
      ctx.beginPath()
      ctx.arc(bx, by, br, 0, Math.PI * 2)
      ctx.fill()
    }

    // Inner warm-ivory luminous core refraction
    const coreX = cx - r * 0.14 + Math.sin(t * 0.65) * r * 0.06
    const coreY = cy - r * 0.16 + Math.cos(t * 0.55) * r * 0.06
    const core = ctx.createRadialGradient(coreX, coreY, 0, coreX, coreY, r * 0.56)
    core.addColorStop(0, 'rgba(255, 252, 240, 0.84)')
    core.addColorStop(0.38, 'rgba(204, 251, 241, 0.34)')
    core.addColorStop(1, 'rgba(255, 255, 255, 0)')
    ctx.fillStyle = core
    ctx.beginPath()
    ctx.arc(coreX, coreY, r * 0.56, 0, Math.PI * 2)
    ctx.fill()

    // Top-left crystal dome specular glint
    ctx.globalCompositeOperation = 'source-over'
    ctx.save()
    ctx.translate(cx - r * 0.28, cy - r * 0.34)
    ctx.rotate(-0.55)
    const glint = ctx.createRadialGradient(0, 0, 0, 0, 0, r * 0.42)
    glint.addColorStop(0, 'rgba(255, 255, 255, 0.88)')
    glint.addColorStop(0.5, 'rgba(255, 255, 255, 0.22)')
    glint.addColorStop(1, 'rgba(255, 255, 255, 0)')
    ctx.fillStyle = glint
    ctx.scale(1.35, 0.72)
    ctx.beginPath()
    ctx.arc(0, 0, r * 0.42, 0, Math.PI * 2)
    ctx.fill()
    ctx.restore()

    // Bottom warm-amber caustic bounce light
    const rim = ctx.createRadialGradient(cx + r * 0.24, cy + r * 0.42, 0, cx + r * 0.24, cy + r * 0.42, r * 0.68)
    rim.addColorStop(0, 'rgba(253, 224, 152, 0.52)')
    rim.addColorStop(1, 'rgba(253, 224, 152, 0)')
    ctx.fillStyle = rim
    ctx.beginPath()
    ctx.arc(cx + r * 0.24, cy + r * 0.42, r * 0.68, 0, Math.PI * 2)
    ctx.fill()

    ctx.restore()

    // Crisp Fresnel glass rim stroke
    const strokeGrad = ctx.createLinearGradient(cx - r, cy - r, cx + r, cy + r)
    strokeGrad.addColorStop(0, 'rgba(255, 255, 255, 0.88)')
    strokeGrad.addColorStop(0.45, 'rgba(204, 251, 241, 0.28)')
    strokeGrad.addColorStop(1, 'rgba(253, 224, 152, 0.62)')
    ctx.strokeStyle = strokeGrad
    ctx.lineWidth = 1.6
    ctx.beginPath()
    ctx.arc(cx, cy, r - 0.8, 0, Math.PI * 2)
    ctx.stroke()

    if (!reduceMotion) rafId = requestAnimationFrame(draw)
  }

  rafId = requestAnimationFrame(draw)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
})
</script>

<template>
  <span
    class="liquid-orb"
    :class="{ 'is-active': active }"
    :style="{ width: size + 'px', height: size + 'px' }"
    @mouseenter="hovered = true"
    @mouseleave="hovered = false"
  >
    <canvas ref="canvasRef" :style="{ width: size + 'px', height: size + 'px' }" aria-hidden="true" />
  </span>
</template>

<style scoped>
.liquid-orb {
  position: relative;
  display: inline-grid;
  place-items: center;
  flex: none;
  border-radius: 50%;
  transition: transform 320ms cubic-bezier(.34, 1.56, .64, 1);
}
.liquid-orb:hover { transform: scale(1.05); }
.liquid-orb.is-active { transform: scale(1.06); }
canvas { display: block; border-radius: 50%; }
</style>
