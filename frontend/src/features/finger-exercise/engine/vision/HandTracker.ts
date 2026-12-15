import { FilesetResolver, HandLandmarker, type NormalizedLandmark } from '@mediapipe/tasks-vision'
import type { GestureId, HandPoint, TrackedHand, VisionFrameState } from '../../types/game'
import { HandLandmarkFilter } from './OneEuroFilter'
import { evaluateGestureMatch } from './gestureClassifier'

export const HAND_CONNECTIONS: Array<[number, number]> = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
]

export type VisionStatus = 'idle' | 'loading' | 'ready' | 'fallback' | 'error'

/**
 * 生成美观的合成 21 点手部骨架（用于无摄像头演示模式）
 */
function buildSimulatedHand(centerX: number, centerY: number, isFist: boolean, t: number): HandPoint[] {
  const sway = Math.sin(t * 2.5) * 0.012
  const wrist: HandPoint = { x: centerX + sway, y: centerY + 0.16, z: 0 }
  const spread = isFist ? 0.035 : 0.085
  const lenScale = isFist ? 0.36 : 1.0

  const mkChain = (dx: number, baseH: number, len: number): HandPoint[] => {
    const mcp = { x: wrist.x + dx * 0.85, y: wrist.y - baseH, z: 0 }
    const pip = { x: mcp.x + dx * 0.15, y: mcp.y - len * 0.42 * lenScale, z: 0 }
    const dip = { x: pip.x + dx * 0.1, y: pip.y - len * 0.32 * lenScale, z: 0 }
    const tip = { x: dip.x + dx * 0.08, y: dip.y - len * 0.26 * lenScale, z: 0 }
    return [mcp, pip, dip, tip]
  }

  const thumb = mkChain(-spread * 1.15, 0.05, 0.14)
  const index = mkChain(-spread * 0.55, 0.13, 0.18)
  const middle = mkChain(0, 0.145, 0.2)
  const ring = mkChain(spread * 0.52, 0.135, 0.185)
  const pinky = mkChain(spread * 0.98, 0.115, 0.15)

  return [wrist, ...thumb, ...index, ...middle, ...ring, ...pinky]
}

/**
 * MediaPipe 双手抗抖识别引擎 + 0.8s 平滑充能状态机 + 无摄像头演示模拟器
 */
export class HandTracker {
  private landmarker: HandLandmarker | null = null
  private landmarkerPromise: Promise<void> | null = null
  private stream: MediaStream | null = null
  private videoEl: HTMLVideoElement | null = null
  private rafId = 0
  private running = false
  private lastVideoTime = -1

  private filters: [HandLandmarkFilter, HandLandmarkFilter] = [
    new HandLandmarkFilter(),
    new HandLandmarkFilter(),
  ]

  private status: VisionStatus = 'idle'
  private statusMessage = '等待开启摄像头'
  private targetGesture: GestureId = 'OPEN_PALM'
  private holdDurationMs = 800
  private lenientMode = false
  private chargeMs = 0
  private completedCurrent = false

  // 无摄像头模拟演示状态
  private demoMode = false
  private simHoldActive = false
  private lastFrameTime = performance.now()
  private fpsSmooth = 30

  private onFrame?: (frame: VisionFrameState) => void
  private onChargeComplete?: (assisted: boolean) => void
  private onStatusChange?: (status: VisionStatus, message: string) => void

  constructor(callbacks: {
    onFrame?: (frame: VisionFrameState) => void
    onChargeComplete?: (assisted: boolean) => void
    onStatusChange?: (status: VisionStatus, message: string) => void
  }) {
    this.onFrame = callbacks.onFrame
    this.onChargeComplete = callbacks.onChargeComplete
    this.onStatusChange = callbacks.onStatusChange
  }

  setTarget(gesture: GestureId, holdDurationMs: number) {
    this.targetGesture = gesture
    this.holdDurationMs = holdDurationMs
    this.chargeMs = 0
    this.completedCurrent = false
    this.lenientMode = false
  }

  setLenient(lenient: boolean) {
    this.lenientMode = lenient
  }

  setDemoMode(enabled: boolean) {
    this.demoMode = enabled
    if (enabled) {
      this.setStatus('fallback', '无摄像头演示模式已就绪')
      if (!this.running) {
        this.running = true
        this.lastFrameTime = performance.now()
        this.loop()
      }
    }
  }

  /**
   * 演示模式：一键模拟标准手势并走完 0% -> 100% 完整充能动画
   */
  triggerSimulatedMatch() {
    this.demoMode = true
    this.simHoldActive = true
    if (!this.running) {
      this.running = true
      this.lastFrameTime = performance.now()
      this.loop()
    }
  }

  stopSimulatedMatch() {
    this.simHoldActive = false
  }

  async attachVideo(videoEl: HTMLVideoElement): Promise<boolean> {
    this.videoEl = videoEl
    this.lastVideoTime = -1
    if (this.demoMode) {
      this.setStatus('fallback', '无摄像头演示模式已就绪')
      if (!this.running) {
        this.running = true
        this.lastFrameTime = performance.now()
        this.loop()
      }
      return true
    }

    try {
      // 若已有活跃摄像头流，直接复用（避免从大厅切到主舞台时闪烁或重复申请权限）
      if (!this.stream || this.stream.getTracks().every((t) => t.readyState === 'ended')) {
        this.setStatus('loading', '正在打开摄像头…')
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error('当前浏览器不支持摄像头接口')
        }
        this.stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
          audio: false,
        })
      }

      videoEl.srcObject = this.stream
      await videoEl.play()

      if (!this.landmarker) {
        this.setStatus('loading', '正在加载本地手势模型…')
        await this.initLandmarker()
      }

      this.setStatus('ready', '双手感知已就绪')
      if (!this.running) {
        this.running = true
        this.lastFrameTime = performance.now()
        this.loop()
      }
      return true
    } catch (err) {
      const msg = err instanceof Error ? err.message : '摄像头未就绪'
      this.demoMode = true
      this.setStatus('fallback', `已切换演示模式（${msg}）`)
      if (!this.running) {
        this.running = true
        this.lastFrameTime = performance.now()
        this.loop()
      }
      return false
    }
  }

  private async initLandmarker() {
    if (this.landmarker) return
    if (this.landmarkerPromise) {
      await this.landmarkerPromise
      return
    }
    this.landmarkerPromise = (async () => {
      const vision = await FilesetResolver.forVisionTasks('/mediapipe/wasm')
      const baseOptions = {
        modelAssetPath: '/mediapipe/hand_landmarker.task',
      }
      try {
        this.landmarker = await HandLandmarker.createFromOptions(vision, {
          baseOptions: { ...baseOptions, delegate: 'GPU' },
          runningMode: 'VIDEO',
          numHands: 2,
          minHandDetectionConfidence: 0.4,
          minHandPresenceConfidence: 0.4,
          minTrackingConfidence: 0.4,
        })
      } catch {
        // 部分核显/浏览器不支持 GPU delegate，自动无缝降级到 CPU
        this.landmarker = await HandLandmarker.createFromOptions(vision, {
          baseOptions: { ...baseOptions, delegate: 'CPU' },
          runningMode: 'VIDEO',
          numHands: 2,
          minHandDetectionConfidence: 0.4,
          minHandPresenceConfidence: 0.4,
          minTrackingConfidence: 0.4,
        })
      }
    })()

    try {
      await this.landmarkerPromise
    } finally {
      this.landmarkerPromise = null
    }
  }

  private setStatus(status: VisionStatus, message: string) {
    this.status = status
    this.statusMessage = message
    this.onStatusChange?.(status, message)
  }

  getStatus() {
    return { status: this.status, message: this.statusMessage }
  }

  private loop = () => {
    if (!this.running) return
    this.rafId = requestAnimationFrame(this.loop)

    const now = performance.now()
    const dtMs = Math.min(80, Math.max(8, now - this.lastFrameTime))
    const dtSec = dtMs / 1000
    this.lastFrameTime = now
    this.fpsSmooth = this.fpsSmooth * 0.9 + (1000 / dtMs) * 0.1

    let hands: TrackedHand[] = []
    let jitter = 0.008
    let matched = false
    let detected: GestureId | null = null
    let symmetryScore = 92

    if (this.demoMode || !this.landmarker || !this.videoEl || this.videoEl.readyState < 2) {
      const t = now / 1000
      const isFist = this.targetGesture === 'CLOSED_FIST'
      hands = [
        { handedness: 'Left', landmarks: buildSimulatedHand(0.32, 0.58, isFist, t), confidence: 0.98 },
        {
          handedness: 'Right',
          landmarks: buildSimulatedHand(
            0.68,
            0.58,
            isFist || this.targetGesture === 'ALTERNATE_WAVE',
            t + 0.6,
          ),
          confidence: 0.98,
        },
      ]
      matched = this.simHoldActive
      detected = this.simHoldActive ? this.targetGesture : 'OPEN_PALM'
      jitter = 0.006 + Math.abs(Math.sin(t * 3)) * 0.004
      symmetryScore = 94
    } else {
      if (this.videoEl.currentTime === this.lastVideoTime) {
        return
      }
      this.lastVideoTime = this.videoEl.currentTime
      const result = this.landmarker.detectForVideo(this.videoEl, now)
      const rawHands = result.landmarks || []
      let jitterSum = 0

      hands = rawHands.slice(0, 2).map((lm: NormalizedLandmark[], idx: number) => {
        const { smoothed, jitter: handJitter } = this.filters[idx].apply(lm, dtSec)
        jitterSum += handJitter
        const rawLabel = result.handednesses?.[idx]?.[0]?.categoryName
        return {
          handedness: rawLabel === 'Left' ? 'Left' : 'Right',
          landmarks: smoothed,
          confidence: result.handednesses?.[idx]?.[0]?.score ?? 0.9,
        }
      })

      if (hands.length < 2) this.filters[1].reset()
      if (hands.length === 0) this.filters[0].reset()

      jitter = hands.length > 0 ? jitterSum / hands.length : 0
      const evalRes = evaluateGestureMatch(hands, this.targetGesture, this.lenientMode)
      matched = evalRes.matched
      detected = evalRes.detected
      symmetryScore = evalRes.symmetryScore
    }

    // 0% -> 100% 平滑充能与柔和回落（适老防抖：短暂丢失不瞬间清零）
    if (!this.completedCurrent) {
      if (matched) {
        this.chargeMs = Math.min(this.holdDurationMs, this.chargeMs + dtMs)
      } else {
        this.chargeMs = Math.max(0, this.chargeMs - dtMs * 0.55)
      }
      if (this.chargeMs >= this.holdDurationMs) {
        this.completedCurrent = true
        this.simHoldActive = false
        this.onChargeComplete?.(this.lenientMode)
      }
    }

    this.onFrame?.({
      hands,
      detectedGesture: detected,
      matchedTarget: matched,
      chargeProgress: Math.min(1, this.chargeMs / Math.max(1, this.holdDurationMs)),
      jitterIndex: jitter,
      symmetryScore,
      fps: Math.round(this.fpsSmooth),
      isSimulated: this.demoMode,
    })
  }

  dispose() {
    this.running = false
    cancelAnimationFrame(this.rafId)
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop())
      this.stream = null
    }
    if (this.landmarker) {
      this.landmarker.close()
      this.landmarker = null
    }
    this.videoEl = null
  }
}
