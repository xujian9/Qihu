<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  INITIAL_REMINDERS,
  INTERACTABLE_METAS,
  NEW_FAMILY_REMINDER,
  type CalendarReminder,
  type InteractableId,
  type PhotoTheme,
} from './data/mockFamily'
import { MemoryRoomScene, type LightingMood, type ProjectedAnchor } from './three/MemoryRoomScene'
import { playWarmChime, speakChinese, stopSpeaking } from './utils/speech'
import PhotoFindGame from './components/PhotoFindGame.vue'
import VoiceMatchGame from './components/VoiceMatchGame.vue'
import PreferenceMatchGame from './components/PreferenceMatchGame.vue'
import CalendarPanel from './components/CalendarPanel.vue'
import CompanionPanel from './components/CompanionPanel.vue'

const stageRef = ref<HTMLElement | null>(null)
let roomScene: MemoryRoomScene | null = null

const isLoadingModels = ref(true)
const hoveredId = ref<InteractableId | null>(null)
const activeId = ref<InteractableId | null>(null)
const anchors = ref<ProjectedAnchor[]>([])
const photoTheme = ref<PhotoTheme>('classic')
const lightingMood = ref<LightingMood>('afternoon')
const hasNewFamilyMessage = ref(false)
const toastText = ref('')
const reminders = ref<CalendarReminder[]>([...INITIAL_REMINDERS])

let toastTimer: number | null = null

const visibleAnchors = computed(() => anchors.value.filter((a) => a.visible))

function openInteractable(id: InteractableId) {
  stopSpeaking()
  playWarmChime('select')
  activeId.value = id
  roomScene?.focusOn(id)
}

function closeOverlay() {
  stopSpeaking()
  activeId.value = null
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

function onTagEnter(id: InteractableId) {
  roomScene?.setHoveredExternal(id)
}

function onTagLeave() {
  roomScene?.setHoveredExternal(null)
}

function simulateFamilyMessage() {
  hasNewFamilyMessage.value = true
  photoTheme.value = 'spring_trip'
  if (!reminders.value.some((r) => r.id === NEW_FAMILY_REMINDER.id)) {
    reminders.value = [NEW_FAMILY_REMINDER, ...reminders.value]
  }
  roomScene?.triggerFamilyMessageEffect()

  const notice = '收到女儿小雅发来的新消息：客厅相框换上了春游新合照，收音机有新留言，日历添了周日团圆饭提醒！'
  toastText.value = notice
  playWarmChime('notify')
  speakChinese(notice, { audioKey: 'notify_family_msg' })

  if (toastTimer !== null) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toastText.value = ''
  }, 8500)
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
    },
  })
  window.setTimeout(() => {
    isLoadingModels.value = false
  }, 2500)
})

onBeforeUnmount(() => {
  if (toastTimer !== null) window.clearTimeout(toastTimer)
  stopSpeaking()
  roomScene?.dispose()
})
</script>

<template>
  <div class="room-app" :class="`mood-${lightingMood}`">
    <!-- Real Rotatable WebGL 3D Living Room with Blender-sculpted CC0 glTF Furniture -->
    <div ref="stageRef" class="three-stage" />

    <!-- Brief loading pill while 9 glTF PBR models finish mounting -->
    <transition name="modal-fade">
      <div v-if="isLoadingModels" class="loading-pill">
        ✨ 正在加载高精度 3D 中式家具模型…
      </div>
    </transition>

    <!-- Top Warm Title Bar + Real-time Time-of-Day Lighting Switcher -->
    <header class="top-bar" v-if="!activeId">
      <div class="brand-card">
        <h1 class="brand-title">记忆客厅</h1>
        <p class="brand-desc">可拖拽微旋 3D 视角 · 点击相框、收音机、茶具、日历或小栖互动</p>
      </div>
      <div class="mood-switcher" role="group" aria-label="光影时段切换">
        <button
          type="button"
          class="mood-btn"
          :class="{ 'is-active': lightingMood === 'afternoon' }"
          @click="setMood('afternoon')"
        >
          ☀️ 午后暖阳
        </button>
        <button
          type="button"
          class="mood-btn"
          :class="{ 'is-active': lightingMood === 'dusk' }"
          @click="setMood('dusk')"
        >
          🌇 黄昏归家
        </button>
        <button
          type="button"
          class="mood-btn"
          :class="{ 'is-active': lightingMood === 'night' }"
          @click="setMood('night')"
        >
          🌙 温馨夜灯
        </button>
      </div>
    </header>

    <!-- New Family Message Banner -->
    <transition name="fade-slide">
      <div v-if="toastText" class="family-toast" role="status">
        <span>✨ {{ toastText }}</span>
        <button type="button" class="toast-close" @click="toastText = ''">知道了</button>
      </div>
    </transition>

    <!-- 3D Projected Hotspots: pulsing golden beacons when idle, >=24px label on hover/alert -->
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

    <!-- Clean Elderly Quick-Access Dock (<= 3 primary buttons, >= 64px height) -->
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
        📻 听家人说话
      </button>
      <button
        type="button"
        class="dock-btn"
        @mouseenter="onTagEnter('interact_tea')"
        @mouseleave="onTagLeave"
        @click="openInteractable('interact_tea')"
      >
        🍵 这道菜留给谁
      </button>
    </nav>

    <!-- Subtle Corner Demo Trigger for Family Sync -->
    <button
      v-if="!activeId"
      type="button"
      class="demo-sync-btn"
      @click="simulateFamilyMessage"
    >
      {{ hasNewFamilyMessage ? '✓ 已触发家属新消息（可再点演示）' : '模拟家属端发来新消息' }}
    </button>

    <!-- Focused Game / Info Overlay -->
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
        </div>
      </div>
    </transition>
  </div>
</template>
