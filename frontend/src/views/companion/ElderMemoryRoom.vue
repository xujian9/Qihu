<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import '../../features/memory-room/memory-room.css'
import {
  INITIAL_REMINDERS,
  INTERACTABLE_METAS,
  NEW_FAMILY_REMINDER,
  type CalendarReminder,
  type CameraViewId,
  type InteractableId,
  type PhotoTheme,
  type WeatherMode,
} from '../../features/memory-room/data/mockFamily'
import { MemoryRoomScene, type LightingMood, type ProjectedAnchor } from '../../features/memory-room/three/MemoryRoomScene'
import { playWarmChime, setRainAmbience, speakChinese, stopSpeaking } from '../../features/memory-room/utils/speech'
import PhotoFindGame from '../../features/memory-room/components/PhotoFindGame.vue'
import VoiceMatchGame from '../../features/memory-room/components/VoiceMatchGame.vue'
import PreferenceMatchGame from '../../features/memory-room/components/PreferenceMatchGame.vue'
import CalendarPanel from '../../features/memory-room/components/CalendarPanel.vue'
import CompanionPanel from '../../features/memory-room/components/CompanionPanel.vue'
import MemoryBoxPanel from '../../features/memory-room/components/MemoryBoxPanel.vue'
import PillboxPanel from '../../features/memory-room/components/PillboxPanel.vue'
import { useSession } from '../../stores/session'
import { fetchAlbum } from '../../api/familyAlbum'

const router = useRouter()
const session = useSession()

const stageRef = ref<HTMLElement | null>(null)
let roomScene: MemoryRoomScene | null = null

const isLoadingModels = ref(true)
const hoveredId = ref<InteractableId | null>(null)
const activeId = ref<InteractableId | null>(null)
const anchors = ref<ProjectedAnchor[]>([])
const photoTheme = ref<PhotoTheme>('classic')
const lightingMood = ref<LightingMood>('afternoon')
const weatherMode = ref<WeatherMode>('clear')
const activeView = ref<CameraViewId>('overview')
const autoTour = ref(false)
const hasNewFamilyMessage = ref(false)
const toastText = ref('')
const localExtraReminders = ref<CalendarReminder[]>([])

let toastTimer: number | null = null

const elderName = computed(() => session.data?.person?.name || '林阿姨')

const reminders = computed<CalendarReminder[]>(() => {
  const realList: CalendarReminder[] = (session.data?.reminders || []).map((r, idx) => ({
    id: `session-${r.id || idx}`,
    time: r.time || '今日',
    title: r.title,
    from: '今日照护提醒',
    isNew: false,
  }))
  const base = realList.length > 0 ? realList : INITIAL_REMINDERS
  return [...localExtraReminders.value, ...base]
})

const visibleAnchors = computed(() => anchors.value.filter((a) => a.visible))

function openInteractable(id: InteractableId) {
  stopSpeaking()
  playWarmChime('select')
  autoTour.value = false
  roomScene?.setAutoTour(false)
  if (id === 'interact_companion') {
    roomScene?.petCompanion()
  }
  activeId.value = id
  roomScene?.focusOn(id)
}

function closeOverlay() {
  stopSpeaking()
  activeId.value = null
  activeView.value = 'overview'
  roomScene?.resetOverview()
}

function jumpToInteractable(id: InteractableId) {
  stopSpeaking()
  playWarmChime('select')
  activeId.value = id
  roomScene?.focusOn(id)
}

function setMood(mood: LightingMood) {
  lightingMood.value = mood
  playWarmChime('select')
  roomScene?.setLightingMood(mood)
}

function setWeather(mode: WeatherMode) {
  weatherMode.value = mode
  playWarmChime('select')
  roomScene?.setWeatherMode(mode)
  setRainAmbience(mode === 'rain')
}

function switchCameraView(viewId: CameraViewId) {
  autoTour.value = false
  activeView.value = viewId
  playWarmChime('select')
  roomScene?.setCameraView(viewId)
}

function toggleAutoTour() {
  autoTour.value = !autoTour.value
  playWarmChime('select')
  roomScene?.setAutoTour(autoTour.value)
}

function onTagEnter(id: InteractableId) {
  roomScene?.setHoveredExternal(id)
}

function onTagLeave() {
  roomScene?.setHoveredExternal(null)
}

function simulateFamilyMessage() {
  hasNewFamilyMessage.value = true
  photoTheme.value = 'spring_trip'
  if (!localExtraReminders.value.some((r) => r.id === NEW_FAMILY_REMINDER.id)) {
    localExtraReminders.value = [NEW_FAMILY_REMINDER, ...localExtraReminders.value]
  }
  roomScene?.triggerFamilyMessageEffect()

  const notice = '收到女儿小雅发来的新消息：客厅相框换上了春游新合照，留声机有新留言，日历添了周日团圆饭提醒！'
  toastText.value = notice
  playWarmChime('notify')
  speakChinese(notice, { audioKey: 'notify_family_msg' })

  if (toastTimer !== null) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toastText.value = ''
  }, 8500)
}

function goAiChat() {
  stopSpeaking()
  setRainAmbience(false)
  void router.push({ name: 'elder-companion' })
}

function goClassicHome() {
  stopSpeaking()
  setRainAmbience(false)
  void router.push({ name: 'elder-home' })
}

async function syncRealFamilyAlbum() {
  try {
    if (!session.account) return
    const album = await fetchAlbum(session.account)
    const featured =
      album.photos.find((p) => p.id === album.homepageId && p.imageUrl) ||
      album.photos.find((p) => p.imageUrl) ||
      album.photos[0]
    if (featured?.imageUrl) {
      roomScene?.setPhotoImageUrl(featured.imageUrl)
    }
  } catch {
    // Gracefully keep warm illustrated family portrait when album is unavailable
  }
}

onMounted(() => {
  if (!stageRef.value) return
  roomScene = new MemoryRoomScene(stageRef.value, {
    onHoverChange: (id) => {
      hoveredId.value = id
    },
    onSelect: (id) => {
      openInteractable(id)
    },
    onAnchorsUpdate: (list) => {
      anchors.value = list
    },
    onModelsReady: () => {
      isLoadingModels.value = false
      void syncRealFamilyAlbum()
    },
  })
  window.setTimeout(() => {
    isLoadingModels.value = false
  }, 2500)
})

onBeforeUnmount(() => {
  if (toastTimer !== null) window.clearTimeout(toastTimer)
  stopSpeaking()
  setRainAmbience(false)
  roomScene?.dispose()
})
</script>

<template>
  <div class="room-app" :class="[`mood-${lightingMood}`, `weather-${weatherMode}`]">
    <div ref="stageRef" class="three-stage" />

    <transition name="modal-fade">
      <div v-if="isLoadingModels" class="loading-pill">
        ✨ 正在加载高精度 3D 记忆客厅与阳光庭院…
      </div>
    </transition>

    <header class="top-bar" v-if="!activeId">
      <div class="brand-card">
        <h1 class="brand-title">{{ elderName }}的记忆客厅</h1>
        <p class="brand-desc">可拖拽旋转视角 · 点击相框、留声机、茶具、药盒、百宝箱或小栖互动</p>
      </div>

      <div class="top-right-controls">
        <div class="control-row">
          <div class="mood-switcher" role="group" aria-label="光影时段切换">
            <button
              type="button"
              class="mood-btn"
              :class="{ 'is-active': lightingMood === 'afternoon' }"
              @click="setMood('afternoon')"
            >
              ☀️ 午后
            </button>
            <button
              type="button"
              class="mood-btn"
              :class="{ 'is-active': lightingMood === 'dusk' }"
              @click="setMood('dusk')"
            >
              🌇 黄昏
            </button>
            <button
              type="button"
              class="mood-btn"
              :class="{ 'is-active': lightingMood === 'night' }"
              @click="setMood('night')"
            >
              🌙 夜灯
            </button>
          </div>

          <div class="mood-switcher" role="group" aria-label="动态天气切换">
            <button
              type="button"
              class="mood-btn"
              :class="{ 'is-active': weatherMode === 'clear' }"
              @click="setWeather('clear')"
            >
              🌤️ 晴朗
            </button>
            <button
              type="button"
              class="mood-btn"
              :class="{ 'is-active': weatherMode === 'rain' }"
              @click="setWeather('rain')"
            >
              🌧️ 细雨
            </button>
            <button
              type="button"
              class="mood-btn"
              :class="{ 'is-active': weatherMode === 'petals' }"
              @click="setWeather('petals')"
            >
              🌸 落花
            </button>
          </div>
        </div>

        <div class="elder-sys-nav">
          <button type="button" class="sys-nav-btn is-primary" @click="goClassicHome">
            ← 返回老人首页
          </button>
          <button type="button" class="sys-nav-btn" @click="goAiChat">
            🎙️ AI 陪伴聊天
          </button>
        </div>
      </div>
    </header>

    <!-- Multi-View Camera & Cinema Tour Bar (Left Edge) -->
    <aside class="camera-bar" v-if="!activeId" aria-label="视角漫游与巡航">
      <button
        type="button"
        class="cam-btn"
        :class="{ 'is-active': !autoTour && activeView === 'overview' }"
        @click="switchCameraView('overview')"
      >
        🏠 全景
      </button>
      <button
        type="button"
        class="cam-btn"
        :class="{ 'is-active': !autoTour && activeView === 'tea_corner' }"
        @click="switchCameraView('tea_corner')"
      >
        🍵 茶座
      </button>
      <button
        type="button"
        class="cam-btn"
        :class="{ 'is-active': !autoTour && activeView === 'memory_wall' }"
        @click="switchCameraView('memory_wall')"
      >
        🖼️ 记忆墙
      </button>
      <button
        type="button"
        class="cam-btn"
        :class="{ 'is-active': !autoTour && activeView === 'courtyard' }"
        @click="switchCameraView('courtyard')"
      >
        🎋 庭院窗景
      </button>
      <button
        type="button"
        class="cam-btn is-tour"
        :class="{ 'is-active': autoTour }"
        @click="toggleAutoTour"
      >
        {{ autoTour ? '⏸️ 停止巡航' : '🎬 自动巡航' }}
      </button>
    </aside>

    <transition name="fade-slide">
      <div v-if="toastText" class="family-toast" role="status">
        <span>✨ {{ toastText }}</span>
        <button type="button" class="toast-close" @click="toastText = ''">知道了</button>
      </div>
    </transition>

    <div class="floating-labels" v-if="!activeId">
      <button
        v-for="anchor in visibleAnchors"
        :key="anchor.id"
        type="button"
        class="object-tag"
        :class="{
          'is-hovered': hoveredId === anchor.id,
          'is-alert': hasNewFamilyMessage && (anchor.id === 'interact_photo_frame' || anchor.id === 'interact_radio' || anchor.id === 'interact_calendar'),
        }"
        :style="{
          left: `${anchor.x}px`,
          top: `${anchor.y}px`,
          '--tag-accent': INTERACTABLE_METAS[anchor.id].badgeColor,
        }"
        :aria-label="INTERACTABLE_METAS[anchor.id].label"
        @mouseenter="onTagEnter(anchor.id)"
        @mouseleave="onTagLeave"
        @click="openInteractable(anchor.id)"
      >
        <span class="tag-dot" />
        <span class="tag-label">{{ INTERACTABLE_METAS[anchor.id].label }}</span>
        <span
          v-if="hasNewFamilyMessage && (anchor.id === 'interact_photo_frame' || anchor.id === 'interact_radio' || anchor.id === 'interact_calendar')"
          class="tag-new"
        >
          新
        </span>
      </button>
    </div>

    <nav class="quick-dock" v-if="!activeId" aria-label="快捷入口">
      <button
        type="button"
        class="dock-btn"
        @mouseenter="onTagEnter('interact_photo_frame')"
        @mouseleave="onTagLeave"
        @click="openInteractable('interact_photo_frame')"
      >
        🖼️ 看全家福
      </button>
      <button
        type="button"
        class="dock-btn"
        @mouseenter="onTagEnter('interact_radio')"
        @mouseleave="onTagLeave"
        @click="openInteractable('interact_radio')"
      >
        📻 听留声机
      </button>
      <button
        type="button"
        class="dock-btn"
        @mouseenter="onTagEnter('interact_memory_box')"
        @mouseleave="onTagLeave"
        @click="openInteractable('interact_memory_box')"
      >
        🧳 记忆百宝箱
      </button>
      <button
        type="button"
        class="dock-btn"
        @mouseenter="onTagEnter('interact_pillbox')"
        @mouseleave="onTagLeave"
        @click="openInteractable('interact_pillbox')"
      >
        💊 服药打卡
      </button>
    </nav>

    <button
      v-if="!activeId"
      type="button"
      class="demo-sync-btn"
      @click="simulateFamilyMessage"
    >
      {{ hasNewFamilyMessage ? '✓ 已触发家属新消息（可再点演示）' : '模拟家属端发来新消息' }}
    </button>

    <transition name="modal-fade">
      <div v-if="activeId" class="overlay-backdrop" @click.self="closeOverlay">
        <div class="overlay-panel" role="dialog" aria-modal="true">
          <PhotoFindGame
            v-if="activeId === 'interact_photo_frame'"
            :theme="photoTheme"
            @close="closeOverlay"
          />
          <VoiceMatchGame
            v-else-if="activeId === 'interact_radio'"
            :has-new-family-message="hasNewFamilyMessage"
            @close="closeOverlay"
          />
          <PreferenceMatchGame
            v-else-if="activeId === 'interact_tea'"
            @close="closeOverlay"
          />
          <CalendarPanel
            v-else-if="activeId === 'interact_calendar'"
            :reminders="reminders"
            @close="closeOverlay"
          />
          <CompanionPanel
            v-else-if="activeId === 'interact_companion'"
            @close="closeOverlay"
            @jump="jumpToInteractable"
          />
          <MemoryBoxPanel
            v-else-if="activeId === 'interact_memory_box'"
            @close="closeOverlay"
          />
          <PillboxPanel
            v-else-if="activeId === 'interact_pillbox'"
            @close="closeOverlay"
          />
        </div>
      </div>
    </transition>
  </div>
</template>

<style scoped>
.top-right-controls {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 10px;
  pointer-events: none;
}

.control-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.elder-sys-nav {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.sys-nav-btn {
  border: 2px solid #DEC095;
  border-radius: 999px;
  padding: 8px 16px;
  background: rgba(255, 250, 240, 0.9);
  color: #4A2B13;
  font-size: 16px;
  font-weight: 700;
  cursor: pointer;
  backdrop-filter: blur(8px);
  box-shadow: 0 6px 16px rgba(84, 52, 22, 0.14);
  transition: transform 0.18s ease, background 0.18s ease;
}

.sys-nav-btn:hover {
  transform: translateY(-1px);
  background: #FFFDF8;
}

.sys-nav-btn.is-primary {
  background: linear-gradient(135deg, #2B7A58 0%, #1F5E43 100%);
  border-color: #2B7A58;
  color: #FFFDF8;
}

.camera-bar {
  position: absolute;
  left: 26px;
  top: 50%;
  transform: translateY(-50%);
  z-index: 14;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px;
  border-radius: 20px;
  background: rgba(255, 250, 240, 0.86);
  border: 2px solid #DEC095;
  backdrop-filter: blur(10px);
  box-shadow: 0 10px 24px rgba(84, 52, 22, 0.14);
}

.cam-btn {
  border: none;
  border-radius: 14px;
  padding: 9px 14px;
  background: transparent;
  color: #5A381D;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
  text-align: left;
  transition: all 0.2s ease;
  white-space: nowrap;
}

.cam-btn:hover {
  background: rgba(232, 166, 75, 0.2);
}

.cam-btn.is-active {
  background: linear-gradient(135deg, #D9822B 0%, #C46326 100%);
  color: #FFFDF8;
  box-shadow: 0 4px 12px rgba(180, 92, 28, 0.28);
}

.cam-btn.is-tour.is-active {
  background: linear-gradient(135deg, #2B7A58 0%, #1F5E43 100%);
}

.room-app.mood-night .sys-nav-btn:not(.is-primary),
.room-app.mood-night .camera-bar {
  background: rgba(26, 36, 58, 0.86);
  border-color: rgba(214, 174, 114, 0.55);
  color: #FCEFD8;
}

.room-app.mood-night .cam-btn:not(.is-active) {
  color: #FCEFD8;
}
</style>
