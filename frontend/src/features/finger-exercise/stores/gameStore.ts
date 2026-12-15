import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { GESTURE_CATALOG, getSongById } from '../data/catalog'
import type {
  AppScreen,
  CameraAngle,
  DifficultyMode,
  GestureId,
  GuidanceLevel,
  SessionSummaryReport,
  SongId,
  StepMetricRecord,
} from '../types/game'

export const useGameStore = defineStore('game', () => {
  const screen = ref<AppScreen>('home')
  const selectedSongId = ref<SongId>('jasmine')
  const difficulty = ref<DifficultyMode>('gentle')
  const cameraAngle = ref<CameraAngle>('stage')
  const volume = ref<number>(0.78)
  const muted = ref<boolean>(false)
  const voiceEnabled = ref<boolean>(false)
  const devDemoMode = ref<boolean>(false)

  // 训练进行时状态
  const isPlaying = ref<boolean>(false)
  const isPaused = ref<boolean>(false)
  const currentStepIndex = ref<number>(0)
  const completedFlowerCount = ref<number>(0)
  const guidanceLevel = ref<GuidanceLevel>(0)
  const stepElapsedSec = ref<number>(0)
  const chargeProgress = ref<number>(0)
  const currentBeat = ref<number>(0)
  const celebrationBurst = ref<number>(0)

  // 康复指标采集
  const sessionStartMs = ref<number>(0)
  const stepStartMs = ref<number>(0)
  const stepJitterSamples = ref<number[]>([])
  const stepSymmetrySamples = ref<number[]>([])
  const records = ref<StepMetricRecord[]>([])
  const lastReport = ref<SessionSummaryReport | null>(null)

  const currentSong = computed(() => getSongById(selectedSongId.value))
  const totalSteps = computed(() => currentSong.value.steps.length)
  const currentGestureId = computed<GestureId>(
    () => currentSong.value.steps[Math.min(currentStepIndex.value, totalSteps.value - 1)] ?? 'OPEN_PALM',
  )
  const currentGesture = computed(() => GESTURE_CATALOG[currentGestureId.value])
  const effectiveBpm = computed(() =>
    difficulty.value === 'gentle'
      ? Math.max(62, currentSong.value.bpm - 8)
      : currentSong.value.bpm + 6,
  )
  const holdDurationMs = computed(() => (difficulty.value === 'gentle' ? 1150 : 1350))

  function startSession() {
    screen.value = 'exercise'
    isPlaying.value = true
    isPaused.value = false
    currentStepIndex.value = 0
    completedFlowerCount.value = 0
    guidanceLevel.value = 0
    stepElapsedSec.value = 0
    chargeProgress.value = 0
    cameraAngle.value = 'stage'
    records.value = []
    stepJitterSamples.value = []
    stepSymmetrySamples.value = []
    const now = performance.now()
    sessionStartMs.value = now
    stepStartMs.value = now
  }

  function recordVisionSample(jitter: number, symmetry: number) {
    if (!isPlaying.value || isPaused.value) return
    stepJitterSamples.value.push(jitter)
    if (symmetry > 0) stepSymmetrySamples.value.push(symmetry)
  }

  function completeCurrentStep(assisted = false) {
    const now = performance.now()
    const gesture = currentGesture.value
    const latency = Math.max(0.8, Math.round(((now - stepStartMs.value) / 1000) * 10) / 10)

    const avgJitter =
      stepJitterSamples.value.length > 0
        ? stepJitterSamples.value.reduce((a, b) => a + b, 0) / stepJitterSamples.value.length
        : 0.012
    const stabilityScore = Math.max(58, Math.min(99, Math.round(100 - avgJitter * 900)))

    const avgSymmetry =
      stepSymmetrySamples.value.length > 0
        ? Math.round(
            stepSymmetrySamples.value.reduce((a, b) => a + b, 0) /
              stepSymmetrySamples.value.length,
          )
        : 88

    records.value.push({
      stepIndex: currentStepIndex.value,
      gestureId: gesture.id,
      gestureName: gesture.name,
      jointGroup: gesture.jointGroup,
      reactionLatencySec: latency,
      holdStabilityScore: stabilityScore,
      symmetryScore: avgSymmetry,
      assisted,
      completedAt: Date.now(),
    })

    completedFlowerCount.value = Math.min(totalSteps.value, currentStepIndex.value + 1)
    celebrationBurst.value += 1
    chargeProgress.value = 0
    guidanceLevel.value = 0
    stepElapsedSec.value = 0
    stepJitterSamples.value = []
    stepSymmetrySamples.value = []
  }

  function advanceToNextStep(): boolean {
    if (currentStepIndex.value + 1 < totalSteps.value) {
      currentStepIndex.value += 1
      stepStartMs.value = performance.now()
      stepElapsedSec.value = 0
      guidanceLevel.value = 0
      chargeProgress.value = 0
      cameraAngle.value = 'stage'
      return true
    }
    finishSession()
    return false
  }

  function restartCurrentStep() {
    stepStartMs.value = performance.now()
    stepElapsedSec.value = 0
    guidanceLevel.value = 0
    chargeProgress.value = 0
    stepJitterSamples.value = []
    stepSymmetrySamples.value = []
  }

  function finishSession() {
    isPlaying.value = false
    isPaused.value = false
    const totalSec = Math.max(15, Math.round((performance.now() - sessionStartMs.value) / 1000))
    const list = records.value
    const count = Math.max(1, list.length)

    const avgReactionLatencySec =
      Math.round((list.reduce((sum, r) => sum + r.reactionLatencySec, 0) / count) * 10) / 10
    const avgStabilityScore = Math.round(
      list.reduce((sum, r) => sum + r.holdStabilityScore, 0) / count,
    )
    const avgSymmetryScore = Math.round(
      list.reduce((sum, r) => sum + r.symmetryScore, 0) / count,
    )
    const fineMotorIds: GestureId[] = ['PINCH_OK', 'VICTORY', 'THUMBS_UP']
    const fineRecords = list.filter((r) => fineMotorIds.includes(r.gestureId))
    const fineMotorScore = fineRecords.length
      ? Math.round(fineRecords.reduce((s, r) => s + r.holdStabilityScore, 0) / fineRecords.length)
      : Math.min(96, avgStabilityScore + 2)
    const coordinationScore = Math.round((avgSymmetryScore * 0.6 + avgStabilityScore * 0.4))

    const assistedCount = list.filter((r) => r.assisted).length
    let careAdvice =
      '本次训练整体流畅自然，手部关节舒展与节律响应表现优良。建议保持每日午后 10 分钟舒缓手指操，并配合温水泡手促进末梢循环。'
    if (assistedCount >= 2 || avgReactionLatencySec > 9.5) {
      careAdvice =
        '长辈在精细手指分离环节略需引导，建议优先选择《茉莉花》舒缓模式，先巩固手掌开合与握拳基础动作，再循序过渡到指尖对捏。'
    } else if (avgStabilityScore < 78) {
      careAdvice =
        '长辈手势保持阶段存在轻微抖动，建议在桌面垫软枕托住小臂后再进行动作，能明显提升稳定感与自信心。'
    }

    lastReport.value = {
      songId: currentSong.value.id,
      songTitle: currentSong.value.title,
      difficulty: difficulty.value,
      completedSteps: list.length,
      totalSteps: totalSteps.value,
      totalDurationSec: totalSec,
      avgReactionLatencySec,
      avgStabilityScore,
      avgSymmetryScore,
      fineMotorScore,
      coordinationScore,
      records: [...list],
      careAdvice,
      finishedAt: new Intl.DateTimeFormat('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      }).format(new Date()),
    }

    screen.value = 'summary'
  }

  function backToHome() {
    isPlaying.value = false
    isPaused.value = false
    screen.value = 'home'
    cameraAngle.value = 'stage'
  }

  return {
    screen,
    selectedSongId,
    difficulty,
    cameraAngle,
    volume,
    muted,
    voiceEnabled,
    devDemoMode,
    isPlaying,
    isPaused,
    currentStepIndex,
    completedFlowerCount,
    guidanceLevel,
    stepElapsedSec,
    chargeProgress,
    currentBeat,
    celebrationBurst,
    records,
    lastReport,
    currentSong,
    totalSteps,
    currentGestureId,
    currentGesture,
    effectiveBpm,
    holdDurationMs,
    startSession,
    recordVisionSample,
    completeCurrentStep,
    advanceToNextStep,
    restartCurrentStep,
    finishSession,
    backToHome,
  }
})
