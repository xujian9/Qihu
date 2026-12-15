<script setup lang="ts">
import { computed } from 'vue'
import { Activity, HeartHandshake, ShieldCheck, X } from 'lucide-vue-next'
import type { SessionSummaryReport } from '../types/game'

const props = defineProps<{
  report: SessionSummaryReport
}>()

const emit = defineEmits<{ close: [] }>()

const radarAxes = computed(() => {
  const speedScore = Math.max(55, Math.min(99, Math.round(105 - props.report.avgReactionLatencySec * 5.2)))
  const completionScore = Math.round((props.report.completedSteps / Math.max(1, props.report.totalSteps)) * 100)
  return [
    { label: '反应灵敏度', value: speedScore },
    { label: '保持稳定性', value: props.report.avgStabilityScore },
    { label: '双手对称度', value: props.report.avgSymmetryScore },
    { label: '精细抓捏力', value: props.report.fineMotorScore },
    { label: '节奏协同度', value: Math.round((props.report.coordinationScore + completionScore) / 2) },
  ]
})

const radarPolygonPoints = computed(() => {
  const cx = 140
  const cy = 132
  const maxR = 86
  return radarAxes.value
    .map((axis, idx) => {
      const angle = -Math.PI / 2 + (idx * Math.PI * 2) / radarAxes.value.length
      const r = (axis.value / 100) * maxR
      return `${(cx + Math.cos(angle) * r).toFixed(1)},${(cy + Math.sin(angle) * r).toFixed(1)}`
    })
    .join(' ')
})

const radarLabelCoords = computed(() => {
  const cx = 140
  const cy = 132
  const labelR = 110
  return radarAxes.value.map((axis, idx) => {
    const angle = -Math.PI / 2 + (idx * Math.PI * 2) / radarAxes.value.length
    return {
      ...axis,
      x: cx + Math.cos(angle) * labelR,
      y: cy + Math.sin(angle) * labelR,
    }
  })
})

const maxLatency = computed(() =>
  Math.max(4, ...props.report.records.map((r) => r.reactionLatencySec)),
)
</script>

<template>
  <div class="drawer-backdrop" @click.self="emit('close')">
    <aside class="drawer-panel" role="dialog" aria-label="本次康复评估报告">
      <header class="drawer-head">
        <div>
          <span class="drawer-kicker"><ShieldCheck :size="16" /> 栖护家庭照护 · 静默康复评估</span>
          <h2>《{{ report.songTitle }}》手部认知训练报告</h2>
          <p class="drawer-sub">完成时间：{{ report.finishedAt }} · 总用时 {{ report.totalDurationSec }} 秒</p>
        </div>
        <button type="button" class="drawer-close" aria-label="关闭报告" @click="emit('close')">
          <X :size="24" />
        </button>
      </header>

      <!-- 核心四项客观指标 -->
      <section class="metric-strip">
        <div class="metric-box">
          <small>平均反应延迟</small>
          <strong>{{ report.avgReactionLatencySec }}<unit>秒</unit></strong>
        </div>
        <div class="metric-box">
          <small>手势稳定指数</small>
          <strong>{{ report.avgStabilityScore }}<unit>分</unit></strong>
        </div>
        <div class="metric-box">
          <small>左右对称度</small>
          <strong>{{ report.avgSymmetryScore }}<unit>%</unit></strong>
        </div>
        <div class="metric-box">
          <small>节律完成度</small>
          <strong>{{ report.completedSteps }}/{{ report.totalSteps }}<unit>节</unit></strong>
        </div>
      </section>

      <!-- 五维康复雷达图 + 各动作耗时柱状明细 -->
      <section class="charts-grid">
        <div class="chart-card">
          <h3><Activity :size="18" /> 五维手部认知能力雷达图</h3>
          <svg viewBox="0 0 280 264" class="radar-svg" aria-label="五维康复能力雷达图">
            <g transform="translate(140,132)">
              <polygon
                v-for="ring in [0.33, 0.66, 1]"
                :key="ring"
                :points="
                  [0, 1, 2, 3, 4]
                    .map((i) => {
                      const a = -Math.PI / 2 + (i * Math.PI * 2) / 5
                      return `${(Math.cos(a) * 86 * ring).toFixed(1)},${(Math.sin(a) * 86 * ring).toFixed(1)}`
                    })
                    .join(' ')
                "
                class="radar-grid"
              />
              <line
                v-for="i in 5"
                :key="i"
                x1="0"
                y1="0"
                :x2="(Math.cos(-Math.PI / 2 + ((i - 1) * Math.PI * 2) / 5) * 86).toFixed(1)"
                :y2="(Math.sin(-Math.PI / 2 + ((i - 1) * Math.PI * 2) / 5) * 86).toFixed(1)"
                class="radar-axis"
              />
            </g>
            <polygon :points="radarPolygonPoints" class="radar-area" />
            <text
              v-for="item in radarLabelCoords"
              :key="item.label"
              :x="item.x"
              :y="item.y"
              text-anchor="middle"
              dominant-baseline="middle"
              class="radar-label"
            >
              {{ item.label }} {{ item.value }}
            </text>
          </svg>
        </div>

        <div class="chart-card">
          <h3>各关节动作完成耗时明细</h3>
          <div class="bar-list">
            <div v-for="rec in report.records" :key="rec.stepIndex" class="bar-item">
              <div class="bar-meta">
                <span><strong>{{ rec.gestureName }}</strong> · {{ rec.jointGroup }}</span>
                <span>{{ rec.reactionLatencySec }} 秒 · 稳定 {{ rec.holdStabilityScore }}分</span>
              </div>
              <div class="bar-track">
                <div
                  class="bar-fill"
                  :class="{ 'is-assisted': rec.assisted }"
                  :style="{ width: `${Math.max(14, (rec.reactionLatencySec / maxLatency) * 100)}%` }"
                />
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- AI 温和照护建议 -->
      <section class="advice-card">
        <h3><HeartHandshake :size="20" /> 栖护 AI 照护建议（模拟同步至家属端）</h3>
        <p>{{ report.careAdvice }}</p>
      </section>
    </aside>
  </div>
</template>

<style scoped>
.drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  background: rgba(20, 12, 7, 0.62);
  backdrop-filter: blur(8px);
  display: flex;
  justify-content: flex-end;
}

.drawer-panel {
  --ink-primary: #2c190d;
  --ink-secondary: #5a3d27;
  --ink-muted: #806046;
  --border-warm: rgba(142, 98, 57, 0.24);
  width: min(760px, 96vw);
  height: 100%;
  overflow-y: auto;
  background: #fbf5e9;
  color: var(--ink-primary);
  padding: 28px 32px 36px;
  border-left: 3px solid var(--border-gold);
  box-shadow: -18px 0 48px rgba(18, 10, 5, 0.38);
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.drawer-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  padding-bottom: 16px;
  border-bottom: 1.5px solid var(--border-warm);
}

.drawer-kicker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 700;
  color: var(--jade-ok);
  margin-bottom: 4px;
}

.drawer-head h2 {
  font-family: var(--font-display);
  font-size: 26px;
  line-height: 1.3;
}

.drawer-sub {
  font-size: 15px;
  color: var(--ink-muted);
  margin-top: 4px;
}

.drawer-close {
  width: 46px;
  height: 46px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: rgba(150, 102, 56, 0.14);
  color: var(--ink-primary);
  flex: none;
}

.drawer-close:hover {
  background: rgba(150, 102, 56, 0.26);
}

.metric-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.metric-box {
  padding: 14px 16px;
  border-radius: 16px;
  background: #fffdf7;
  border: 1.5px solid var(--border-warm);
  display: grid;
  gap: 4px;
}

.metric-box small {
  font-size: 14px;
  color: var(--ink-muted);
  font-weight: 600;
}

.metric-box strong {
  font-size: 28px;
  font-weight: 800;
  color: var(--ink-primary);
  font-variant-numeric: tabular-nums;
}

.metric-box unit {
  font-size: 14px;
  font-weight: 600;
  margin-left: 3px;
  color: var(--ink-muted);
}

.charts-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.chart-card {
  padding: 18px 20px;
  border-radius: 18px;
  background: #fffdf7;
  border: 1.5px solid var(--border-warm);
}

.chart-card h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 17px;
  font-weight: 700;
  margin-bottom: 12px;
}

.radar-svg {
  width: 100%;
  height: auto;
}

.radar-grid {
  fill: none;
  stroke: rgba(150, 102, 56, 0.25);
  stroke-width: 1.2;
}

.radar-axis {
  stroke: rgba(150, 102, 56, 0.28);
  stroke-width: 1;
}

.radar-area {
  fill: rgba(217, 130, 43, 0.34);
  stroke: #c86420;
  stroke-width: 2.6;
}

.radar-label {
  font-size: 11px;
  font-weight: 700;
  fill: #4f321c;
}

.bar-list {
  display: grid;
  gap: 12px;
}

.bar-meta {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 14px;
  color: var(--ink-secondary);
  margin-bottom: 4px;
}

.bar-track {
  height: 10px;
  border-radius: 999px;
  background: rgba(150, 102, 56, 0.16);
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #e79636 0%, #c86420 100%);
}

.bar-fill.is-assisted {
  background: linear-gradient(90deg, #52b788 0%, #2e8b57 100%);
}

.advice-card {
  padding: 18px 20px;
  border-radius: 18px;
  background: var(--jade-soft);
  border: 1.5px solid rgba(46, 139, 87, 0.35);
}

.advice-card h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 17px;
  color: #1f643e;
  margin-bottom: 8px;
}

.advice-card p {
  font-size: 16px;
  line-height: 1.65;
  color: #274a35;
}

@media (max-width: 680px) {
  .metric-strip {
    grid-template-columns: repeat(2, 1fr);
  }
  .charts-grid {
    grid-template-columns: 1fr;
  }
}
</style>
