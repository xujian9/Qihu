<script setup lang="ts">
import { ref } from 'vue'
import { ClipboardList, Download, Home, RotateCcw, Sparkles } from 'lucide-vue-next'
import { useGameStore } from '../stores/gameStore'
import RehabRadarDrawer from '../components/RehabRadarDrawer.vue'

const emit = defineEmits<{
  replay: []
  home: []
}>()

const store = useGameStore()
const drawerOpen = ref(false)
const savedTip = ref(false)

/**
 * 离屏 Canvas 生成可保存的「今日活力花笺」PNG 图片
 */
function downloadFlowerCard() {
  const report = store.lastReport
  if (!report) return
  const canvas = document.createElement('canvas')
  canvas.width = 960
  canvas.height = 600
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  // 暖宣纸渐变底
  const bg = ctx.createLinearGradient(0, 0, 960, 600)
  bg.addColorStop(0, '#fdf8ed')
  bg.addColorStop(1, '#f3e2c4')
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, 960, 600)

  // 复古双线金框
  ctx.strokeStyle = '#d9822b'
  ctx.lineWidth = 6
  ctx.strokeRect(28, 28, 904, 544)
  ctx.strokeStyle = 'rgba(217, 130, 43, 0.35)'
  ctx.lineWidth = 2
  ctx.strokeRect(42, 42, 876, 516)

  // 印章与标题
  ctx.fillStyle = '#9f2d28'
  ctx.fillRect(74, 72, 64, 64)
  ctx.fillStyle = '#fff8eb'
  ctx.font = 'bold 38px serif'
  ctx.textAlign = 'center'
  ctx.fillText('栖', 106, 118)

  ctx.textAlign = 'left'
  ctx.fillStyle = '#342012'
  ctx.font = 'bold 42px serif'
  ctx.fillText('今日活力花笺', 162, 118)

  ctx.fillStyle = '#8b6a4d'
  ctx.font = '24px sans-serif'
  ctx.fillText(`曲目：《${report.songTitle}》 · ${report.finishedAt}`, 74, 185)

  // 五朵盛开金花绘制
  for (let i = 0; i < 5; i++) {
    const cx = 148 + i * 165
    const cy = 290
    ctx.save()
    ctx.translate(cx, cy)
    for (let p = 0; p < 5; p++) {
      ctx.rotate((Math.PI * 2) / 5)
      ctx.beginPath()
      ctx.ellipse(0, -26, 16, 24, 0, 0, Math.PI * 2)
      ctx.fillStyle = '#fff2cc'
      ctx.fill()
      ctx.strokeStyle = '#d9822b'
      ctx.lineWidth = 2.5
      ctx.stroke()
    }
    ctx.beginPath()
    ctx.arc(0, 0, 14, 0, Math.PI * 2)
    ctx.fillStyle = '#e07a22'
    ctx.fill()
    ctx.restore()
  }

  ctx.fillStyle = '#342012'
  ctx.font = 'bold 32px serif'
  ctx.fillText(`今天跟着老歌完成了全部 ${report.completedSteps} 节手指操，双手越来越灵活！`, 74, 425)

  ctx.fillStyle = '#684930'
  ctx.font = '24px sans-serif'
  ctx.fillText(`活动时长 ${report.totalDurationSec} 秒 · 动作稳定度 ${report.avgStabilityScore} 分 · 双手协同 ${report.avgSymmetryScore}%`, 74, 480)

  ctx.fillStyle = '#9f2d28'
  ctx.font = '22px serif'
  ctx.fillText('栖护 · 居家智能照护系统 敬赠', 74, 535)

  const url = canvas.toDataURL('image/png')
  const a = document.createElement('a')
  a.href = url
  a.download = `栖护-今日活力花笺-${report.songTitle}.png`
  a.click()

  savedTip.value = true
  window.setTimeout(() => {
    savedTip.value = false
  }, 2600)
}
</script>

<template>
  <div class="summary-overlay">
    <div class="bouquet-card warm-glass">
      <div class="bouquet-flowers" aria-hidden="true">
        <svg v-for="i in 5" :key="i" viewBox="0 0 64 64" class="bouquet-svg" :style="{ animationDelay: `${i * 90}ms` }">
          <g transform="translate(32,32)">
            <ellipse v-for="p in 5" :key="p" cx="0" cy="-15" rx="9" ry="14" :transform="`rotate(${(p - 1) * 72})`" fill="#fff2cc" stroke="#e5902c" stroke-width="1.6" />
            <circle cx="0" cy="0" r="8" fill="#e07420" />
          </g>
        </svg>
      </div>

      <span class="summary-kicker"><Sparkles :size="20" /> 记忆花束已全部绽放</span>
      <h1>做得太棒啦！</h1>
      <p class="summary-desc">
        您跟着《{{ store.lastReport?.songTitle || store.currentSong.title }}》完成了全部
        {{ store.lastReport?.completedSteps || store.totalSteps }} 节手指操，手心暖烘烘的，精神真好！
      </p>

      <div class="summary-actions">
        <button type="button" class="elder-btn elder-btn-primary" @click="downloadFlowerCard">
          <Download :size="24" />
          <span>{{ savedTip ? '花笺已保存！' : '保存今日活力花笺' }}</span>
        </button>
        <button type="button" class="elder-btn elder-btn-warm" @click="emit('replay')">
          <RotateCcw :size="22" />
          <span>再练一遍</span>
        </button>
        <button type="button" class="elder-btn elder-btn-warm" @click="emit('home')">
          <Home :size="22" />
          <span>换首老歌</span>
        </button>
      </div>
    </div>

    <!-- 家属/评委静默康复评估报告入口 -->
    <button
      v-if="store.lastReport"
      type="button"
      class="report-trigger"
      @click="drawerOpen = true"
    >
      <ClipboardList :size="20" />
      <span>查看本次康复评估报告（家属 / 评委）</span>
    </button>

    <RehabRadarDrawer
      v-if="drawerOpen && store.lastReport"
      :report="store.lastReport"
      @close="drawerOpen = false"
    />
  </div>
</template>

<style scoped>
.summary-overlay {
  position: relative;
  z-index: 10;
  width: 100%;
  height: 100%;
  display: grid;
  place-items: center;
  padding: 28px;
}

.bouquet-card {
  width: min(860px, 94vw);
  padding: 40px 44px;
  border-radius: 34px;
  border: 3px solid var(--border-gold);
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
}

.bouquet-flowers {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 14px;
}

.bouquet-svg {
  width: 72px;
  height: 72px;
  filter: drop-shadow(0 6px 14px rgba(217, 130, 43, 0.38));
  animation: flower-pop 650ms var(--ease-spring) both;
}

.summary-kicker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 18px;
  border-radius: 999px;
  background: var(--gold-soft);
  color: var(--ink-primary);
  font-size: 20px;
  font-weight: 700;
}

.bouquet-card h1 {
  font-family: var(--font-display);
  font-size: 52px;
  color: var(--ink-primary);
  line-height: 1.15;
}

.summary-desc {
  font-size: 26px;
  color: var(--ink-secondary);
  max-width: 660px;
  line-height: 1.55;
}

.summary-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 16px;
  margin-top: 12px;
}

.report-trigger {
  position: fixed;
  right: 26px;
  bottom: 24px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 52px;
  padding: 0 20px;
  border-radius: 999px;
  background: rgba(36, 22, 14, 0.78);
  border: 1.5px solid rgba(244, 182, 73, 0.45);
  color: #fdecc8;
  font-size: 17px;
  font-weight: 600;
  backdrop-filter: blur(12px);
  transition: background 180ms ease, transform 180ms ease;
}

.report-trigger:hover {
  background: rgba(58, 35, 22, 0.92);
  transform: translateY(-2px);
}

@keyframes flower-pop {
  0% {
    opacity: 0;
    transform: scale(0.3) translateY(20px) rotate(-25deg);
  }
  100% {
    opacity: 1;
    transform: scale(1) translateY(0) rotate(0deg);
  }
}
</style>
