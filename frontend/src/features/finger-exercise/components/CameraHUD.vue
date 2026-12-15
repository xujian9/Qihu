<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Camera, Sparkles } from 'lucide-vue-next'
import { GESTURE_CATALOG } from '../data/catalog'
import { HAND_CONNECTIONS } from '../engine/vision/HandTracker'
import type { VisionFrameState } from '../types/game'

const props = withDefaults(
  defineProps<{
    frame: VisionFrameState | null
    statusText: string
    compact?: boolean
    attachVideo: (el: HTMLVideoElement) => void
  }>(),
  { compact: false },
)

const videoRef = ref<HTMLVideoElement | null>(null)
const canvasRef = ref<HTMLCanvasElement | null>(null)

onMounted(() => {
  if (videoRef.value) {
    props.attachVideo(videoRef.value)
  }
})

watch(
  () => props.frame,
  (frame) => {
    drawOverlay(frame)
  },
)

function drawOverlay(frame: VisionFrameState | null) {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const w = canvas.width
  const h = canvas.height
  ctx.clearRect(0, 0, w, h)

  if (!frame) return

  // 无摄像头演示模式绘制温暖复古暗底，方便清晰看到暖金骨架
  if (frame.isSimulated) {
    const bg = ctx.createRadialGradient(w / 2, h / 2, 16, w / 2, h / 2, w * 0.72)
    bg.addColorStop(0, 'rgba(66, 39, 22, 0.92)')
    bg.addColorStop(1, 'rgba(30, 17, 10, 0.96)')
    ctx.fillStyle = bg
    ctx.fillRect(0, 0, w, h)
  }

  // 绘制双手暖金色发光骨架与指尖光晕
  const tipIndices = new Set([4, 8, 12, 16, 20])
  for (const hand of frame.hands) {
    const pts = hand.landmarks.map((p) => ({
      x: (1 - p.x) * w, // 镜像翻转，与用户直觉一致
      y: p.y * h,
    }))

    ctx.save()
    ctx.lineCap = 'round'
    ctx.lineJoin = 'round'
    ctx.strokeStyle = frame.matchedTarget ? '#4ade80' : '#f7c45f'
    ctx.lineWidth = props.compact ? 3.2 : 4.2
    ctx.shadowColor = frame.matchedTarget ? 'rgba(74, 222, 128, 0.85)' : 'rgba(244, 182, 73, 0.85)'
    ctx.shadowBlur = 12

    for (const [a, b] of HAND_CONNECTIONS) {
      const pa = pts[a]
      const pb = pts[b]
      if (!pa || !pb) continue
      ctx.beginPath()
      ctx.moveTo(pa.x, pa.y)
      ctx.lineTo(pb.x, pb.y)
      ctx.stroke()
    }

    // 关键节点与指尖光晕
    pts.forEach((pt, idx) => {
      const isTip = tipIndices.has(idx)
      ctx.beginPath()
      ctx.arc(pt.x, pt.y, isTip ? 6 : 3.5, 0, Math.PI * 2)
      ctx.fillStyle = isTip ? '#fff8df' : '#f4b649'
      ctx.fill()
    })
    ctx.restore()

    // 识别到目标手势时，在手心绘制 0% -> 100% 翠绿/暖金充能圆环
    if (frame.chargeProgress > 0.02 && pts[9]) {
      const cx = pts[9].x
      const cy = pts[9].y
      const r = props.compact ? 30 : 42

      ctx.save()
      ctx.beginPath()
      ctx.arc(cx, cy, r, 0, Math.PI * 2)
      ctx.strokeStyle = 'rgba(255, 248, 224, 0.28)'
      ctx.lineWidth = 6
      ctx.stroke()

      ctx.beginPath()
      ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frame.chargeProgress)
      ctx.strokeStyle = frame.chargeProgress > 0.72 ? '#4ade80' : '#f5b942'
      ctx.lineWidth = 7
      ctx.lineCap = 'round'
      ctx.shadowColor = 'rgba(74, 222, 128, 0.8)'
      ctx.shadowBlur = 14
      ctx.stroke()
      ctx.restore()
    }
  }
}

onBeforeUnmount(() => {
  const canvas = canvasRef.value
  if (canvas) {
    canvas.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height)
  }
})
</script>

<template>
  <div class="camera-hud" :class="{ 'is-compact': compact, 'is-matched': frame?.matchedTarget }">
    <div class="hud-viewport">
      <video ref="videoRef" class="hud-video" playsinline muted />
      <canvas ref="canvasRef" class="hud-canvas" :width="480" :height="320" />
      <div class="hud-top-badge">
        <Camera :size="16" />
        <span>{{ frame?.isSimulated ? '演示骨架模式' : statusText }}</span>
      </div>
      <div v-if="frame && frame.chargeProgress > 0.02" class="hud-charge-pill">
        <Sparkles :size="16" />
        <span>保持住 {{ Math.round(frame.chargeProgress * 100) }}%</span>
      </div>
      <div v-else-if="frame?.detectedGesture" class="hud-detect-pill">
        已识别：{{ GESTURE_CATALOG[frame.detectedGesture].name }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.camera-hud {
  width: 288px;
  border-radius: 20px;
  padding: 5px;
  background: rgba(24, 13, 9, 0.68);
  border: 1px solid var(--border-gold);
  backdrop-filter: blur(18px);
  box-shadow: 0 14px 32px rgba(10, 4, 2, 0.42), inset 0 1px 0 rgba(255, 240, 210, 0.14);
  transition: border-color 240ms ease, box-shadow 240ms ease;
}

.camera-hud.is-compact {
  width: 100%;
  max-width: 100%;
}

.camera-hud.is-matched {
  border-color: rgba(74, 222, 128, 0.85);
  box-shadow: 0 0 24px rgba(74, 222, 128, 0.32);
}

.hud-viewport {
  position: relative;
  width: 100%;
  aspect-ratio: 3 / 2;
  border-radius: 15px;
  overflow: hidden;
  background: #1a100a;
}

.hud-video,
.hud-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.hud-video {
  transform: scaleX(-1);
}

.hud-top-badge {
  position: absolute;
  top: 8px;
  left: 8px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(20, 11, 7, 0.68);
  border: 1px solid rgba(255, 224, 168, 0.16);
  color: #fdecc8;
  font-size: 12px;
  font-weight: 600;
  backdrop-filter: blur(10px);
}

.hud-charge-pill,
.hud-detect-pill {
  position: absolute;
  left: 50%;
  bottom: 8px;
  transform: translateX(-50%);
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}

.hud-charge-pill {
  background: rgba(34, 139, 87, 0.92);
  color: #fffdf8;
  box-shadow: 0 4px 16px rgba(46, 139, 87, 0.45);
}

.hud-detect-pill {
  background: rgba(244, 182, 73, 0.92);
  color: #2f1b0d;
}
</style>
