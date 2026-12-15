<script setup lang="ts">
import { ArrowLeft, Disc3, Music, Play, SlidersHorizontal, Sparkles } from 'lucide-vue-next'
import { SONG_CATALOG } from '../data/catalog'
import { useGameStore } from '../stores/gameStore'
import CameraHUD from '../components/CameraHUD.vue'
import type { VisionFrameState } from '../types/game'

defineProps<{
  visionFrame: VisionFrameState | null
  visionStatusText: string
  attachVideo: (el: HTMLVideoElement) => void
  showExit?: boolean
}>()

const emit = defineEmits<{
  start: []
  toggleDemo: []
  exit: []
}>()

const store = useGameStore()
</script>

<template>
  <div class="home-overlay">
    <!-- 顶部剧场匾额与难度控制 -->
    <header class="home-header">
      <div class="header-left">
        <button v-if="showExit" type="button" class="exit-home-btn warm-glass" @click="emit('exit')">
          <ArrowLeft :size="18" />
          <span>返回居家首页</span>
        </button>
        <div class="brand-badge warm-glass">
          <span class="brand-seal">栖</span>
          <div>
            <h1>跟着老歌动手指</h1>
            <p>栖护 · 暖光剧场体感认知陪伴</p>
          </div>
        </div>
      </div>

      <div class="header-right">
        <div class="difficulty-toggle warm-glass" role="radiogroup" aria-label="选择节奏难度">
          <button
            type="button"
            class="diff-pill"
            :class="{ 'is-active': store.difficulty === 'gentle' }"
            @click="store.difficulty = 'gentle'"
          >
            舒缓引导
          </button>
          <button
            type="button"
            class="diff-pill"
            :class="{ 'is-active': store.difficulty === 'lively' }"
            @click="store.difficulty = 'lively'"
          >
            活力节奏
          </button>
        </div>
        <button
          type="button"
          class="demo-chip"
          :class="{ 'is-on': store.devDemoMode }"
          title="无摄像头演示模式"
          @click="emit('toggleDemo')"
        >
          <SlidersHorizontal :size="16" />
          <span>{{ store.devDemoMode ? '演示模式已开' : '演示模式' }}</span>
        </button>
      </div>
    </header>

    <!-- 左右侧翼布局：屏幕正中央 100% 留给 3D 暖光舞台与招手机器人 -->
    <section class="home-stage-wings">
      <!-- 左侧翼：复古黑胶唱片选曲列表 -->
      <aside class="wing-left warm-glass">
        <div class="wing-head">
          <span class="wing-title"><Music :size="16" /> 今日怀旧曲库</span>
          <span class="wing-count">{{ SONG_CATALOG.length }} 首</span>
        </div>
        <div class="vinyl-list">
          <button
            v-for="song in SONG_CATALOG"
            :key="song.id"
            type="button"
            class="vinyl-card"
            :class="{ 'is-selected': store.selectedSongId === song.id }"
            @click="store.selectedSongId = song.id"
          >
            <span class="vinyl-disc" :class="{ 'is-spinning': store.selectedSongId === song.id }">
              <Disc3 :size="22" />
            </span>
            <div class="vinyl-copy">
              <div class="vinyl-top">
                <h2>{{ song.title }}</h2>
                <span class="vinyl-bpm">{{ song.bpm }} BPM</span>
              </div>
              <p class="vinyl-focus"><Sparkles :size="12" /> {{ song.rehabFocus }}</p>
            </div>
          </button>
        </div>
      </aside>

      <!-- 右侧翼：镜头自检与一键开演 -->
      <aside class="wing-right warm-glass">
        <div class="check-head">
          <strong>手部感知自检</strong>
          <span>抬起手看到金光骨架即可开演</span>
        </div>
        <CameraHUD
          compact
          :frame="visionFrame"
          :status-text="visionStatusText"
          :attach-video="attachVideo"
        />
        <button type="button" class="elder-btn elder-btn-primary start-cta" @click="emit('start')">
          <Play :size="22" />
          <span>开始动一动</span>
        </button>
      </aside>
    </section>
  </div>
</template>

<style scoped>
.home-overlay {
  position: relative;
  z-index: 10;
  width: 100%;
  height: 100%;
  padding: 22px 30px 26px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  pointer-events: none;
}

.home-header,
.wing-left,
.wing-right {
  pointer-events: auto;
}

.home-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 20px;
}

.header-left {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.exit-home-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 54px;
  padding: 0 18px;
  border-radius: 18px;
  color: var(--ink-primary);
  font-size: 15px;
  font-weight: 650;
  transition: border-color 180ms ease, background 180ms ease, transform 180ms var(--ease-spring);
}

.exit-home-btn:hover {
  border-color: var(--border-gold);
  background: rgba(56, 31, 20, 0.82);
  transform: translateY(-1px);
}

.brand-badge {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 8px 20px 8px 10px;
  border-radius: 18px;
}

.brand-seal {
  width: 44px;
  height: 44px;
  border-radius: 13px;
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, #c2352c 0%, #861b16 100%);
  color: #fff6e5;
  border: 1px solid rgba(255, 214, 128, 0.4);
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 800;
  box-shadow: 0 4px 14px rgba(134, 27, 22, 0.4);
}

.brand-badge h1 {
  font-family: var(--font-display);
  font-size: 23px;
  line-height: 1.15;
  color: var(--ink-primary);
  letter-spacing: 0.01em;
}

.brand-badge p {
  font-size: 13px;
  color: var(--ink-muted);
  margin-top: 2px;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.difficulty-toggle {
  display: inline-flex;
  padding: 4px;
  border-radius: 999px;
  gap: 3px;
}

.diff-pill {
  min-height: 38px;
  padding: 0 16px;
  border-radius: 999px;
  font-size: 15px;
  font-weight: 650;
  color: var(--ink-secondary);
  transition: all 200ms var(--ease-spring);
}

.diff-pill.is-active {
  background: linear-gradient(135deg, #f0ad4e 0%, #c86420 100%);
  color: #fffdf8;
  box-shadow: 0 4px 12px rgba(201, 98, 29, 0.36);
}

.demo-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  padding: 0 15px;
  border-radius: 999px;
  background: rgba(24, 13, 9, 0.62);
  border: 1px solid var(--border-warm);
  color: var(--ink-secondary);
  font-size: 14px;
  font-weight: 600;
  backdrop-filter: blur(18px);
  transition: border-color 180ms ease, background 180ms ease;
}

.demo-chip:hover {
  border-color: var(--border-gold);
}

.demo-chip.is-on {
  background: rgba(46, 139, 87, 0.85);
  border-color: rgba(110, 231, 183, 0.7);
  color: #fff;
}

.home-stage-wings {
  flex: 1;
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 24px;
  padding-bottom: 4px;
}

.wing-left {
  width: min(332px, 28vw);
  padding: 14px;
  border-radius: var(--radius-xl);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.wing-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 2px 4px 4px;
  border-bottom: 1px solid rgba(255, 224, 168, 0.1);
}

.wing-title {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--gold-bright);
  font-size: 15px;
  font-weight: 700;
}

.wing-count {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-muted);
  background: rgba(255, 224, 168, 0.1);
  padding: 2px 9px;
  border-radius: 999px;
}

.vinyl-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 52vh;
  overflow-y: auto;
  padding-right: 3px;
}

.vinyl-card {
  display: flex;
  align-items: center;
  gap: 11px;
  text-align: left;
  padding: 9px 11px;
  border-radius: 14px;
  background: rgba(255, 240, 210, 0.04);
  border: 1px solid transparent;
  transition: transform 180ms var(--ease-spring), border-color 180ms ease, background 180ms ease, box-shadow 180ms ease;
}

.vinyl-card:hover {
  background: rgba(255, 240, 210, 0.09);
  border-color: rgba(255, 224, 168, 0.18);
}

.vinyl-card.is-selected {
  background: linear-gradient(135deg, rgba(230, 157, 69, 0.24) 0%, rgba(154, 72, 24, 0.28) 100%);
  border-color: rgba(255, 214, 136, 0.55);
  box-shadow: 0 6px 18px rgba(10, 4, 2, 0.28), inset 0 1px 0 rgba(255, 240, 210, 0.2);
}

.vinyl-disc {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  flex: none;
  background: radial-gradient(circle, #e79636 0%, #7d251b 34%, #1a100b 74%);
  border: 1.5px solid rgba(255, 214, 136, 0.42);
  color: #ffe9b8;
}

.vinyl-disc.is-spinning {
  animation: disc-spin 5s linear infinite;
  box-shadow: 0 0 12px rgba(255, 211, 120, 0.42);
}

.vinyl-copy {
  flex: 1;
  min-width: 0;
}

.vinyl-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.vinyl-copy h2 {
  font-family: var(--font-display);
  font-size: 17px;
  font-weight: 700;
  color: var(--ink-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.vinyl-bpm {
  flex: none;
  font-size: 11px;
  font-weight: 700;
  color: var(--gold-bright);
  background: rgba(244, 182, 73, 0.14);
  padding: 2px 7px;
  border-radius: 999px;
}

.vinyl-focus {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  font-weight: 500;
  color: var(--ink-muted);
  margin-top: 2px;
}

.vinyl-card.is-selected .vinyl-focus {
  color: var(--ink-secondary);
}

.wing-right {
  width: min(310px, 27vw);
  padding: 15px;
  border-radius: var(--radius-xl);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.check-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 0 2px;
}

.check-head strong {
  font-family: var(--font-display);
  font-size: 18px;
  color: var(--ink-primary);
}

.check-head span {
  font-size: 13px;
  color: var(--ink-muted);
}

.start-cta {
  width: 100%;
  min-height: 58px;
  font-size: 21px;
}

@keyframes disc-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 980px) {
  .home-stage-wings {
    flex-direction: column;
    align-items: stretch;
  }
  .wing-left,
  .wing-right {
    width: 100%;
  }
}
</style>
