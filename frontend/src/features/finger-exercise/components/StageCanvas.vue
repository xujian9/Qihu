<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { TheaterStage } from '../engine/stage/TheaterStage'
import { useGameStore } from '../stores/gameStore'

const store = useGameStore()
const hostRef = ref<HTMLElement | null>(null)
let stage: TheaterStage | null = null

onMounted(() => {
  if (!hostRef.value) return
  stage = new TheaterStage(hostRef.value)
  syncStageState()
})

function syncStageState() {
  if (!stage) return
  if (store.screen === 'home') {
    stage.setMode('idle')
    stage.setCameraAngle('stage')
  } else if (store.screen === 'summary') {
    stage.setMode('celebrate')
    stage.setCameraAngle('wide')
  } else {
    stage.demonstrateGesture(store.currentGestureId, store.guidanceLevel >= 1)
    stage.setCameraAngle(store.cameraAngle)
  }
}

watch(
  () => [store.screen, store.currentGestureId, store.guidanceLevel],
  () => syncStageState(),
)

watch(
  () => store.cameraAngle,
  (angle) => {
    stage?.setCameraAngle(angle)
  },
)

watch(
  () => store.currentBeat,
  (beat) => {
    stage?.onBeat(beat % 4 === 0)
  },
)

watch(
  () => store.celebrationBurst,
  () => {
    stage?.triggerCelebration()
  },
)

onBeforeUnmount(() => {
  stage?.dispose()
  stage = null
})
</script>

<template>
  <div ref="hostRef" class="stage-canvas" aria-hidden="true" />
</template>

<style scoped>
.stage-canvas {
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: 0;
}
</style>
