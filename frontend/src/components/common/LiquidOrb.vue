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
  const r = dim * 0.44

  const blobs = [
    { angle: 0.4, speed: 0.55, dist: 0.34, rad: 0.62, color: 'rgba(56, 189, 248, 0.92)' },
    { angle: 2.1, speed: -0.48, dist: 0.36, rad: 0.68, color: 'rgba(59, 91, 255, 0.95)' },
    { angle: 3.9, speed: 0.62, dist: 0.32, rad: 0.64, color: 'rgba(139, 92, 246, 0.92)' },
    { angle: 5.2, speed: -0.38, dist: 0.28, rad: 0.54, color: 'rgba(232, 121, 249, 0.72)' },
    { angle: 1.3, speed: 0.72, dist: 0.22, rad: 0.46, color: 'rgba(186, 230, 253, 0.85)' },
  ]

  let t = 0
  let last = performance.now()

  function draw(now: number) {
    if (!ctx) return
    const dt = Math.min((now - last) / 1000, 0.05)
    last = now
    const speedMult = props.active ? 2.1 : hovered.value ? 1.55 : 1
    if (!reduceMotion) t += dt * speedMult

    ctx.clearRect(0, 0, dim, dim)

    // Soft ambient outer bloom
    const bloom = ctx.createRadialGradient(cx, cy, r * 0.55, cx, cy, dim * 0.5)
    bloom.addColorStop(0, 'rgba(79, 108, 255, 0.32)')
    bloom.addColorStop(0.55, 'rgba(139, 92, 246, 0.14)')
    bloom.addColorStop(1, 'rgba(139, 92, 246, 0)')
    ctx.fillStyle = bloom
    ctx.beginPath()
    ctx.arc(cx, cy, dim * 0.5, 0, Math.PI * 2)
    ctx.fill()

    // Clip to crystal sphere
    ctx.save()
    ctx.beginPath()
    ctx.arc(cx, cy, r, 0, Math.PI * 2)
    ctx.clip()

    // Deep luminous sapphire base
    const base = ctx.createRadialGradient(cx - r * 0.25, cy - r * 0.25, r * 0.08, cx, cy, r * 1.15)
    base.addColorStop(0, '#60a5fa')
    base.addColorStop(0.45, '#3b5bff')
    base.addColorStop(1, '#1e1b4b')
    ctx.fillStyle = base
    ctx.fillRect(0, 0, dim, dim)

    // Swirling fluid plasma blobs
    ctx.globalCompositeOperation = 'screen'
    for (const b of blobs) {
      const a = b.angle + t * b.speed
      const bx = cx + Math.cos(a) * r * b.dist + Math.sin(t * 0.9 + b.angle) * r * 0.08
      const by = cy + Math.sin(a * 1.15) * r * b.dist + Math.cos(t * 0.8 + b.angle) * r * 0.08
      const br = r * b.rad
      const g = ctx.createRadialGradient(bx, by, 0, bx, by, br)
      g.addColorStop(0, b.color)
      g.addColorStop(0.55, b.color.replace(/[\d.]+\)$/, '0.35)'))
      g.addColorStop(1, 'rgba(255,255,255,0)')
      ctx.fillStyle = g
      ctx.beginPath()
      ctx.arc(bx, by, br, 0, Math.PI * 2)
      ctx.fill()
    }

    // Inner bright core refraction
    const coreX = cx - r * 0.14 + Math.sin(t * 0.7) * r * 0.06
    const coreY = cy - r * 0.16 + Math.cos(t * 0.6) * r * 0.06
    const core = ctx.createRadialGradient(coreX, coreY, 0, coreX, coreY, r * 0.58)
    core.addColorStop(0, 'rgba(255, 255, 255, 0.78)')
    core.addColorStop(0.35, 'rgba(224, 242, 254, 0.34)')
    core.addColorStop(1, 'rgba(255, 255, 255, 0)')
    ctx.fillStyle = core
    ctx.beginPath()
    ctx.arc(coreX, coreY, r * 0.58, 0, Math.PI * 2)
    ctx.fill()

    // Top-left crystal dome specular glint
    ctx.globalCompositeOperation = 'source-over'
    ctx.save()
    ctx.translate(cx - r * 0.28, cy - r * 0.34)
    ctx.rotate(-0.55)
    const glint = ctx.createRadialGradient(0, 0, 0, 0, 0, r * 0.42)
    glint.addColorStop(0, 'rgba(255, 255, 255, 0.85)')
    glint.addColorStop(0.5, 'rgba(255, 255, 255, 0.22)')
    glint.addColorStop(1, 'rgba(255, 255, 255, 0)')
    ctx.fillStyle = glint
    ctx.scale(1.35, 0.72)
    ctx.beginPath()
    ctx.arc(0, 0, r * 0.42, 0, Math.PI * 2)
    ctx.fill()
    ctx.restore()

    // Bottom rim caustic bounce light
    const rim = ctx.createRadialGradient(cx + r * 0.22, cy + r * 0.42, 0, cx + r * 0.22, cy + r * 0.42, r * 0.65)
    rim.addColorStop(0, 'rgba(165, 243, 252, 0.42)')
    rim.addColorStop(1, 'rgba(165, 243, 252, 0)')
    ctx.fillStyle = rim
    ctx.beginPath()
    ctx.arc(cx + r * 0.22, cy + r * 0.42, r * 0.65, 0, Math.PI * 2)
    ctx.fill()

    ctx.restore()

    // Crisp Fresnel glass rim stroke
    const strokeGrad = ctx.createLinearGradient(cx - r, cy - r, cx + r, cy + r)
    strokeGrad.addColorStop(0, 'rgba(255, 255, 255, 0.85)')
    strokeGrad.addColorStop(0.45, 'rgba(255, 255, 255, 0.2)')
    strokeGrad.addColorStop(1, 'rgba(186, 230, 253, 0.55)')
    ctx.strokeStyle = strokeGrad
    ctx.lineWidth = 1.5
    ctx.beginPath()
    ctx.arc(cx, cy, r - 0.75, 0, Math.PI * 2)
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
  <span class="liquid-orb" :style="{ width: size + 'px', height: size + 'px' }" @mouseenter="hovered = true" @mouseleave="hovered = false">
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
canvas { display: block; border-radius: 50%; }
</style>
