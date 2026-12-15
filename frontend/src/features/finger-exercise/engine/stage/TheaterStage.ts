import * as THREE from 'three'
import gsap from 'gsap'
import type { CameraAngle, GestureId } from '../../types/game'
import {
  createDustTexture,
  createNoteSpriteTexture,
  createStageRugTexture,
  createTheaterBackdropTexture,
  createWarmWoodTextures,
  type WoodTextureSet,
} from './textures'
import { RobotModel } from './RobotModel'
import { RobotAnimator } from './RobotAnimator'

interface FloatingParticle {
  sprite: THREE.Sprite
  vy: number
  vx: number
  phase: number
  life: number
  maxLife: number
}

/**
 * 比赛级 Three.js 复古暖光东方剧场 3D 舞台引擎
 * - 暖金东方云纹渐变天幕 + 19 颗拱门走马暖灯 + 复古花纹圆地毯
 * - 真实丝绒 Sheen 光泽动态幕布 + 金色束腰滚边
 * - 暖金体积聚光灯锥体 + 上升微尘 + 飘落花瓣 + 节拍发光音符 + 庆祝礼花
 */
export class TheaterStage {
  private readonly container: HTMLElement
  private readonly renderer: THREE.WebGLRenderer
  private readonly scene: THREE.Scene
  private readonly camera: THREE.PerspectiveCamera
  private readonly robot: RobotModel
  private readonly animator: RobotAnimator

  private readonly woodTextures: WoodTextureSet
  private readonly backdropTex: THREE.CanvasTexture
  private readonly rugTex: THREE.CanvasTexture
  private readonly noteTextures: THREE.CanvasTexture[]
  private readonly dustTexture: THREE.CanvasTexture

  private readonly spotlight: THREE.SpotLight
  private readonly coneMat: THREE.MeshBasicMaterial
  private readonly archBulbMats: THREE.MeshStandardMaterial[] = []
  private readonly curtains: Array<{ mesh: THREE.Mesh; basePos: Float32Array; side: number }> = []
  private readonly dustPoints: THREE.Points
  private readonly dustBaseY: Float32Array
  private readonly notes: FloatingParticle[] = []
  private readonly celebrationParticles: FloatingParticle[] = []

  private readonly disposables: Array<{ dispose: () => void }> = []
  private readonly resizeObserver: ResizeObserver
  private readonly cameraTarget = new THREE.Vector3(0, 1.24, 0.1)

  private rafId = 0
  private lastTime = performance.now()
  private elapsed = 0
  private disposed = false

  constructor(container: HTMLElement) {
    this.container = container

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' })
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    this.renderer.setSize(container.clientWidth || window.innerWidth, container.clientHeight || window.innerHeight)
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 1.24
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    container.appendChild(this.renderer.domElement)

    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color(0x28130d)
    this.scene.fog = new THREE.FogExp2(0x28130d, 0.038)

    const aspect = (container.clientWidth || window.innerWidth) / Math.max(1, container.clientHeight || window.innerHeight)
    this.camera = new THREE.PerspectiveCamera(38, aspect, 0.1, 48)
    this.camera.position.set(0, 1.88, 5.95)
    this.camera.lookAt(this.cameraTarget)

    // 电影级多层次暖光布光
    this.scene.add(new THREE.AmbientLight(0xffe8cb, 0.65))
    this.scene.add(new THREE.HemisphereLight(0xffe4b8, 0x4b2214, 0.68))

    this.spotlight = new THREE.SpotLight(0xffd287, 48, 20, Math.PI / 4.0, 0.55, 1.35)
    this.spotlight.position.set(0, 6.4, 2.2)
    this.spotlight.target.position.set(0, 1.0, 0.1)
    this.spotlight.castShadow = true
    this.spotlight.shadow.mapSize.set(1024, 1024)
    this.spotlight.shadow.bias = -0.0005
    this.scene.add(this.spotlight)
    this.scene.add(this.spotlight.target)

    const warmRimL = new THREE.PointLight(0xff924c, 12, 12)
    warmRimL.position.set(-3.1, 2.7, -1.2)
    this.scene.add(warmRimL)

    const warmRimR = new THREE.PointLight(0xffcf73, 12, 12)
    warmRimR.position.set(3.1, 2.5, 1.8)
    this.scene.add(warmRimR)

    // 1. 高清 PBR 暖红木地板 + 居中复古花纹绒面圆毯
    this.woodTextures = createWarmWoodTextures()
    const floor = new THREE.Mesh(
      this.track(new THREE.CylinderGeometry(6.2, 6.4, 0.4, 64)),
      this.track(
        new THREE.MeshStandardMaterial({
          map: this.woodTextures.map,
          roughnessMap: this.woodTextures.roughnessMap,
          roughness: 0.45,
          metalness: 0.1,
        }),
      ),
    )
    floor.position.y = -0.2
    floor.receiveShadow = true
    this.scene.add(floor)

    this.rugTex = createStageRugTexture()
    const rug = new THREE.Mesh(
      this.track(new THREE.CircleGeometry(1.75, 48)),
      this.track(
        new THREE.MeshStandardMaterial({
          map: this.rugTex,
          roughness: 0.85,
          metalness: 0.04,
        }),
      ),
    )
    rug.rotation.x = -Math.PI / 2
    rug.position.set(0, 0.012, 0.2)
    rug.receiveShadow = true
    this.scene.add(rug)

    // 舞台前景暖金弧形脚灯带
    const footTrim = new THREE.Mesh(
      this.track(new THREE.TorusGeometry(4.5, 0.045, 14, 72, Math.PI)),
      this.track(
        new THREE.MeshStandardMaterial({
          color: 0xf7c765,
          emissive: 0xd97706,
          emissiveIntensity: 0.9,
          roughness: 0.25,
          metalness: 0.78,
        }),
      ),
    )
    footTrim.rotation.x = Math.PI / 2
    footTrim.position.set(0, 0.03, 0.45)
    this.scene.add(footTrim)

    // 2. 暖金东方云纹渐变天幕 + 19 颗复古走马灯拱门
    this.backdropTex = createTheaterBackdropTexture()
    const backWall = new THREE.Mesh(
      this.track(new THREE.PlaneGeometry(15, 7.6)),
      this.track(new THREE.MeshBasicMaterial({ map: this.backdropTex })),
    )
    backWall.position.set(0, 3.2, -3.4)
    this.scene.add(backWall)

    const archRadius = 2.85
    const archMat = this.track(
      new THREE.MeshStandardMaterial({
        color: 0xf5c866,
        emissive: 0x9c4c0e,
        emissiveIntensity: 0.45,
        roughness: 0.26,
        metalness: 0.82,
      }),
    )
    const arch = new THREE.Mesh(this.track(new THREE.TorusGeometry(archRadius, 0.07, 16, 72, Math.PI)), archMat)
    arch.position.set(0, 0.75, -2.9)
    this.scene.add(arch)

    // 沿拱门镶嵌 19 颗发光暖金复古剧场灯泡
    const bulbGeo = this.track(new THREE.SphereGeometry(0.068, 14, 12))
    const bulbCount = 19
    for (let i = 0; i < bulbCount; i++) {
      const angle = (i / (bulbCount - 1)) * Math.PI
      const mat = this.track(
        new THREE.MeshStandardMaterial({
          color: 0xfff5d6,
          emissive: 0xffb84d,
          emissiveIntensity: i % 2 === 0 ? 1.5 : 0.9,
          roughness: 0.2,
        }),
      )
      this.archBulbMats.push(mat)
      const bulb = new THREE.Mesh(bulbGeo, mat)
      bulb.position.set(Math.cos(angle) * archRadius, 0.75 + Math.sin(angle) * archRadius, -2.82)
      this.scene.add(bulb)
    }

    // 3. 真实丝绒 Sheen 红幕布 + 金色束腰
    this.buildVelvetCurtains()

    // 4. 顶部暖金体积聚光灯锥体
    this.coneMat = this.track(
      new THREE.MeshBasicMaterial({
        color: 0xffda94,
        transparent: true,
        opacity: 0.095,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    )
    const cone = new THREE.Mesh(this.track(new THREE.ConeGeometry(2.9, 6.6, 36, 1, true)), this.coneMat)
    cone.position.set(0, 3.2, 0.25)
    this.scene.add(cone)

    // 5. 光束内升腾的金色微尘
    this.dustTexture = createDustTexture()
    const dustCount = 110
    const dustPositions = new Float32Array(dustCount * 3)
    this.dustBaseY = new Float32Array(dustCount)
    for (let i = 0; i < dustCount; i++) {
      const r = Math.random() * 2.6
      const theta = Math.random() * Math.PI * 2
      dustPositions[i * 3] = Math.cos(theta) * r
      dustPositions[i * 3 + 1] = Math.random() * 5.0
      dustPositions[i * 3 + 2] = Math.sin(theta) * r * 0.7
      this.dustBaseY[i] = dustPositions[i * 3 + 1]
    }
    const dustGeo = this.track(new THREE.BufferGeometry())
    dustGeo.setAttribute('position', new THREE.BufferAttribute(dustPositions, 3))
    this.dustPoints = new THREE.Points(
      dustGeo,
      this.track(
        new THREE.PointsMaterial({
          map: this.dustTexture,
          size: 0.14,
          transparent: true,
          opacity: 0.72,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      ),
    )
    this.scene.add(this.dustPoints)

    // 6. 音符与花瓣纹理
    this.noteTextures = [
      createNoteSpriteTexture('♪'),
      createNoteSpriteTexture('♫'),
      createNoteSpriteTexture('✦'),
      createNoteSpriteTexture('petal'),
    ]

    // 7. 精雕领操机器人
    this.robot = new RobotModel()
    this.robot.root.position.set(0, 0.05, 0.2)
    this.scene.add(this.robot.root)
    this.animator = new RobotAnimator(this.robot)

    this.resizeObserver = new ResizeObserver(() => this.resize())
    this.resizeObserver.observe(container)

    this.loop()
  }

  private buildVelvetCurtains() {
    const curtainMat = this.track(
      new THREE.MeshPhysicalMaterial({
        color: 0x9b1c1c,
        roughness: 0.72,
        metalness: 0.06,
        sheen: 1.0,
        sheenRoughness: 0.5,
        sheenColor: new THREE.Color(0xff7d66),
        side: THREE.DoubleSide,
      }),
    )
    const goldCordMat = this.track(
      new THREE.MeshStandardMaterial({
        color: 0xf4c45d,
        emissive: 0x8f470c,
        emissiveIntensity: 0.28,
        roughness: 0.26,
        metalness: 0.8,
      }),
    )

    for (const side of [-1, 1]) {
      const geo = this.track(new THREE.PlaneGeometry(3.6, 6.4, 28, 20))
      const pos = geo.attributes.position as THREE.BufferAttribute
      for (let i = 0; i < pos.count; i++) {
        const x = pos.getX(i)
        const y = pos.getY(i)
        const fold = Math.sin(x * 4.6) * 0.26
        // 剧场经典中间收束腰线
        const pinch = Math.exp(-Math.pow((y + 0.5) / 1.4, 2)) * 0.52 * side
        pos.setZ(i, fold)
        pos.setX(i, x + pinch * 0.45)
      }
      geo.computeVertexNormals()
      const basePos = new Float32Array(pos.array as Float32Array)

      const mesh = new THREE.Mesh(geo, curtainMat)
      mesh.position.set(side * 4.35, 3.05, -1.75)
      mesh.rotation.y = -side * 0.22
      mesh.receiveShadow = true
      this.scene.add(mesh)
      this.curtains.push({ mesh, basePos, side })
    }

    // 顶部波浪丝绒横幔 + 金边底饰
    const valence = new THREE.Mesh(this.track(new THREE.BoxGeometry(12.2, 0.72, 0.45)), curtainMat)
    valence.position.set(0, 5.75, -1.6)
    this.scene.add(valence)

    const valenceGold = new THREE.Mesh(this.track(new THREE.BoxGeometry(12.2, 0.08, 0.48)), goldCordMat)
    valenceGold.position.set(0, 5.38, -1.58)
    this.scene.add(valenceGold)
  }

  setMode(mode: 'idle' | 'gesture' | 'celebrate') {
    this.animator.setMode(mode)
  }

  demonstrateGesture(gesture: GestureId, slow = false) {
    this.animator.demonstrateGesture(gesture, slow)
  }

  setCameraAngle(angle: CameraAngle) {
    const presets: Record<CameraAngle, { pos: [number, number, number]; target: [number, number, number] }> = {
      stage: { pos: [0, 1.88, 5.95], target: [0, 1.24, 0.1] },
      hands: { pos: [0, 1.56, 3.45], target: [0, 1.36, 0.3] },
      wide: { pos: [0.25, 2.18, 6.8], target: [0, 1.24, 0] },
    }
    const p = presets[angle]
    gsap.to(this.camera.position, {
      x: p.pos[0],
      y: p.pos[1],
      z: p.pos[2],
      duration: 0.85,
      ease: 'power2.out',
      overwrite: 'auto',
    })
    gsap.to(this.cameraTarget, {
      x: p.target[0],
      y: p.target[1],
      z: p.target[2],
      duration: 0.85,
      ease: 'power2.out',
      overwrite: 'auto',
    })
  }

  onBeat(isDownbeat: boolean) {
    this.animator.triggerBeat(isDownbeat)
    gsap.fromTo(
      this.spotlight,
      { intensity: isDownbeat ? 62 : 52 },
      { intensity: 46, duration: 0.45, ease: 'power2.out', overwrite: 'auto' },
    )
    gsap.fromTo(
      this.coneMat,
      { opacity: isDownbeat ? 0.14 : 0.105 },
      { opacity: 0.085, duration: 0.45, ease: 'power2.out', overwrite: 'auto' },
    )
    // 拱门走马灯随节拍交替闪烁
    this.archBulbMats.forEach((m, idx) => {
      const lit = (idx + (isDownbeat ? 0 : 1)) % 2 === 0
      m.emissiveIntensity = lit ? 1.85 : 0.65
    })
    if (isDownbeat && this.notes.length < 16) {
      this.spawnNote()
    }
  }

  triggerCelebration() {
    this.animator.triggerCelebration()
    for (let i = 0; i < 24; i++) {
      this.spawnCelebrationParticle(i % 2 === 0 ? 3 : 2)
    }
  }

  private spawnNote() {
    const tex = this.noteTextures[Math.floor(Math.random() * 2)]
    const mat = new THREE.SpriteMaterial({
      map: tex,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
    const sprite = new THREE.Sprite(mat)
    const side = Math.random() > 0.5 ? 1 : -1
    sprite.position.set(side * (0.85 + Math.random() * 1.15), 1.1 + Math.random() * 0.7, 0.15 + Math.random() * 0.6)
    const s = 0.28 + Math.random() * 0.18
    sprite.scale.set(s, s, 1)
    this.scene.add(sprite)
    this.notes.push({
      sprite,
      vy: 0.55 + Math.random() * 0.35,
      vx: side * (0.1 + Math.random() * 0.14),
      phase: Math.random() * Math.PI * 2,
      life: 0,
      maxLife: 3.4 + Math.random() * 1.3,
    })
  }

  private spawnCelebrationParticle(texIdx: number) {
    const tex = this.noteTextures[texIdx]
    const mat = new THREE.SpriteMaterial({
      map: tex,
      transparent: true,
      opacity: 1,
      depthWrite: false,
      blending: texIdx === 3 ? THREE.NormalBlending : THREE.AdditiveBlending,
    })
    const sprite = new THREE.Sprite(mat)
    sprite.position.set((Math.random() - 0.5) * 1.5, 1.45 + Math.random() * 0.7, 0.35 + Math.random() * 0.5)
    const s = 0.22 + Math.random() * 0.2
    sprite.scale.set(s, s, 1)
    this.scene.add(sprite)
    this.celebrationParticles.push({
      sprite,
      vy: 1.5 + Math.random() * 1.7,
      vx: (Math.random() - 0.5) * 2.5,
      phase: Math.random() * Math.PI * 2,
      life: 0,
      maxLife: 1.8 + Math.random() * 1.0,
    })
  }

  private updateParticles(list: FloatingParticle[], dt: number, gravity = 0) {
    for (let i = list.length - 1; i >= 0; i--) {
      const p = list[i]
      p.life += dt
      if (p.life >= p.maxLife) {
        this.scene.remove(p.sprite)
        p.sprite.material.dispose()
        list.splice(i, 1)
        continue
      }
      p.vy -= gravity * dt
      p.sprite.position.y += p.vy * dt
      p.sprite.position.x += (p.vx + Math.sin(this.elapsed * 2.4 + p.phase) * 0.2) * dt
      const t = p.life / p.maxLife
      p.sprite.material.opacity = t < 0.15 ? t / 0.15 : 1 - (t - 0.15) / 0.85
    }
  }

  private loop = () => {
    if (this.disposed) return
    this.rafId = requestAnimationFrame(this.loop)

    const now = performance.now()
    const dt = Math.min(0.05, (now - this.lastTime) / 1000)
    this.lastTime = now
    this.elapsed += dt

    this.animator.update(dt, this.elapsed)

    // 丝绒幕布微风轻拂
    for (const c of this.curtains) {
      const pos = c.mesh.geometry.attributes.position as THREE.BufferAttribute
      const arr = pos.array as Float32Array
      for (let i = 0; i < pos.count; i++) {
        const idx = i * 3
        const y = c.basePos[idx + 1]
        const weight = Math.max(0, (3.2 - y) / 6.4)
        arr[idx + 2] = c.basePos[idx + 2] + Math.sin(this.elapsed * 1.15 + c.basePos[idx] * 1.4 + c.side) * 0.08 * weight
      }
      pos.needsUpdate = true
    }

    // 拱门走马灯柔和呼吸
    this.archBulbMats.forEach((m, idx) => {
      const base = 0.85 + Math.sin(this.elapsed * 2.2 + idx * 0.45) * 0.45
      m.emissiveIntensity = THREE.MathUtils.lerp(m.emissiveIntensity, base, dt * 3)
    })

    // 金色微尘上升
    const dustAttr = this.dustPoints.geometry.attributes.position as THREE.BufferAttribute
    for (let i = 0; i < this.dustBaseY.length; i++) {
      let y = dustAttr.getY(i) + dt * 0.2
      if (y > 5.0) y = 0.2
      dustAttr.setY(i, y)
    }
    dustAttr.needsUpdate = true

    this.updateParticles(this.notes, dt, 0)
    this.updateParticles(this.celebrationParticles, dt, 1.4)

    this.camera.lookAt(this.cameraTarget)
    this.renderer.render(this.scene, this.camera)
  }

  private resize() {
    if (this.disposed) return
    const w = this.container.clientWidth || window.innerWidth
    const h = Math.max(1, this.container.clientHeight || window.innerHeight)
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
    this.renderer.setSize(w, h)
  }

  private track<T extends { dispose: () => void }>(obj: T): T {
    this.disposables.push(obj)
    return obj
  }

  dispose() {
    this.disposed = true
    cancelAnimationFrame(this.rafId)
    this.resizeObserver.disconnect()
    this.animator.dispose()
    this.robot.dispose()
    this.woodTextures.dispose()
    this.backdropTex.dispose()
    this.rugTex.dispose()
    this.dustTexture.dispose()
    this.noteTextures.forEach((t) => t.dispose())
    for (const p of [...this.notes, ...this.celebrationParticles]) {
      this.scene.remove(p.sprite)
      p.sprite.material.dispose()
    }
    this.notes.length = 0
    this.celebrationParticles.length = 0
    this.disposables.forEach((d) => d.dispose())
    this.renderer.dispose()
    if (this.renderer.domElement.parentNode === this.container) {
      this.container.removeChild(this.renderer.domElement)
    }
  }
}
