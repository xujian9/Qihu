export type GestureId =
  | 'OPEN_PALM'
  | 'CLOSED_FIST'
  | 'ALTERNATE_WAVE'
  | 'THUMBS_UP'
  | 'VICTORY'
  | 'PINCH_OK'
  | 'FINGER_SPREAD'
  | 'BOTH_CLAP'

export type SongId = 'jasmine' | 'clouds' | 'sweet' | 'moon' | 'kangding' | 'farewell'
export type DifficultyMode = 'gentle' | 'lively'
export type AppScreen = 'home' | 'exercise' | 'summary'
export type CameraAngle = 'stage' | 'hands' | 'wide'
export type RobotEmotion = 'neutral' | 'happy' | 'cheer' | 'encourage' | 'blink'
export type GuidanceLevel = 0 | 1 | 2 | 3

export interface GestureSpec {
  id: GestureId
  name: string
  cueTitle: string
  cueDetail: string
  rehabBenefit: string
  jointGroup: string
  twoHandsPreferred: boolean
  voicePrompt: string
  encouragePrompt: string
  praisePrompt: string
  iconPath: string
}

export interface ExerciseStep {
  index: number
  gestureId: GestureId
  holdDurationMs: number
}

export interface SongSpec {
  id: SongId
  title: string
  subtitle: string
  eraLabel: string
  bpm: number
  rehabFocus: string
  accentColor: string
  flowerName: string
  steps: GestureId[]
}

export interface StepMetricRecord {
  stepIndex: number
  gestureId: GestureId
  gestureName: string
  jointGroup: string
  reactionLatencySec: number
  holdStabilityScore: number // 0 - 100
  symmetryScore: number // 0 - 100
  assisted: boolean
  completedAt: number
}

export interface SessionSummaryReport {
  songId: SongId
  songTitle: string
  difficulty: DifficultyMode
  completedSteps: number
  totalSteps: number
  totalDurationSec: number
  avgReactionLatencySec: number
  avgStabilityScore: number
  avgSymmetryScore: number
  fineMotorScore: number
  coordinationScore: number
  records: StepMetricRecord[]
  careAdvice: string
  finishedAt: string
}

export interface HandPoint {
  x: number
  y: number
  z: number
}

export interface TrackedHand {
  handedness: 'Left' | 'Right'
  landmarks: HandPoint[]
  confidence: number
}

export interface VisionFrameState {
  hands: TrackedHand[]
  detectedGesture: GestureId | null
  matchedTarget: boolean
  chargeProgress: number // 0..1
  jitterIndex: number // lower is steadier
  symmetryScore: number // 0..100
  fps: number
  isSimulated: boolean
}
