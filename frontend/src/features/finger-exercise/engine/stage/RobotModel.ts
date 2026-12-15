import * as THREE from 'three'
import type { RobotEmotion } from '../../types/game'

export type FingerName = 'thumb' | 'index' | 'middle' | 'ring' | 'pinky'

export interface FingerRig {
  base: THREE.Group
  tip: THREE.Group
}

export interface ArmRig {
  shoulder: THREE.Group
  elbow: THREE.Group
  wrist: THREE.Group
  fingers: Record<FingerName, FingerRig>
}

/**
 * 现代高端极简伴侣机器人（栖护 Neo — 对标大白 × EVE 温润白瓷工业美学）
 * - 克制三色：哑光象牙白瓷 × 深空黑曜石全曲面玻璃面罩 × 极细拉丝香槟金
 * - 彻底摒弃大红领结、头顶天线、杂乱橘色色块，线条流畅现代、高级耐看
 * - 悬浮水滴流线躯干 + 清晰白瓷仿生五指
 */
export class RobotModel {
  readonly root = new THREE.Group()
  readonly torso = new THREE.Group()
  readonly head = new THREE.Group()
  readonly leftArm: ArmRig
  readonly rightArm: ArmRig

  private readonly faceCanvas: HTMLCanvasElement
  private readonly faceCtx: CanvasRenderingContext2D
  private readonly faceTexture: THREE.CanvasTexture
  private readonly coreGlowMat: THREE.MeshStandardMaterial
  private readonly haloMat: THREE.MeshBasicMaterial
  private readonly disposableGeometries: THREE.BufferGeometry[] = []
  private readonly disposableMaterials: THREE.Material[] = []

  private currentEmotion: RobotEmotion | null = null

  constructor() {
    this.faceCanvas = document.createElement('canvas')
    this.faceCanvas.width = 512
    this.faceCanvas.height = 320
    this.faceCtx = this.faceCanvas.getContext('2d')!
    this.faceTexture = new THREE.CanvasTexture(this.faceCanvas)
    this.faceTexture.colorSpace = THREE.SRGBColorSpace

    // 1. 哑光象牙白瓷（高级苹果/大白式温润质感）
    const ivoryMat = this.trackMat(
      new THREE.MeshPhysicalMaterial({
        color: 0xf9f5ee,
        roughness: 0.28,
        metalness: 0.02,
        clearcoat: 0.65,
        clearcoatRoughness: 0.22,
      }),
    )
    // 2. 极细拉丝香槟金（唯一金属点缀）
    const champagneMat = this.trackMat(
      new THREE.MeshStandardMaterial({
        color: 0xdcc08c,
        roughness: 0.3,
        metalness: 0.82,
      }),
    )
    // 3. 温润浅灰瓷关节（极度干净协调）
    const softJointMat = this.trackMat(
      new THREE.MeshStandardMaterial({
        color: 0xd8d0c5,
        roughness: 0.42,
        metalness: 0.18,
      }),
    )
    // 4. 黑曜石曲面玻璃面罩
    const obsidianMat = this.trackMat(
      new THREE.MeshPhysicalMaterial({
        color: 0x111216,
        roughness: 0.08,
        metalness: 0.15,
        clearcoat: 1.0,
        clearcoatRoughness: 0.05,
      }),
    )
    const faceScreenMat = this.trackMat(
      new THREE.MeshBasicMaterial({
        map: this.faceTexture,
      }),
    )
    // 5. 极简柔和暖白核心光环
    this.coreGlowMat = this.trackMat(
      new THREE.MeshStandardMaterial({
        color: 0xfff3d4,
        emissive: 0xf4c46a,
        emissiveIntensity: 0.85,
        roughness: 0.2,
      }),
    )
    this.haloMat = this.trackMat(
      new THREE.MeshBasicMaterial({
        color: 0xffdfa0,
        transparent: true,
        opacity: 0.28,
        side: THREE.DoubleSide,
        depthWrite: false,
      }),
    )

    // 底部柔和悬浮光晕（取代笨重机械底座，瞬间高级轻盈）
    const floorHalo = new THREE.Mesh(this.trackGeo(new THREE.RingGeometry(0.24, 0.54, 48)), this.haloMat)
    floorHalo.rotation.x = -Math.PI / 2
    floorHalo.position.y = 0.025
    this.root.add(floorHalo)

    // 躯干层级（轻盈悬浮感）
    this.torso.position.y = 0.28
    this.root.add(this.torso)

    // 流线水滴/鹅卵石形现代躯干（大白 + EVE 柔和曲线）
    const bodyGeo = this.trackGeo(new THREE.SphereGeometry(0.46, 40, 32))
    const bodyMesh = new THREE.Mesh(bodyGeo, ivoryMat)
    bodyMesh.scale.set(0.98, 1.28, 0.88)
    bodyMesh.position.y = 0.62
    bodyMesh.castShadow = true
    bodyMesh.receiveShadow = true
    this.torso.add(bodyMesh)

    // 胸前极简细光环（随节拍柔和呼吸）
    const chestRing = new THREE.Mesh(
      this.trackGeo(new THREE.TorusGeometry(0.11, 0.014, 14, 40)),
      this.coreGlowMat,
    )
    chestRing.position.set(0, 0.74, 0.405)
    this.torso.add(chestRing)

    // 颈部隐形柔和过渡环
    const neckMesh = new THREE.Mesh(
      this.trackGeo(new THREE.CylinderGeometry(0.15, 0.19, 0.12, 28)),
      softJointMat,
    )
    neckMesh.position.y = 1.2
    this.torso.add(neckMesh)

    // 头部层级（简洁饱满太空舱蛋形，彻底去掉天线与大耳罩）
    this.head.position.y = 1.3
    this.torso.add(this.head)

    const headMesh = new THREE.Mesh(this.trackGeo(new THREE.SphereGeometry(0.46, 40, 32)), ivoryMat)
    headMesh.scale.set(1.18, 0.94, 0.98)
    headMesh.position.y = 0.36
    headMesh.castShadow = true
    this.head.add(headMesh)

    // 头部两侧极简贴合式拉丝香槟金细声学环
    for (const side of [-1, 1]) {
      const earRing = new THREE.Mesh(
        this.trackGeo(new THREE.TorusGeometry(0.115, 0.015, 12, 32)),
        champagneMat,
      )
      earRing.rotation.y = Math.PI / 2
      earRing.position.set(side * 0.54, 0.36, 0.02)
      this.head.add(earRing)
    }

    // 更大、更饱满的流光黑曜石曲面面罩
    const visor = new THREE.Mesh(
      this.trackGeo(new THREE.CapsuleGeometry(0.255, 0.36, 18, 32)),
      obsidianMat,
    )
    visor.rotation.z = Math.PI / 2
    visor.scale.set(1, 1, 0.44)
    visor.position.set(0, 0.36, 0.38)
    this.head.add(visor)

    const screen = new THREE.Mesh(this.trackGeo(new THREE.PlaneGeometry(0.6, 0.34)), faceScreenMat)
    screen.position.set(0, 0.36, 0.495)
    this.head.add(screen)

    // 左右极简流线白瓷手臂 + 清晰仿生五指
    this.leftArm = this.buildArm(-1, ivoryMat, champagneMat, softJointMat)
    this.rightArm = this.buildArm(1, ivoryMat, champagneMat, softJointMat)
    this.torso.add(this.leftArm.shoulder)
    this.torso.add(this.rightArm.shoulder)

    this.setEmotion('happy')
  }

  private buildArm(
    side: -1 | 1,
    ivoryMat: THREE.Material,
    champagneMat: THREE.Material,
    softJointMat: THREE.Material,
  ): ArmRig {
    const shoulder = new THREE.Group()
    shoulder.position.set(side * 0.56, 0.98, 0.06)

    const shoulderBall = new THREE.Mesh(this.trackGeo(new THREE.SphereGeometry(0.11, 22, 18)), softJointMat)
    shoulder.add(shoulderBall)

    const upperArm = new THREE.Mesh(this.trackGeo(new THREE.CapsuleGeometry(0.082, 0.3, 12, 20)), ivoryMat)
    upperArm.position.set(0, -0.22, 0)
    upperArm.castShadow = true
    shoulder.add(upperArm)

    const elbow = new THREE.Group()
    elbow.position.set(0, -0.44, 0)
    shoulder.add(elbow)

    const elbowBall = new THREE.Mesh(this.trackGeo(new THREE.SphereGeometry(0.078, 18, 16)), softJointMat)
    elbow.add(elbowBall)

    const forearm = new THREE.Mesh(this.trackGeo(new THREE.CapsuleGeometry(0.08, 0.32, 12, 20)), ivoryMat)
    forearm.position.set(0, 0.23, 0)
    forearm.castShadow = true
    elbow.add(forearm)

    // 极细拉丝香槟金腕环
    const cuff = new THREE.Mesh(this.trackGeo(new THREE.TorusGeometry(0.084, 0.012, 12, 28)), champagneMat)
    cuff.rotation.x = Math.PI / 2
    cuff.position.set(0, 0.43, 0)
    elbow.add(cuff)

    // 纯净象牙白瓷圆润手掌（无多余色块，干净高端）
    const wrist = new THREE.Group()
    wrist.position.set(0, 0.48, 0)
    elbow.add(wrist)

    const palm = new THREE.Mesh(this.trackGeo(new THREE.SphereGeometry(0.175, 28, 22)), ivoryMat)
    palm.scale.set(0.95, 0.92, 0.36)
    palm.position.set(0, 0.145, 0)
    palm.castShadow = true
    wrist.add(palm)

    // 手心极细柔和发光圆环（科技温情焦点）
    const palmRing = new THREE.Mesh(this.trackGeo(new THREE.TorusGeometry(0.056, 0.008, 10, 28)), this.coreGlowMat)
    palmRing.position.set(0, 0.145, 0.064)
    wrist.add(palmRing)

    const makeFinger = (
      x: number,
      y: number,
      length1: number,
      length2: number,
      radius: number,
      zRot = 0,
    ): FingerRig => {
      const base = new THREE.Group()
      base.position.set(x, y, 0.006)
      base.rotation.z = zRot
      wrist.add(base)

      const knuckle = new THREE.Mesh(this.trackGeo(new THREE.SphereGeometry(radius * 0.92, 12, 10)), softJointMat)
      base.add(knuckle)

      const seg1 = new THREE.Mesh(
        this.trackGeo(new THREE.CapsuleGeometry(radius, length1, 10, 14)),
        ivoryMat,
      )
      seg1.position.y = length1 * 0.5 + radius * 0.45
      seg1.castShadow = true
      base.add(seg1)

      const tip = new THREE.Group()
      tip.position.y = length1 + radius * 0.78
      base.add(tip)

      const midJoint = new THREE.Mesh(this.trackGeo(new THREE.SphereGeometry(radius * 0.88, 12, 10)), champagneMat)
      tip.add(midJoint)

      const seg2 = new THREE.Mesh(
        this.trackGeo(new THREE.CapsuleGeometry(radius * 0.9, length2, 10, 14)),
        ivoryMat,
      )
      seg2.position.y = length2 * 0.5 + radius * 0.28
      seg2.castShadow = true
      tip.add(seg2)

      return { base, tip }
    }

    const inward = -side
    const fingers: Record<FingerName, FingerRig> = {
      thumb: makeFinger(inward * 0.165, 0.11, 0.098, 0.082, 0.036, -inward * 0.65),
      index: makeFinger(inward * 0.102, 0.275, 0.125, 0.098, 0.031, -inward * 0.08),
      middle: makeFinger(inward * 0.028, 0.292, 0.142, 0.11, 0.032, 0),
      ring: makeFinger(-inward * 0.048, 0.276, 0.125, 0.098, 0.03, inward * 0.08),
      pinky: makeFinger(-inward * 0.116, 0.248, 0.098, 0.082, 0.027, inward * 0.16),
    }

    return { shoulder, elbow, wrist, fingers }
  }

  pulseHeart(intensity: number) {
    this.coreGlowMat.emissiveIntensity = 0.5 + intensity * 0.75
    this.haloMat.opacity = 0.22 + intensity * 0.16
  }

  setEmotion(emotion: RobotEmotion) {
    if (this.currentEmotion === emotion && emotion !== 'blink') return
    this.currentEmotion = emotion

    const ctx = this.faceCtx
    const w = this.faceCanvas.width
    const h = this.faceCanvas.height

    // 纯粹深邃黑曜石屏
    ctx.fillStyle = '#0e0f13'
    ctx.fillRect(0, 0, w, h)

    // 极柔和暖琥珀微光眼眸（EVE 质感）
    ctx.strokeStyle = '#ffebc2'
    ctx.fillStyle = '#ffebc2'
    ctx.lineCap = 'round'
    ctx.shadowColor = '#f5c469'
    ctx.shadowBlur = 24

    const leftX = 166
    const rightX = w - 166
    const eyeY = 148

    if (emotion === 'blink') {
      ctx.lineWidth = 10
      for (const ex of [leftX, rightX]) {
        ctx.beginPath()
        ctx.moveTo(ex - 38, eyeY)
        ctx.lineTo(ex + 38, eyeY)
        ctx.stroke()
      }
    } else if (emotion === 'cheer') {
      ctx.lineWidth = 13
      for (const ex of [leftX, rightX]) {
        ctx.beginPath()
        ctx.arc(ex, eyeY + 12, 36, Math.PI * 1.14, Math.PI * 1.86)
        ctx.stroke()
      }
    } else if (emotion === 'happy') {
      // 柔和微弧弯眼（像 EVE 微笑时的温柔光弧）
      ctx.lineWidth = 12
      for (const ex of [leftX, rightX]) {
        ctx.beginPath()
        ctx.arc(ex, eyeY + 14, 34, Math.PI * 1.16, Math.PI * 1.84)
        ctx.stroke()
      }
    } else {
      // 温润椭圆光眼（极简高端，不画夸张卡通大嘴）
      for (const ex of [leftX, rightX]) {
        ctx.beginPath()
        ctx.ellipse(ex, eyeY, 26, 34, 0, 0, Math.PI * 2)
        ctx.fill()
      }
    }

    // 极轻一抹微笑光弧
    if (emotion !== 'blink') {
      ctx.lineWidth = 8
      ctx.beginPath()
      ctx.arc(w / 2, 196, 28, 0.16 * Math.PI, 0.84 * Math.PI)
      ctx.stroke()
    }

    ctx.shadowBlur = 0
    this.faceTexture.needsUpdate = true
  }

  private trackGeo<T extends THREE.BufferGeometry>(geo: T): T {
    this.disposableGeometries.push(geo)
    return geo
  }

  private trackMat<T extends THREE.Material>(mat: T): T {
    this.disposableMaterials.push(mat)
    return mat
  }

  dispose() {
    this.faceTexture.dispose()
    this.disposableGeometries.forEach((g) => g.dispose())
    this.disposableMaterials.forEach((m) => m.dispose())
  }
}
