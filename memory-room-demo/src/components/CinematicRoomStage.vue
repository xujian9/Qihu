<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import gsap from 'gsap'
import { INTERACTABLE_METAS, type InteractableId, type PhotoTheme } from '../data/mockFamily'

interface HotspotConfig {
  id: InteractableId
  x: number // % of 16:9 image width
  y: number // % of 16:9 image height
  w: number // % hitbox width
  h: number // % hitbox height
  labelOffsetY: number // % above center
  zoomScale: number
}

const HOTSPOTS: HotspotConfig[] = [
  { id: 'interact_photo_frame', x: 51.8, y: 25.0, w: 8.5, h: 17.5, labelOffsetY: -10.5, zoomScale: 2.35 },
  { id: 'interact_radio', x: 60.0, y: 30.8, w: 9.2, h: 13.5, labelOffsetY: -9.5, zoomScale: 2.35 },
  { id: 'interact_calendar', x: 72.5, y: 30.5, w: 7.8, h: 17.5, labelOffsetY: -11.0, zoomScale: 2.3 },
  { id: 'interact_companion', x: 64.0, y: 53.0, w: 9.6, h: 18.0, labelOffsetY: -11.5, zoomScale: 2.25 },
  { id: 'interact_tea', x: 48.2, y: 62.8, w: 16.5, h: 14.5, labelOffsetY: -9.5, zoomScale: 2.15 },
]

const props = defineProps<{
  activeId: InteractableId | null
  externalHoveredId: InteractableId | null
  photoTheme: PhotoTheme
  hasNewFamilyMessage: boolean
}>()

const emit = defineEmits<{
  hoverChange: [id: InteractableId | null]
  select: [id: InteractableId]
}>()

const viewportRef = ref<HTMLElement | null>(null)
const cameraRigRef = ref<HTMLElement | null>(null)
const particleCanvasRef = ref<HTMLCanvasElement | null>(null)
const hoveredId = ref<InteractableId | null>(null)

const todayDay = new Date().getDate()
const todayMonth = new Date().getMonth() + 1

let animId = 0
let startTime = 0

const activeHovered = () => hoveredId.value ?? props.externalHoveredId

function handleHover(id: InteractableId | null) {
  hoveredId.value = id
  emit('hoverChange', id)
}

function handleMouseMove(e: MouseEvent) {
  if (props.activeId || !viewportRef.value || !cameraRigRef.value) return
  const rect = viewportRef.value.getBoundingClientRect()
  const nx = (e.clientX - rect.left) / rect.width - 0.5
  const ny = (e.clientY - rect.top) / rect.height - 0.5
  gsap.to(cameraRigRef.value, {
    rotateY: nx * 3.2,
    rotateX: -ny * 2.4,
    x: -nx * 10,
    y: -ny * 8,
    duration: 0.7,
    ease: 'power2.out',
    overwrite: 'auto',
  })
}

function resetParallax() {
  if (props.activeId || !cameraRigRef.value) return
  gsap.to(cameraRigRef.value, {
    rotateY: 0,
    rotateX: 0,
    x: 0,
    y: 0,
    duration: 0.8,
    ease: 'power2.out',
    overwrite: 'auto',
  })
}

watch(
  () => props.activeId,
  (id) => {
    if (!cameraRigRef.value) return
    gsap.killTweensOf(cameraRigRef.value)
    if (id) {
      const spot = HOTSPOTS.find((h) => h.id === id)
      if (!spot) return
      const s = spot.zoomScale
      // Translate so the target hotspot smoothly centers into the closeup frame
      const tx = (50 - spot.x) * s
      const ty = (50 - spot.y) * s
      gsap.to(cameraRigRef.value, {
        scale: s,
        xPercent: tx,
        yPercent: ty,
        x: 0,
        y: 0,
        rotateX: 0,
        rotateY: 0,
        duration: 0.8,
        ease: 'power2.inOut',
      })
    } else {
      gsap.to(cameraRigRef.value, {
        scale: 1,
        xPercent: 0,
        yPercent: 0,
        x: 0,
        y: 0,
        rotateX: 0,
        rotateY: 0,
        duration: 0.8,
        ease: 'power2.inOut',
      })
    }
  },
)

interface DustMote {
  x: number
  y: number
  r: number
  phase: number
  speed: number
  alpha: number
}

const dustMotes: DustMote[] = Array.from({ length: 48 }, (_, i) => ({
  x: 0.18 + ((i * 37) % 100) / 100 * 0.44,
  y: 0.2 + ((i * 53) % 100) / 100 * 0.56,
  r: 1.6 + (i % 4) * 1.1,
  phase: i * 0.7,
  speed: 0.35 + (i % 5) * 0.12,
  alpha: 0.25 + (i % 4) * 0.15,
}))

function startParticles() {
  const canvas = particleCanvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  startTime = performance.now()

  const render = (now: number) => {
    animId = requestAnimationFrame(render)
    const t = (now - startTime) / 1000
    const w = canvas.width
    const h = canvas.height
    ctx.clearRect(0, 0, w, h)

    // 1. Soft afternoon sunbeam glow from Chinese window
    ctx.save()
    const beamGrad = ctx.createLinearGradient(w * 0.22, h * 0.28, w * 0.54, h * 0.68)
    beamGrad.addColorStop(0, 'rgba(255, 232, 165, 0.16)')
    beamGrad.addColorStop(0.55, 'rgba(255, 222, 145, 0.06)')
    beamGrad.addColorStop(1, 'rgba(255, 215, 130, 0)')
    ctx.fillStyle = beamGrad
    ctx.beginPath()
    ctx.moveTo(w * 0.2, h * 0.26)
    ctx.lineTo(w * 0.38, h * 0.2)
    ctx.lineTo(w * 0.62, h * 0.66)
    ctx.lineTo(w * 0.3, h * 0.74)
    ctx.closePath()
    ctx.fill()
    ctx.restore()

    // 2. Floating warm golden dust motes in the sunlight
    for (const m of dustMotes) {
      const mx = (m.x + Math.sin(t * m.speed + m.phase) * 0.014) * w
      const my = (m.y + Math.cos(t * m.speed * 0.8 + m.phase) * 0.016) * h
      const pulse = 0.55 + Math.sin(t * 1.8 + m.phase) * 0.45
      const grad = ctx.createRadialGradient(mx, my, 0, mx, my, m.r * 2.8)
      grad.addColorStop(0, `rgba(255, 240, 185, ${m.alpha * pulse})`)
      grad.addColorStop(1, 'rgba(255, 224, 140, 0)')
      ctx.fillStyle = grad
      ctx.beginPath()
      ctx.arc(mx, my, m.r * 2.8, 0, Math.PI * 2)
      ctx.fill()
    }

    // 3. Soft wispy steam rising from the ceramic teacup (49.4%, 58.2%)
    for (let i = 0; i < 6; i++) {
      const cycle = ((t * 0.42 + i / 6) % 1)
      const sx = w * 0.494 + Math.sin(t * 1.5 + i * 1.4) * 9
      const sy = h * 0.588 - cycle * (h * 0.085)
      const sr = 8 + cycle * 18
      const alpha = Math.sin(cycle * Math.PI) * 0.28
      const sGrad = ctx.createRadialGradient(sx, sy, 1, sx, sy, sr)
      sGrad.addColorStop(0, `rgba(255, 252, 245, ${alpha})`)
      sGrad.addColorStop(1, 'rgba(255, 250, 240, 0)')
      ctx.fillStyle = sGrad
      ctx.beginPath()
      ctx.arc(sx, sy, sr, 0, Math.PI * 2)
      ctx.fill()
    }

    // 4. Floating glowing golden music notes above vintage radio (60.0%, 24.5%)
    const noteSymbols = ['♪', '♫', '♪']
    const speedBoost = props.hasNewFamilyMessage ? 1.65 : 0.85
    for (let i = 0; i < 3; i++) {
      const cycle = ((t * 0.36 * speedBoost + i * 0.33) % 1)
      const nx = w * (0.588 + i * 0.016) + Math.sin(t * 2.2 + i * 2.1) * 10
      const ny = h * 0.265 - cycle * (h * (props.hasNewFamilyMessage ? 0.1 : 0.068))
      const alpha = Math.sin(cycle * Math.PI) * (props.hasNewFamilyMessage ? 0.95 : 0.68)
      ctx.save()
      ctx.font = `bold ${props.hasNewFamilyMessage ? 28 : 22}px serif`
      ctx.fillStyle = `rgba(255, 214, 92, ${alpha})`
      ctx.shadowColor = 'rgba(255, 168, 36, 0.9)'
      ctx.shadowBlur = 12
      ctx.fillText(noteSymbols[i], nx, ny)
      ctx.restore()
    }

    // 5. Warm golden breathing aura on photo frame (51.8%, 25.0%)
    const framePulse = 0.22 + Math.sin(t * 2.2) * 0.14
    const fGrad = ctx.createRadialGradient(w * 0.518, h * 0.25, 10, w * 0.518, h * 0.25, w * 0.075)
    fGrad.addColorStop(0, `rgba(255, 218, 120, ${framePulse})`)
    fGrad.addColorStop(1, 'rgba(255, 200, 90, 0)')
    ctx.fillStyle = fGrad
    ctx.beginPath()
    ctx.arc(w * 0.518, h * 0.25, w * 0.075, 0, Math.PI * 2)
    ctx.fill()
  }

  animId = requestAnimationFrame(render)
}

onMounted(() => {
  startParticles()
})

onBeforeUnmount(() => {
  cancelAnimationFrame(animId)
})
</script>

<template>
  <div
    ref="viewportRef"
    class="cinematic-viewport"
    @mousemove="handleMouseMove"
    @mouseleave="resetParallax"
  >
    <div ref="cameraRigRef" class="camera-rig">
      <!-- Aspect-locked 16:9 diorama frame so every % coordinate aligns pixel-perfectly -->
      <div class="diorama-frame">
        <img
          src="/images/room-diorama.jpg"
          alt="温暖的新中式记忆客厅微缩场景"
          class="diorama-img"
          draggable="false"
        />

        <!-- Live spring-trip mini photo overlay inside the 3D frame when family sends a new photo! -->
        <div v-if="photoTheme === 'spring_trip'" class="live-frame-overlay" aria-hidden="true">
          <div class="spring-mini-scene">
            <span class="spring-sun">☀</span>
            <span class="spring-blossom">🌸</span>
            <span class="spring-label">春游新照</span>
          </div>
        </div>

        <!-- Real-time calendar date & gentle sway badge when reminder arrives -->
        <div
          class="live-calendar-chip"
          :class="{ 'is-shaking': hasNewFamilyMessage }"
          aria-hidden="true"
        >
          <span class="cal-month">{{ todayMonth }}月</span>
          <span class="cal-day">{{ todayDay }}</span>
        </div>

        <!-- Real-time particle canvas (sunbeam, golden dust, tea steam, music notes, photo glow) -->
        <canvas ref="particleCanvasRef" width="1280" height="720" class="particle-layer" />

        <!-- Interactive Object Hitboxes & Warm Golden Glow Rings -->
        <template v-if="!activeId">
          <button
            v-for="spot in HOTSPOTS"
            :key="spot.id"
            type="button"
            class="hotspot-zone"
            :class="{
              'is-hovered': activeHovered() === spot.id,
              'is-alert': hasNewFamilyMessage && (spot.id === 'interact_photo_frame' || spot.id === 'interact_radio' || spot.id === 'interact_calendar'),
            }"
            :style="{
              left: `${spot.x}%`,
              top: `${spot.y}%`,
              width: `${spot.w}%`,
              height: `${spot.h}%`,
              '--tag-accent': INTERACTABLE_METAS[spot.id].badgeColor,
            }"
            :aria-label="INTERACTABLE_METAS[spot.id].label"
            @mouseenter="handleHover(spot.id)"
            @mouseleave="handleHover(null)"
            @click="emit('select', spot.id)"
          >
            <span class="hotspot-halo" />
            <span
              class="hotspot-tag"
              :style="{ top: `${50 + spot.labelOffsetY * 4.2}%` }"
            >
              <span class="tag-dot" />
              <span class="tag-text">{{ INTERACTABLE_METAS[spot.id].label }}</span>
              <span
                v-if="hasNewFamilyMessage && (spot.id === 'interact_photo_frame' || spot.id === 'interact_radio' || spot.id === 'interact_calendar')"
                class="tag-new"
              >
                新
              </span>
            </span>
          </button>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cinematic-viewport {
  position: absolute;
  inset: 0;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  perspective: 1400px;
  background: radial-gradient(circle at 46% 42%, #F6DFB8 0%, #EED1A2 58%, #E2BE89 100%);
}

.camera-rig {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  transform-style: preserve-3d;
  will-change: transform;
}

.diorama-frame {
  position: relative;
  width: min(100vw, calc(100vh * 16 / 9));
  height: min(100vh, calc(100vw * 9 / 16));
  aspect-ratio: 16 / 9;
}

.diorama-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  pointer-events: none;
  filter: contrast(1.02) saturate(1.05);
}

.particle-layer {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.live-frame-overlay {
  position: absolute;
  left: 49.3%;
  top: 19.6%;
  width: 4.9%;
  height: 11.1%;
  transform: skewY(10deg) rotate(-1.5deg);
  border-radius: 3px;
  overflow: hidden;
  pointer-events: none;
  box-shadow: 0 0 18px rgba(255, 210, 92, 0.85);
  animation: fadeInPhoto 0.6s ease;
}

.spring-mini-scene {
  width: 100%;
  height: 100%;
  background: linear-gradient(180deg, #D2EEFF 0%, #E8F6D0 60%, #A2D287 100%);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
}

.spring-sun {
  font-size: 10px;
  color: #F5A623;
  line-height: 1;
}

.spring-blossom {
  font-size: 14px;
  line-height: 1;
}

.spring-label {
  font-size: 8px;
  font-weight: 800;
  color: #5C3A18;
  background: rgba(255, 252, 240, 0.85);
  padding: 1px 4px;
  border-radius: 4px;
}

.live-calendar-chip {
  position: absolute;
  left: 70.3%;
  top: 24.4%;
  width: 4.2%;
  height: 11.2%;
  transform: skewY(14deg);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  background: linear-gradient(180deg, #C83C2B 0%, #C83C2B 32%, #FFFDF8 32%, #FFFDF8 100%);
  border-radius: 3px;
  box-shadow: 0 2px 6px rgba(80, 42, 16, 0.22);
  pointer-events: none;
  transform-origin: top center;
}

.live-calendar-chip.is-shaking {
  box-shadow: 0 0 14px rgba(255, 196, 66, 0.9);
  animation: calSway 1.2s ease-in-out infinite;
}

.cal-month {
  font-size: clamp(7px, 0.72vw, 11px);
  font-weight: 800;
  color: #FFF8E8;
  line-height: 1.2;
}

.cal-day {
  font-size: clamp(13px, 1.55vw, 24px);
  font-weight: 900;
  color: #C83C2B;
  line-height: 1.15;
}

@keyframes calSway {
  0%, 100% {
    transform: skewY(14deg) rotate(-3deg);
  }
  50% {
    transform: skewY(14deg) rotate(4deg);
  }
}

@keyframes fadeInPhoto {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

.hotspot-zone {
  position: absolute;
  transform: translate(-50%, -50%);
  background: transparent;
  border: none;
  padding: 0;
  cursor: pointer;
  z-index: 8;
}

.hotspot-halo {
  position: absolute;
  inset: -4px;
  border-radius: 24px;
  border: 3px solid transparent;
  box-shadow: 0 0 0 0 rgba(255, 214, 92, 0);
  transition: all 0.25s ease;
  pointer-events: none;
}

.hotspot-zone.is-hovered .hotspot-halo,
.hotspot-zone:hover .hotspot-halo {
  border-color: rgba(255, 224, 128, 0.95);
  background: radial-gradient(circle, rgba(255, 226, 140, 0.18) 0%, rgba(255, 210, 92, 0.04) 70%);
  box-shadow: 0 0 24px rgba(255, 198, 66, 0.72), inset 0 0 16px rgba(255, 224, 130, 0.35);
}

.hotspot-tag {
  position: absolute;
  left: 50%;
  transform: translate(-50%, -100%);
  display: inline-flex;
  align-items: center;
  gap: 0;
  min-height: 30px;
  padding: 6px;
  border-radius: 999px;
  border: 2.5px solid rgba(255, 248, 228, 0.95);
  background: rgba(255, 250, 238, 0.88);
  color: #422610;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0.6px;
  white-space: nowrap;
  backdrop-filter: blur(8px);
  box-shadow: 0 0 0 5px rgba(255, 206, 92, 0.32), 0 6px 16px rgba(74, 44, 16, 0.22);
  transition: all 0.24s cubic-bezier(0.22, 1, 0.36, 1);
  pointer-events: none;
}

.hotspot-tag .tag-text {
  max-width: 0;
  opacity: 0;
  overflow: hidden;
  transition: max-width 0.24s ease, opacity 0.18s ease;
}

.hotspot-zone:hover .hotspot-tag,
.hotspot-zone.is-hovered .hotspot-tag,
.hotspot-zone.is-alert .hotspot-tag {
  gap: 10px;
  min-height: 54px;
  padding: 7px 20px;
  transform: translate(-50%, -115%) scale(1.04);
  background: var(--tag-accent, #D9822B);
  color: #FFFDF8;
  border-color: #FFE49E;
  box-shadow: 0 0 0 6px rgba(255, 210, 92, 0.5), 0 14px 28px rgba(58, 32, 10, 0.32);
}

.hotspot-zone:hover .hotspot-tag .tag-text,
.hotspot-zone.is-hovered .hotspot-tag .tag-text,
.hotspot-zone.is-alert .hotspot-tag .tag-text {
  max-width: 240px;
  opacity: 1;
}

.tag-dot {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #E89624;
  flex-shrink: 0;
  box-shadow: 0 0 8px rgba(232, 150, 36, 0.75);
}

.hotspot-zone:hover .tag-dot,
.hotspot-zone.is-hovered .tag-dot,
.hotspot-zone.is-alert .tag-dot {
  background: #FFE58F;
}

.tag-new {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 1px 9px;
  border-radius: 10px;
  background: #FFAE00;
  color: #3A220A;
  font-size: 19px;
  font-weight: 800;
}
</style>
