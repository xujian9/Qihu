import type * as THREE from 'three'
import gsap from 'gsap'
import type { GestureId, RobotEmotion } from '../../types/game'
import type { ArmRig, FingerName, RobotModel } from './RobotModel'

interface HandPose {
  shoulder: [number, number, number]
  elbow: [number, number, number]
  wrist: [number, number, number]
  /** 每根手指弯曲程度 0(完全伸直) -> 1(完全握紧) */
  curl: Record<FingerName, number>
  /** 每根手指张开角增量（弧度） */
  spread?: Partial<Record<FingerName, number>>
}

const FINGER_NAMES: FingerName[] = ['thumb', 'index', 'middle', 'ring', 'pinky']

function makeUniformCurl(v: number): Record<FingerName, number> {
  return { thumb: v, index: v, middle: v, ring: v, pinky: v }
}

/**
 * 国风小熊猫领操员动态动作状态机
 * - 全部 8 种康复手势均带清晰的“跟随节拍循环动态示范”（不再僵硬定格！）
 * - 支持放慢示范速度、自然眨眼与欢呼庆祝
 */
export class RobotAnimator {
  private readonly model: RobotModel
  private mode: 'idle' | 'gesture' | 'celebrate' = 'idle'
  private targetGesture: GestureId = 'OPEN_PALM'
  private slowDemo = false
  private beatPulse = 0
  private blinkTimer = 0
  private nextBlinkAt = 3.0
  private isBlinking = false
  private baseEmotion: RobotEmotion = 'happy'
  private tweens: gsap.core.Tween[] = []

  constructor(model: RobotModel) {
    this.model = model
    this.applyWelcomePose(0)
  }

  setMode(mode: 'idle' | 'gesture' | 'celebrate') {
    this.mode = mode
    if (mode === 'idle') {
      this.baseEmotion = 'happy'
      this.model.setEmotion('happy')
      this.applyWelcomePose(0.55)
    } else if (mode === 'celebrate') {
      this.baseEmotion = 'cheer'
      this.model.setEmotion('cheer')
      this.applyCelebratePose()
    }
  }

  demonstrateGesture(gesture: GestureId, slow = false) {
    this.mode = 'gesture'
    this.targetGesture = gesture
    this.slowDemo = slow
    this.baseEmotion = slow ? 'encourage' : 'happy'
    this.model.setEmotion(this.baseEmotion)
    const { left, right } = this.getGesturePoses(gesture, 1)
    const duration = slow ? 0.9 : 0.5
    this.tweenArm(this.model.leftArm, left, -1, duration)
    this.tweenArm(this.model.rightArm, right, 1, duration)
  }

  triggerBeat(isDownbeat: boolean) {
    this.beatPulse = isDownbeat ? 1 : 0.55
  }

  triggerCelebration() {
    this.baseEmotion = 'cheer'
    this.model.setEmotion('cheer')
    this.applyCelebratePose()
    gsap.delayedCall(1.5, () => {
      if (this.mode === 'gesture') {
        this.baseEmotion = 'happy'
        this.model.setEmotion('happy')
      }
    })
  }

  update(dt: number, elapsed: number) {
    this.beatPulse = Math.max(0, this.beatPulse - dt * 2.8)
    this.model.pulseHeart(0.45 + this.beatPulse * 0.9)

    // 1. 躯干与圆滚滚头部随音乐欢快左右摇摆
    const swaySpeed = this.slowDemo ? 1.3 : 2.2
    const swayAmp = this.mode === 'celebrate' ? 0.1 : 0.055
    this.model.torso.rotation.z = Math.sin(elapsed * swaySpeed) * swayAmp
    this.model.torso.position.y = 0.2 + Math.abs(Math.sin(elapsed * swaySpeed)) * 0.04 + this.beatPulse * 0.025
    this.model.head.rotation.z = Math.sin(elapsed * swaySpeed - 0.4) * 0.07
    this.model.head.rotation.y = Math.sin(elapsed * 0.85) * 0.09

    // 2. 实时动态循环示范（让每一根手指和双臂都在清晰地“跟着做”！）
    if (this.mode === 'idle') {
      this.model.rightArm.wrist.rotation.z = Math.sin(elapsed * 4.2) * 0.34 - 0.12
      this.model.leftArm.wrist.rotation.z = Math.sin(elapsed * 2.1) * 0.08
    } else if (this.mode === 'gesture') {
      const cycleSpeed = this.slowDemo ? 1.55 : 2.6
      // 平滑的 0 -> 1 -> 0 示范波形（在目标动作顶峰多停留一小会儿方便老人看清）
      const raw = (Math.sin(elapsed * cycleSpeed) + 1) * 0.5
      const phase = Math.min(1, Math.max(0, raw * 1.35 - 0.15))
      const { left, right } = this.getGesturePoses(this.targetGesture, phase)
      this.lerpArm(this.model.leftArm, left, -1, Math.min(1, dt * 8))
      this.lerpArm(this.model.rightArm, right, 1, Math.min(1, dt * 8))
    }

    // 3. 自然眨眼
    this.blinkTimer += dt
    if (!this.isBlinking && this.blinkTimer >= this.nextBlinkAt) {
      this.isBlinking = true
      this.blinkTimer = 0
      this.model.setEmotion('blink')
    } else if (this.isBlinking && this.blinkTimer >= 0.15) {
      this.isBlinking = false
      this.blinkTimer = 0
      this.nextBlinkAt = 2.5 + Math.random() * 2.6
      this.model.setEmotion(this.baseEmotion)
    }
  }

  private applyWelcomePose(duration: number) {
    const left: HandPose = {
      shoulder: [-0.25, 0.12, 0.28],
      elbow: [0.35, 0, -0.08],
      wrist: [0.05, 0, 0],
      curl: makeUniformCurl(0.15),
    }
    const right: HandPose = {
      shoulder: [-1.05, -0.18, -0.4],
      elbow: [0.2, 0, 0.18],
      wrist: [0, 0, -0.1],
      curl: makeUniformCurl(0.02),
      spread: { index: -0.12, pinky: 0.16 },
    }
    this.tweenArm(this.model.leftArm, left, -1, duration)
    this.tweenArm(this.model.rightArm, right, 1, duration)
  }

  private applyCelebratePose() {
    const poseL: HandPose = {
      shoulder: [-1.42, 0.16, 0.48],
      elbow: [0.15, 0, -0.15],
      wrist: [0, 0, 0.12],
      curl: makeUniformCurl(0.02),
      spread: { thumb: -0.25, index: -0.16, ring: 0.12, pinky: 0.24 },
    }
    const poseR: HandPose = {
      shoulder: [-1.42, -0.16, -0.48],
      elbow: [0.15, 0, 0.15],
      wrist: [0, 0, -0.12],
      curl: makeUniformCurl(0.02),
      spread: { thumb: 0.25, index: 0.16, ring: -0.12, pinky: -0.24 },
    }
    this.tweenArm(this.model.leftArm, poseL, -1, 0.4)
    this.tweenArm(this.model.rightArm, poseR, 1, 0.4)
  }

  /**
   * phase ∈ [0, 1]：0 为准备放松态，1 为完整标准动作态，持续平滑循环示范
   */
  private getGesturePoses(gesture: GestureId, phase: number): { left: HandPose; right: HandPose } {
    const mirror = (pose: HandPose): HandPose => ({
      shoulder: [pose.shoulder[0], -pose.shoulder[1], -pose.shoulder[2]],
      elbow: [pose.elbow[0], -pose.elbow[1], -pose.elbow[2]],
      wrist: [pose.wrist[0], -pose.wrist[1], -pose.wrist[2]],
      curl: { ...pose.curl },
      spread: pose.spread
        ? Object.fromEntries(Object.entries(pose.spread).map(([k, v]) => [k, -(v ?? 0)]))
        : undefined,
    })

    const makeOpen = (openAmount: number): HandPose => ({
      shoulder: [-0.78 - openAmount * 0.12, 0.22, 0.34 + openAmount * 0.06],
      elbow: [0.16, 0, -0.14],
      wrist: [-0.08, 0.06, 0],
      curl: makeUniformCurl((1 - openAmount) * 0.65),
      spread: {
        thumb: -0.25 * openAmount,
        index: -0.14 * openAmount,
        ring: 0.12 * openAmount,
        pinky: 0.22 * openAmount,
      },
    })

    const makeFist = (gripAmount: number): HandPose => ({
      shoulder: [-0.82, 0.26, 0.32],
      elbow: [0.2, 0, -0.12],
      wrist: [0.06 * gripAmount, 0.08, 0],
      curl: makeUniformCurl(0.15 + gripAmount * 0.85),
    })

    switch (gesture) {
      case 'OPEN_PALM': {
        const p = makeOpen(phase)
        return { left: p, right: mirror(p) }
      }
      case 'CLOSED_FIST': {
        const p = makeFist(phase)
        return { left: p, right: mirror(p) }
      }
      case 'ALTERNATE_WAVE': {
        // 左右手交替一开一合！
        const left = makeOpen(phase)
        const right = mirror(makeOpen(1 - phase))
        return { left, right }
      }
      case 'THUMBS_UP': {
        const p: HandPose = {
          shoulder: [-0.84 - phase * 0.14, 0.26, 0.32],
          elbow: [0.16, 0, -0.12],
          wrist: [0, 0.55, -0.3 - phase * 0.12],
          curl: {
            thumb: 0.02,
            index: 0.25 + phase * 0.72,
            middle: 0.25 + phase * 0.72,
            ring: 0.25 + phase * 0.72,
            pinky: 0.25 + phase * 0.72,
          },
          spread: { thumb: -0.38 },
        }
        return { left: p, right: mirror(p) }
      }
      case 'VICTORY': {
        const scissor = 0.08 + phase * 0.24
        const p: HandPose = {
          shoulder: [-0.88 - phase * 0.08, 0.24, 0.34],
          elbow: [0.14, 0, -0.14],
          wrist: [-0.05, 0.08, 0],
          curl: { thumb: 0.88, index: 0.02, middle: 0.02, ring: 0.96, pinky: 0.96 },
          spread: { index: -scissor, middle: scissor },
        }
        return { left: p, right: mirror(p) }
      }
      case 'PINCH_OK': {
        const pinch = 0.25 + phase * 0.52
        const p: HandPose = {
          shoulder: [-0.86, 0.28, 0.3],
          elbow: [0.16, 0, -0.12],
          wrist: [-0.04, 0.16, 0],
          curl: { thumb: pinch * 0.85, index: pinch, middle: 0.04, ring: 0.06, pinky: 0.08 },
          spread: { middle: 0.08, ring: 0.18, pinky: 0.28 },
        }
        return { left: p, right: mirror(p) }
      }
      case 'FINGER_SPREAD': {
        const sp = 0.1 + phase * 0.9
        const p: HandPose = {
          shoulder: [-0.88, 0.22, 0.36 + phase * 0.08],
          elbow: [0.14, 0, -0.14],
          wrist: [-0.08, 0.05, (phase - 0.5) * 0.12],
          curl: makeUniformCurl(0.0),
          spread: {
            thumb: -0.45 * sp,
            index: -0.26 * sp,
            middle: 0,
            ring: 0.24 * sp,
            pinky: 0.42 * sp,
          },
        }
        return { left: p, right: mirror(p) }
      }
      case 'BOTH_CLAP': {
        // 双手有节奏地打开 -> 胸前合十轻拍！
        const p: HandPose = {
          shoulder: [-0.82, 0.32 + phase * 0.46, 0.28 - phase * 0.16],
          elbow: [0.22, 0, -0.12 + phase * 0.06],
          wrist: [0, 0.35 + phase * 0.45, 0],
          curl: makeUniformCurl(0.06),
        }
        return { left: p, right: mirror(p) }
      }
    }
  }

  private lerpArm(arm: ArmRig, pose: HandPose, side: -1 | 1, alpha: number) {
    const lerp = (a: number, b: number) => a + (b - a) * alpha
    arm.shoulder.rotation.set(
      lerp(arm.shoulder.rotation.x, pose.shoulder[0]),
      lerp(arm.shoulder.rotation.y, pose.shoulder[1]),
      lerp(arm.shoulder.rotation.z, pose.shoulder[2]),
    )
    arm.elbow.rotation.set(
      lerp(arm.elbow.rotation.x, pose.elbow[0]),
      lerp(arm.elbow.rotation.y, pose.elbow[1]),
      lerp(arm.elbow.rotation.z, pose.elbow[2]),
    )
    arm.wrist.rotation.set(
      lerp(arm.wrist.rotation.x, pose.wrist[0]),
      lerp(arm.wrist.rotation.y, pose.wrist[1]),
      lerp(arm.wrist.rotation.z, pose.wrist[2]),
    )

    const inward = -side
    const baseZ: Record<FingerName, number> = {
      thumb: -inward * 0.65,
      index: -inward * 0.08,
      middle: 0,
      ring: inward * 0.08,
      pinky: inward * 0.16,
    }

    for (const name of FINGER_NAMES) {
      const rig = arm.fingers[name]
      const c = pose.curl[name]
      const spreadOffset = pose.spread?.[name] ?? 0
      const targetBaseX = name === 'thumb' ? c * 0.92 : c * 1.48
      const targetTipX = name === 'thumb' ? c * 0.72 : c * 1.35
      const targetZ = baseZ[name] + spreadOffset

      rig.base.rotation.x = lerp(rig.base.rotation.x, targetBaseX)
      rig.base.rotation.z = lerp(rig.base.rotation.z, targetZ)
      rig.tip.rotation.x = lerp(rig.tip.rotation.x, targetTipX)
    }
  }

  private tweenArm(arm: ArmRig, pose: HandPose, side: -1 | 1, duration: number) {
    const ease = 'power2.out'
    const applyRot = (target: THREE.Euler, vals: [number, number, number]) => {
      if (duration <= 0) {
        target.set(vals[0], vals[1], vals[2])
        return
      }
      this.tweens.push(gsap.to(target, { x: vals[0], y: vals[1], z: vals[2], duration, ease, overwrite: 'auto' }))
    }

    applyRot(arm.shoulder.rotation, pose.shoulder)
    applyRot(arm.elbow.rotation, pose.elbow)
    applyRot(arm.wrist.rotation, pose.wrist)

    const inward = -side
    const baseZ: Record<FingerName, number> = {
      thumb: -inward * 0.65,
      index: -inward * 0.08,
      middle: 0,
      ring: inward * 0.08,
      pinky: inward * 0.16,
    }

    for (const name of FINGER_NAMES) {
      const rig = arm.fingers[name]
      const c = pose.curl[name]
      const spreadOffset = pose.spread?.[name] ?? 0
      const baseCurlX = name === 'thumb' ? c * 0.92 : c * 1.48
      const tipCurlX = name === 'thumb' ? c * 0.72 : c * 1.35
      const zAngle = baseZ[name] + spreadOffset

      if (duration <= 0) {
        rig.base.rotation.set(baseCurlX, 0, zAngle)
        rig.tip.rotation.x = tipCurlX
      } else {
        this.tweens.push(
          gsap.to(rig.base.rotation, { x: baseCurlX, z: zAngle, duration, ease, overwrite: 'auto' }),
          gsap.to(rig.tip.rotation, { x: tipCurlX, duration, ease, overwrite: 'auto' }),
        )
      }
    }
  }

  dispose() {
    this.tweens.forEach((t) => t.kill())
    this.tweens = []
  }
}
