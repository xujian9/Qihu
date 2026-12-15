<script setup lang="ts">
import { computed } from 'vue'
import {
  ArrowLeft,
  Camera,
  Hand,
  MessageSquare,
  MessageSquareOff,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
  Volume2,
  VolumeX,
} from 'lucide-vue-next'
import { useGameStore } from '../stores/gameStore'
import FlowerProgress from '../components/FlowerProgress.vue'
import CameraHUD from '../components/CameraHUD.vue'
import type { CameraAngle, VisionFrameState } from '../types/game'

const props = defineProps<{
  visionFrame: VisionFrameState | null
  visionStatusText: string
  praiseBanner: string
  attachVideo: (el: HTMLVideoElement) => void
}>()

const emit = defineEmits<{
  back: []
  togglePause: []
  replayStep: []
  gentleSkip: []
  simulateMatch: []
}>()

const store = useGameStore()

const angleLabels: Record<CameraAngle, string> = {
  stage: '舞台正面',
  hands: '手部特写',
  wide: '剧场全景',
}

function cycleCameraAngle() {
  const order: CameraAngle[] = ['stage', 'hands', 'wide']
  const next = order[(order.indexOf(store.cameraAngle) + 1) % order.length]
  store.cameraAngle = next
}

const isDownbeat = computed(() => store.currentBeat % 4 === 0)
</script>

<template>
  <div class="exercise-overlay">
    <!-- 顶部栏：返回按钮 + 5 朵动态绽放花朵进度 + 曲目胶囊 -->
    <header class="ex-top">
      <button type="button" class="elder-btn elder-btn-warm top-back" @click="emit('back')">
        <ArrowLeft :size="19" />
        <span>换首歌</span>
      </button>

      <FlowerProgress
        :total="store.totalSteps"
        :completed="store.completedFlowerCount"
        :current-index="store.currentStepIndex"
        :flower-name="store.currentSong.flowerName"
      />

      <div class="song-pill warm-glass">
        <span>《{{ store.currentSong.title }}》</span>
        <small>{{ store.effectiveBpm }} 拍/分</small>
      </div>
    </header>

    <!-- 中央两侧布局：左侧动作口令与无错引导卡片，中央留给 3D 领操机器人，右侧画中画手部感知 -->
    <section class="ex-middle">
      <div class="cue-column">
        <div class="cue-card warm-glass" :class="{ 'is-beat': isDownbeat }">
          <div class="cue-step-tag">
            第 {{ store.currentStepIndex + 1 }} / {{ store.totalSteps }} 节 · {{ store.currentGesture.jointGroup }}
          </div>
          <h2 class="cue-title">{{ store.currentGesture.cueTitle }}</h2>
          <p class="cue-detail">{{ store.currentGesture.cueDetail }}</p>

          <!-- 充能进度条（与手部 HUD 圆环双保险同步） -->
          <div class="charge-bar-wrap">
            <div class="charge-bar-head">
              <span>动作感知充能</span>
              <strong>{{ Math.round(store.chargeProgress * 100) }}%</strong>
            </div>
            <div class="charge-bar-track">
              <div
                class="charge-bar-fill"
                :style="{ width: `${Math.round(store.chargeProgress * 100)}%` }"
              />
            </div>
          </div>
        </div>

        <!-- 无错引导阶梯 2（15秒）：清晰手势插图 + 柔和文字提示 -->
        <transition name="gentle-fade">
          <div v-if="store.guidanceLevel >= 2" class="guide-card warm-glass">
            <div class="guide-icon-box">
              <svg viewBox="0 0 24 24" class="guide-svg" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                <path :d="store.currentGesture.iconPath" />
              </svg>
            </div>
            <div>
              <strong>小贴士：慢慢来不着急</strong>
              <p>{{ store.currentGesture.encouragePrompt }}</p>
            </div>
          </div>
        </transition>

        <!-- 无错引导阶梯 3（22秒）：温和按钮换轻松动作或智能宽容过渡 -->
        <transition name="gentle-fade">
          <div v-if="store.guidanceLevel >= 3" class="gentle-rescue warm-glass">
            <p>这个动作有点累的话，可以轻松跳过继续下一节哦～</p>
            <button type="button" class="elder-btn elder-btn-jade rescue-btn" @click="emit('gentleSkip')">
              <Sparkles :size="22" />
              <span>换个轻松动作</span>
            </button>
          </div>
        </transition>
      </div>

      <!-- 中央成功表扬横幅 -->
      <transition name="praise-pop">
        <div v-if="praiseBanner" class="praise-toast" role="status">
          <Sparkles :size="30" />
          <span>{{ praiseBanner }}</span>
        </div>
      </transition>

      <!-- 右下侧画中画感知窗 + 无摄像头演示一键触发 -->
      <div class="hud-column">
        <CameraHUD
          :frame="props.visionFrame"
          :status-text="props.visionStatusText"
          :attach-video="props.attachVideo"
        />
        <button
          v-if="props.visionFrame?.isSimulated || store.devDemoMode"
          type="button"
          class="sim-trigger-btn"
          @click="emit('simulateMatch')"
        >
          <Hand :size="20" />
          <span>演示：一键模拟完成当前手势</span>
        </button>
      </div>
    </section>

    <!-- 底部大号适老化控制条 + 柔和节奏波纹 -->
    <footer class="ex-footer">
      <div class="beat-dots" aria-hidden="true">
        <span
          v-for="b in 4"
          :key="b"
          class="beat-dot"
          :class="{ 'is-lit': store.currentBeat % 4 === b - 1 }"
        />
      </div>

      <div class="controls-bar warm-glass">
        <button type="button" class="elder-btn elder-btn-primary ctrl-btn" @click="emit('togglePause')">
          <Play v-if="store.isPaused" :size="18" />
          <Pause v-else :size="18" />
          <span>{{ store.isPaused ? '继续' : '暂停' }}</span>
        </button>

        <button type="button" class="elder-btn elder-btn-warm ctrl-btn" @click="emit('replayStep')">
          <RotateCcw :size="17" />
          <span>重播本节</span>
        </button>

        <button type="button" class="elder-btn elder-btn-warm ctrl-btn" @click="cycleCameraAngle">
          <Camera :size="17" />
          <span>视角：{{ angleLabels[store.cameraAngle] }}</span>
        </button>

        <button type="button" class="elder-btn elder-btn-warm ctrl-btn" @click="store.voiceEnabled = !store.voiceEnabled">
          <MessageSquare v-if="store.voiceEnabled" :size="16" />
          <MessageSquareOff v-else :size="16" />
          <span>{{ store.voiceEnabled ? '人声开' : '仅音乐' }}</span>
        </button>

        <button type="button" class="elder-btn elder-btn-warm ctrl-btn" @click="store.muted = !store.muted">
          <VolumeX v-if="store.muted" :size="17" />
          <Volume2 v-else :size="17" />
          <span>{{ store.muted ? '已静音' : '音量' }}</span>
        </button>

        <input
          v-if="!store.muted"
          v-model.number="store.volume"
          type="range"
          min="0.1"
          max="1"
          step="0.05"
          aria-label="调节音乐音量"
          class="vol-slider"
        />
      </div>
    </footer>
  </div>
</template>

<style scoped>
.exercise-overlay {
  position: relative;
  z-index: 10;
  width: 100%;
  height: 100%;
  padding: 16px 24px 18px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  pointer-events: none;
}

.ex-top,
.cue-column,
.hud-column,
.controls-bar {
  pointer-events: auto;
}

.ex-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.top-back {
  min-height: 46px;
  padding: 0 18px;
  font-size: 17px;
  gap: 7px;
}

.song-pill {
  padding: 9px 18px;
  border-radius: 999px;
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-family: var(--font-display);
  font-size: 18px;
  font-weight: 700;
  white-space: nowrap;
}

.song-pill small {
  font-family: var(--font-ui);
  font-size: 13px;
  color: var(--ink-muted);
}

.ex-middle {
  flex: 1;
  position: relative;
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  padding: 14px 0;
  gap: 16px;
}

.cue-column {
  width: min(308px, 24.5vw);
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-self: flex-start;
  margin-top: 6px;
}

.cue-card {
  padding: 16px 18px;
  border-radius: var(--radius-xl);
  border: 1px solid var(--border-gold);
  transition: border-color 220ms ease, box-shadow 220ms ease;
}

.cue-card.is-beat {
  border-color: rgba(255, 217, 142, 0.6);
  box-shadow: 0 14px 36px rgba(217, 130, 43, 0.24), inset 0 1px 0 rgba(255, 240, 210, 0.2);
}

.cue-step-tag {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--gold-soft);
  color: var(--gold-bright);
  border: 1px solid rgba(255, 211, 120, 0.24);
  font-size: 13px;
  font-weight: 650;
  margin-bottom: 8px;
}

.cue-title {
  font-family: var(--font-display);
  font-size: 28px;
  line-height: 1.2;
  color: var(--ink-primary);
}

.cue-detail {
  font-size: 15px;
  line-height: 1.5;
  color: var(--ink-secondary);
  margin-top: 6px;
}

.charge-bar-wrap {
  margin-top: 14px;
  padding-top: 10px;
  border-top: 1px solid rgba(255, 224, 168, 0.12);
}

.charge-bar-head {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  color: var(--ink-muted);
  margin-bottom: 6px;
}

.charge-bar-head strong {
  color: var(--gold-bright);
  font-weight: 700;
}

.charge-bar-track {
  height: 9px;
  border-radius: 999px;
  background: rgba(255, 232, 184, 0.14);
  overflow: hidden;
}

.charge-bar-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #f4b649 0%, #38b272 100%);
  transition: width 90ms linear;
}

.guide-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: var(--radius-lg);
  border-color: rgba(244, 182, 73, 0.35);
}

.guide-icon-box {
  width: 48px;
  height: 48px;
  border-radius: 13px;
  background: var(--gold-soft);
  color: var(--gold-bright);
  display: grid;
  place-items: center;
  flex: none;
}

.guide-svg {
  width: 28px;
  height: 28px;
}

.guide-card strong {
  display: block;
  font-size: 15px;
  color: var(--ink-primary);
}

.guide-card p {
  font-size: 13px;
  color: var(--ink-secondary);
  margin-top: 2px;
}

.gentle-rescue {
  padding: 12px 14px;
  border-radius: var(--radius-lg);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.gentle-rescue p {
  font-size: 14px;
  color: var(--ink-secondary);
}

.rescue-btn {
  min-height: 46px;
  font-size: 16px;
}

.praise-toast {
  position: absolute;
  left: 50%;
  top: 12px;
  transform: translateX(-50%);
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 11px 24px;
  border-radius: 999px;
  background: linear-gradient(135deg, #f0ad4e 0%, #c86420 100%);
  color: #fffdf8;
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 800;
  box-shadow: 0 14px 34px rgba(200, 100, 32, 0.42);
  white-space: nowrap;
}

.hud-column {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 8px;
}

.sim-trigger-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 42px;
  padding: 0 16px;
  border-radius: 999px;
  background: rgba(46, 139, 87, 0.9);
  border: 1px solid rgba(167, 243, 208, 0.35);
  color: #fffdf8;
  font-size: 14px;
  font-weight: 650;
  box-shadow: 0 6px 18px rgba(46, 139, 87, 0.34);
}

.sim-trigger-btn:hover {
  filter: brightness(1.08);
}

.ex-footer {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.beat-dots {
  display: flex;
  gap: 10px;
}

.beat-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: rgba(255, 240, 206, 0.28);
  transition: transform 140ms ease, background 140ms ease, box-shadow 140ms ease;
}

.beat-dot.is-lit {
  transform: scale(1.4);
  background: #f4b649;
  box-shadow: 0 0 12px #f4b649;
}

.controls-bar {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-radius: 999px;
  flex-wrap: nowrap;
  justify-content: center;
}

.ctrl-btn {
  min-height: 44px;
  padding: 0 16px;
  font-size: 15px;
  gap: 7px;
}

.vol-slider {
  width: 86px;
  accent-color: var(--gold-main);
  cursor: pointer;
}

.gentle-fade-enter-active,
.gentle-fade-leave-active {
  transition: all 320ms var(--ease-spring);
}
.gentle-fade-enter-from,
.gentle-fade-leave-to {
  opacity: 0;
  transform: translateY(10px);
}

.praise-pop-enter-active,
.praise-pop-leave-active {
  transition: all 360ms var(--ease-spring);
}
.praise-pop-enter-from,
.praise-pop-leave-to {
  opacity: 0;
  transform: translate(-50%, -16px) scale(0.92);
}
</style>
