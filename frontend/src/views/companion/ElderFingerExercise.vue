<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import '../../features/finger-exercise/styles/theme.css'
import { useGameStore } from '../../features/finger-exercise/stores/gameStore'
import { FolkMusicEngine } from '../../features/finger-exercise/engine/audio/FolkMusicEngine'
import { VoiceCoach } from '../../features/finger-exercise/engine/audio/VoiceCoach'
import { HandTracker } from '../../features/finger-exercise/engine/vision/HandTracker'
import type { VisionFrameState } from '../../features/finger-exercise/types/game'
import StageCanvas from '../../features/finger-exercise/components/StageCanvas.vue'
import HomeView from '../../features/finger-exercise/views/HomeView.vue'
import ExerciseView from '../../features/finger-exercise/views/ExerciseView.vue'
import SummaryView from '../../features/finger-exercise/views/SummaryView.vue'

const router = useRouter()
const store = useGameStore()

const visionFrame = ref<VisionFrameState | null>(null)
const visionStatusText = ref('等待唤醒镜头')
const praiseBanner = ref('')

let music: FolkMusicEngine | null = null
let voice: VoiceCoach | null = null
let tracker: HandTracker | null = null
let guidanceTimer: number | null = null
let praiseTimer: number | null = null
let nextStepTimer: number | null = null
let unsubBeat: (() => void) | null = null
let lastSampleAt = 0

onMounted(() => {
  store.backToHome()
  music = new FolkMusicEngine()
  voice = new VoiceCoach((ducked) => music?.setDucking(ducked))
  voice.setEnabled(store.voiceEnabled)

  unsubBeat = music.onBeat((beatIndex) => {
    store.currentBeat = beatIndex
  })

  tracker = new HandTracker({
    onFrame: (frame) => {
      visionFrame.value = frame
      if (store.screen === 'exercise' && store.isPlaying && !store.isPaused) {
        store.chargeProgress = frame.chargeProgress
        const now = performance.now()
        if (now - lastSampleAt > 250) {
          lastSampleAt = now
          store.recordVisionSample(frame.jitterIndex, frame.symmetryScore)
        }
      }
    },
    onChargeComplete: (assisted) => {
      if (store.screen === 'exercise' && store.isPlaying && !store.isPaused) {
        handleStepSuccess(assisted)
      }
    },
    onStatusChange: (status, message) => {
      visionStatusText.value = message
      if (status === 'fallback') {
        store.devDemoMode = true
      }
    },
  })
})

function attachVideo(el: HTMLVideoElement) {
  void tracker?.attachVideo(el)
}

function toggleDemoMode() {
  store.devDemoMode = !store.devDemoMode
  tracker?.setDemoMode(store.devDemoMode)
}

function exitToCompanion() {
  handleBackHome()
  void router.push('/elder/chat')
}

function startExercise() {
  clearTimers()
  store.startSession()
  music?.setVolume(store.volume)
  music?.setMuted(store.muted)
  music?.start(store.selectedSongId, store.effectiveBpm)
  beginCurrentStep()
}

function beginCurrentStep() {
  clearStepTimers()
  const gesture = store.currentGesture
  tracker?.setTarget(gesture.id, store.holdDurationMs)
  voice?.speak(gesture.voicePrompt)

  guidanceTimer = window.setInterval(() => {
    if (!store.isPlaying || store.isPaused) return
    store.stepElapsedSec += 1
    if (store.stepElapsedSec === 8 && store.guidanceLevel < 1) {
      store.guidanceLevel = 1
      store.cameraAngle = 'hands'
      voice?.speak(gesture.encouragePrompt)
    } else if (store.stepElapsedSec === 15 && store.guidanceLevel < 2) {
      store.guidanceLevel = 2
      tracker?.setLenient(true)
    } else if (store.stepElapsedSec === 22 && store.guidanceLevel < 3) {
      store.guidanceLevel = 3
    }
  }, 1000)
}

function handleStepSuccess(assisted: boolean) {
  clearStepTimers()
  const gesture = store.currentGesture
  store.completeCurrentStep(assisted)
  music?.playSuccessChime()
  praiseBanner.value = gesture.praisePrompt
  voice?.speak(gesture.praisePrompt)

  praiseTimer = window.setTimeout(() => {
    praiseBanner.value = ''
  }, 2000)

  nextStepTimer = window.setTimeout(() => {
    const hasNext = store.advanceToNextStep()
    if (hasNext) {
      beginCurrentStep()
    } else {
      music?.stop()
      voice?.speak(`太棒了！您已经完成了《${store.currentSong.title}》全部手指操，花儿都为您盛开啦！`)
    }
  }, 2150)
}

function handleTogglePause() {
  store.isPaused = !store.isPaused
  if (store.isPaused) {
    music?.pause()
    voice?.stop()
  } else {
    music?.resume()
  }
}

function handleReplayStep() {
  store.restartCurrentStep()
  beginCurrentStep()
}

function handleGentleSkip() {
  handleStepSuccess(true)
}

function handleSimulateMatch() {
  tracker?.triggerSimulatedMatch()
}

function handleBackHome() {
  clearTimers()
  music?.stop()
  voice?.stop()
  tracker?.stopSimulatedMatch()
  praiseBanner.value = ''
  store.backToHome()
}

function clearStepTimers() {
  if (guidanceTimer !== null) {
    clearInterval(guidanceTimer)
    guidanceTimer = null
  }
  if (nextStepTimer !== null) {
    clearTimeout(nextStepTimer)
    nextStepTimer = null
  }
}

function clearTimers() {
  clearStepTimers()
  if (praiseTimer !== null) {
    clearTimeout(praiseTimer)
    praiseTimer = null
  }
}

watch(
  () => store.volume,
  (v) => music?.setVolume(v),
)

watch(
  () => store.muted,
  (m) => music?.setMuted(m),
)

watch(
  () => store.voiceEnabled,
  (enabled) => voice?.setEnabled(enabled),
)

onBeforeUnmount(() => {
  clearTimers()
  unsubBeat?.()
  music?.dispose()
  voice?.stop()
  tracker?.dispose()
})
</script>

<template>
  <div class="finger-exercise-root app-shell">
    <StageCanvas />

    <HomeView
      v-if="store.screen === 'home'"
      :vision-frame="visionFrame"
      :vision-status-text="visionStatusText"
      :attach-video="attachVideo"
      show-exit
      @exit="exitToCompanion"
      @start="startExercise"
      @toggle-demo="toggleDemoMode"
    />

    <ExerciseView
      v-else-if="store.screen === 'exercise'"
      :vision-frame="visionFrame"
      :vision-status-text="visionStatusText"
      :praise-banner="praiseBanner"
      :attach-video="attachVideo"
      @back="handleBackHome"
      @toggle-pause="handleTogglePause"
      @replay-step="handleReplayStep"
      @gentle-skip="handleGentleSkip"
      @simulate-match="handleSimulateMatch"
    />

    <SummaryView
      v-else
      @replay="startExercise"
      @home="handleBackHome"
    />
  </div>
</template>

<style scoped>
.app-shell {
  position: relative;
  width: 100vw;
  height: 100vh;
  overflow: hidden;
}
</style>
