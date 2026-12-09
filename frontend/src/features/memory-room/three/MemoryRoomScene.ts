import * as THREE from 'three'
import gsap from 'gsap'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js'
import { OutlinePass } from 'three/examples/jsm/postprocessing/OutlinePass.js'
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js'
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js'
import type { CameraViewId, InteractableId, PhotoTheme, WeatherMode } from '../data/mockFamily'
import {
  createBrocadePillowTexture,
  createCalendarTexture,
  createChinesePaintingTexture,
  createClockFaceTexture,
  createCompanionFaceTexture,
  createContactAOTexture,
  createDustSpriteTexture,
  createFabricBumpTexture,
  createFamilyPhotoTexture,
  createFloorSunPatchTexture,
  createKnittedBlanketTexture,
  createRadioDialTexture,
  createRadioGrilleTexture,
  createRugTexture,
  createSteamSpriteTexture,
  createSunbeamGradientTexture,
  createWallPlasterTexture,
  createWindowBackdropTexture,
  createWoodFloorTextures,
  drawCalendarCanvas,
  drawFamilyPhoto,
  drawWindowBackdrop,
  type LightingMood,
} from './proceduralTextures'
import {
  createBotanicalLeafGeometry,
  createDrapedBlanketGeometry,
  createPuffyCushionGeometry,
  createSculptedCurtainGeometry,
} from './sculptedGeometries'

export type { CameraViewId, LightingMood, WeatherMode }

export interface ProjectedAnchor {
  id: InteractableId
  x: number
  y: number
  visible: boolean
}

export interface RoomSceneCallbacks {
  onHoverChange: (id: InteractableId | null) => void
  onSelect: (id: InteractableId) => void
  onAnchorsUpdate: (anchors: ProjectedAnchor[]) => void
  onModelsReady?: () => void
}

interface CameraPreset {
  pos: [number, number, number]
  target: [number, number, number]
}

const OVERVIEW_CAMERA: CameraPreset = {
  pos: [7.8, 5.7, 7.8],
  target: [0.05, 1.0, -0.1],
}

const CAMERA_VIEWS: Record<CameraViewId, CameraPreset> = {
  overview: OVERVIEW_CAMERA,
  tea_corner: { pos: [3.85, 2.75, 4.55], target: [-0.2, 0.82, 0.72] },
  memory_wall: { pos: [0.55, 2.38, 2.45], target: [-0.15, 1.78, -3.1] },
  courtyard: { pos: [2.3, 2.68, 3.15], target: [-4.15, 1.85, -0.1] },
}

const FOCUS_PRESETS: Record<InteractableId, CameraPreset> = {
  interact_photo_frame: { pos: [-0.55, 1.95, -0.45], target: [-0.72, 1.28, -2.92] },
  interact_radio: { pos: [0.95, 1.95, -0.45], target: [0.72, 1.32, -2.9] },
  interact_tea: { pos: [1.65, 1.78, 2.65], target: [0.15, 0.72, 1.15] },
  interact_calendar: { pos: [2.45, 2.78, 0.35], target: [2.48, 2.65, -3.2] },
  interact_companion: { pos: [2.35, 1.92, 1.65], target: [1.02, 0.96, -0.82] },
  interact_memory_box: { pos: [-0.75, 1.85, 1.65], target: [-2.45, 0.86, -0.68] },
  interact_pillbox: { pos: [1.72, 1.62, 2.32], target: [0.58, 0.68, 0.98] },
}

export class MemoryRoomScene {
  private container: HTMLElement
  private callbacks: RoomSceneCallbacks
  private scene: THREE.Scene
  private camera: THREE.PerspectiveCamera
  private renderer: THREE.WebGLRenderer
  private composer: EffectComposer
  private outlinePass: OutlinePass
  private controls: OrbitControls
  private raycaster = new THREE.Raycaster()
  private pointer = new THREE.Vector2(-9, -9)

  private interactables = new Map<InteractableId, THREE.Object3D>()
  private labelAnchors = new Map<InteractableId, THREE.Object3D>()
  private hoveredId: InteractableId | null = null
  private focusedId: InteractableId | null = null
  private isDisposed = false
  private animId = 0
  private clock = new THREE.Clock()

  // Animated elements & dynamic textures
  private photoCanvas!: HTMLCanvasElement
  private photoTexture!: THREE.CanvasTexture
  private photoPlaneMat!: THREE.MeshStandardMaterial
  private photoGlowMat!: THREE.MeshStandardMaterial
  private calendarCanvas!: HTMLCanvasElement
  private calendarTexture!: THREE.CanvasTexture
  private calendarPivot!: THREE.Group
  private calendarShakeActive = false
  private radioNotes: { mesh: THREE.Group; basePos: THREE.Vector3; phase: number; speed: number }[] = []
  private vinylRecord!: THREE.Group
  private radioActive = false
  private teaSteam: { sprite: THREE.Sprite; basePos: THREE.Vector3; phase: number; speed: number }[] = []
  private curtains: THREE.Mesh[] = []
  private companionGroup!: THREE.Group
  private companionTail!: THREE.Mesh
  private companionFaceRedraw!: (blink: boolean, happy: boolean) => void
  private lastBlinkState = false
  private petBoostUntil = 0
  private heartParticles: { mesh: THREE.Mesh; vel: THREE.Vector3; life: number; maxLife: number }[] = []
  private dustPoints!: THREE.Points
  private dustBasePositions!: Float32Array
  private plumBranches!: THREE.Group
  private bambooGroup!: THREE.Group
  private clockHourHand!: THREE.Object3D
  private clockMinuteHand!: THREE.Object3D
  private clockSecondHand!: THREE.Object3D
  private clockPendulum!: THREE.Object3D
  private pillboxGlowMat!: THREE.MeshStandardMaterial
  private courtyardLanternMat!: THREE.MeshStandardMaterial
  private courtyardLanternLight!: THREE.PointLight

  // Weather & Cinema Tour state
  private weatherMode: WeatherMode = 'clear'
  private rainLines!: THREE.LineSegments
  private rainPositions!: Float32Array
  private petalsGroup!: THREE.Group
  private petalItems: { mesh: THREE.Mesh; speedY: number; driftX: number; phase: number; rotSpeed: number }[] = []
  private autoTourActive = false
  private textureLoader = new THREE.TextureLoader()
  private roomRoot = new THREE.Group()
  private envRT: THREE.WebGLRenderTarget | null = null

  // Dynamic lighting mood references (Afternoon / Dusk / Night)
  private currentMood: LightingMood = 'afternoon'
  private hemiLight!: THREE.HemisphereLight
  private sunLight!: THREE.DirectionalLight
  private fillLight!: THREE.DirectionalLight
  private lampLight!: THREE.PointLight
  private centerWarmLight!: THREE.PointLight
  private sconceLights: THREE.PointLight[] = []
  private sconceShadeMats: THREE.MeshStandardMaterial[] = []
  private lampShadeMat!: THREE.MeshStandardMaterial
  private coveLightMat!: THREE.MeshStandardMaterial
  private sunBeamMat!: THREE.MeshBasicMaterial
  private sunPatchMat!: THREE.MeshBasicMaterial
  private windowCanvas!: HTMLCanvasElement
  private windowTexture!: THREE.CanvasTexture

  private rectAO!: THREE.CanvasTexture
  private roundAO!: THREE.CanvasTexture
  private gltfLoader: GLTFLoader

  private rosewoodMat!: THREE.MeshStandardMaterial
  private walnutMat!: THREE.MeshStandardMaterial
  private brassMat!: THREE.MeshStandardMaterial

  constructor(container: HTMLElement, callbacks: RoomSceneCallbacks) {
    this.container = container
    this.callbacks = callbacks

    this.scene = new THREE.Scene()
    this.scene.background = null

    const width = container.clientWidth || window.innerWidth
    const height = container.clientHeight || window.innerHeight

    this.camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 60)
    // Start slightly elevated for a smooth cinematic intro glide into OVERVIEW_CAMERA
    this.camera.position.set(9.4, 7.1, 9.4)

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' })
    this.renderer.setSize(width, height)
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 0.96
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    container.appendChild(this.renderer.domElement)

    // Balanced warm studio IBL (never washes out walls)
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    this.envRT = pmrem.fromScene(new RoomEnvironment(), 0.04)
    this.scene.environment = this.envRT.texture
    this.scene.environmentIntensity = 0.34
    pmrem.dispose()

    // Post-processing: Render -> Warm Golden Outline -> Subtle Cozy Bloom -> Output
    this.composer = new EffectComposer(this.renderer)
    this.composer.addPass(new RenderPass(this.scene, this.camera))

    this.outlinePass = new OutlinePass(new THREE.Vector2(width, height), this.scene, this.camera)
    this.outlinePass.edgeStrength = 4.6
    this.outlinePass.edgeGlow = 0.7
    this.outlinePass.edgeThickness = 2.4
    this.outlinePass.pulsePeriod = 2.2
    this.outlinePass.visibleEdgeColor.set('#FFD86B')
    this.outlinePass.hiddenEdgeColor.set('#C97A2B')
    this.composer.addPass(this.outlinePass)

    const bloomPass = new UnrealBloomPass(new THREE.Vector2(width, height), 0.14, 0.48, 0.95)
    this.composer.addPass(bloomPass)
    this.composer.addPass(new OutputPass())

    // Elderly-friendly smooth rotatable 3D OrbitControls
    this.controls = new OrbitControls(this.camera, this.renderer.domElement)
    this.controls.target.set(...OVERVIEW_CAMERA.target)
    this.controls.enableDamping = true
    this.controls.dampingFactor = 0.075
    this.controls.enableZoom = false
    this.controls.enablePan = false
    this.controls.rotateSpeed = 0.45
    this.controls.minPolarAngle = Math.PI * 0.22
    this.controls.maxPolarAngle = Math.PI * 0.4
    this.controls.minAzimuthAngle = Math.PI * 0.06
    this.controls.maxAzimuthAngle = Math.PI * 0.44
    this.controls.update()

    this.gltfLoader = new GLTFLoader()
    const dracoLoader = new DRACOLoader()
    dracoLoader.setDecoderPath('/draco/')
    this.gltfLoader.setDRACOLoader(dracoLoader)

    this.rectAO = createContactAOTexture(false)
    this.roundAO = createContactAOTexture(true)

    this.scene.add(this.roomRoot)
    this.setupLights()
    this.buildArchitecturalShell()
    this.buildSunlightDust()
    this.buildWeatherSystems()
    void this.loadCozyHomeModels()

    this.bindEvents()
    this.animate()
    this.playIntroGlide()
  }

  private playIntroGlide(): void {
    gsap.to(this.camera.position, {
      x: OVERVIEW_CAMERA.pos[0],
      y: OVERVIEW_CAMERA.pos[1],
      z: OVERVIEW_CAMERA.pos[2],
      duration: 1.35,
      ease: 'power3.out',
      onUpdate: () => this.controls.update(),
    })
  }

  public async loadOptionalRoomGlb(glbUrl: string): Promise<void> {
    const gltf = await this.gltfLoader.loadAsync(glbUrl)
    gltf.scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        obj.castShadow = true
        obj.receiveShadow = true
      }
      if (obj.name.startsWith('interact_')) {
        this.interactables.set(obj.name as InteractableId, obj)
      }
    })
    this.roomRoot.clear()
    this.roomRoot.add(gltf.scene)
  }

  private async loadNormalizedGltf(
    url: string,
    fit: { width?: number; height?: number; depth?: number; maxDim?: number },
  ): Promise<{ group: THREE.Group; size: THREE.Vector3 }> {
    const gltf = await this.gltfLoader.loadAsync(url)
    const model = gltf.scene
    model.traverse((child) => {
      if ((child as THREE.Mesh).isMesh) {
        const mesh = child as THREE.Mesh
        mesh.castShadow = true
        mesh.receiveShadow = true
        const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
        for (const m of mats) {
          if (m && 'envMapIntensity' in m) {
            ;(m as THREE.MeshStandardMaterial).envMapIntensity = 0.95
          }
        }
      }
    })

    const box = new THREE.Box3().setFromObject(model)
    const rawSize = new THREE.Vector3()
    const center = new THREE.Vector3()
    box.getSize(rawSize)
    box.getCenter(center)

    let scale = 1
    if (fit.maxDim) {
      const m = Math.max(rawSize.x, rawSize.y, rawSize.z)
      if (m > 0) scale = fit.maxDim / m
    } else if (fit.width && rawSize.x > 0) {
      scale = fit.width / rawSize.x
    } else if (fit.height && rawSize.y > 0) {
      scale = fit.height / rawSize.y
    } else if (fit.depth && rawSize.z > 0) {
      scale = fit.depth / rawSize.z
    }

    model.scale.setScalar(scale)
    model.position.set(-center.x * scale, -box.min.y * scale, -center.z * scale)

    const wrapper = new THREE.Group()
    wrapper.add(model)
    const finalSize = rawSize.clone().multiplyScalar(scale)
    return { group: wrapper, size: finalSize }
  }

  private addContactAO(x: number, y: number, z: number, w: number, d: number, round = false, opacity = 0.78): void {
    const mat = new THREE.MeshBasicMaterial({
      map: round ? this.roundAO : this.rectAO,
      transparent: true,
      opacity,
      depthWrite: false,
    })
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(w, d), mat)
    plane.rotation.x = -Math.PI / 2
    plane.position.set(x, y, z)
    this.roomRoot.add(plane)
  }

  private setupLights(): void {
    // Cozy warm golden-hour ambient contrast (dynamically animated across 3 moods)
    this.hemiLight = new THREE.HemisphereLight('#FFEBD2', '#7E5431', 0.65)
    this.scene.add(this.hemiLight)

    // 4 PM warm golden afternoon sun streaming diagonally through left Chinese window
    this.sunLight = new THREE.DirectionalLight('#FFBE66', 2.25)
    this.sunLight.position.set(-8.8, 5.6, 2.6)
    this.sunLight.castShadow = true
    this.sunLight.shadow.mapSize.set(2048, 2048)
    this.sunLight.shadow.camera.near = 1
    this.sunLight.shadow.camera.far = 24
    const d = 6.8
    this.sunLight.shadow.camera.left = -d
    this.sunLight.shadow.camera.right = d
    this.sunLight.shadow.camera.top = d
    this.sunLight.shadow.camera.bottom = -d
    this.sunLight.shadow.bias = -0.0004
    this.sunLight.shadow.normalBias = 0.02
    this.scene.add(this.sunLight)

    // Soft warm bounce fill
    this.fillLight = new THREE.DirectionalLight('#FFE4C4', 0.36)
    this.fillLight.position.set(6.5, 4.5, 6.2)
    this.scene.add(this.fillLight)

    // Warm glowing floor lamp pool in back-right corner
    this.lampLight = new THREE.PointLight('#FFA647', 4.0, 9.5, 1.4)
    this.lampLight.position.set(2.88, 2.02, -2.52)
    this.lampLight.castShadow = true
    this.lampLight.shadow.bias = -0.001
    this.scene.add(this.lampLight)

    // Gentle warm interior ceiling pool over sofa & coffee table
    this.centerWarmLight = new THREE.PointLight('#FFD39A', 1.5, 8.5, 1.8)
    this.centerWarmLight.position.set(0.2, 3.6, 0.3)
    this.scene.add(this.centerWarmLight)
  }

  public setLightingMood(mood: LightingMood): void {
    if (this.currentMood === mood) return
    this.currentMood = mood

    // Redraw window outdoor sky & foliage for instant mood storytelling
    if (this.windowCanvas) {
      drawWindowBackdrop(this.windowCanvas, mood)
      this.windowTexture.needsUpdate = true
    }

    const presets: Record<
      LightingMood,
      {
        exposure: number
        envIntensity: number
        hemiSky: string
        hemiGround: string
        hemiInt: number
        sunColor: string
        sunInt: number
        sunPos: [number, number, number]
        fillColor: string
        fillInt: number
        lampInt: number
        centerInt: number
        sconceInt: number
        sconceEmissive: number
        lampShadeEmissive: number
        coveEmissive: number
        beamOpacity: number
        patchOpacity: number
        beamColor: string
      }
    > = {
      afternoon: {
        exposure: 0.96,
        envIntensity: 0.34,
        hemiSky: '#FFEBD2',
        hemiGround: '#7E5431',
        hemiInt: 0.65,
        sunColor: '#FFBE66',
        sunInt: 2.25,
        sunPos: [-8.8, 5.6, 2.6],
        fillColor: '#FFE4C4',
        fillInt: 0.36,
        lampInt: 4.0,
        centerInt: 1.5,
        sconceInt: 0.6,
        sconceEmissive: 0.45,
        lampShadeEmissive: 0.7,
        coveEmissive: 0.28,
        beamOpacity: 0.3,
        patchOpacity: 0.42,
        beamColor: '#FFEAC2',
      },
      dusk: {
        exposure: 0.92,
        envIntensity: 0.24,
        hemiSky: '#F0B6A2',
        hemiGround: '#593327',
        hemiInt: 0.5,
        sunColor: '#FF7D42',
        sunInt: 1.75,
        sunPos: [-9.2, 3.4, 3.0],
        fillColor: '#E8A582',
        fillInt: 0.26,
        lampInt: 5.8,
        centerInt: 1.7,
        sconceInt: 2.3,
        sconceEmissive: 1.05,
        lampShadeEmissive: 1.1,
        coveEmissive: 0.82,
        beamOpacity: 0.26,
        patchOpacity: 0.34,
        beamColor: '#FF9A66',
      },
      night: {
        exposure: 0.88,
        envIntensity: 0.14,
        hemiSky: '#3E5588',
        hemiGround: '#2A1B12',
        hemiInt: 0.42,
        sunColor: '#7EA5E8',
        sunInt: 0.72,
        sunPos: [-8.2, 6.2, 2.2],
        fillColor: '#5B76A8',
        fillInt: 0.2,
        lampInt: 7.4,
        centerInt: 2.1,
        sconceInt: 3.4,
        sconceEmissive: 1.35,
        lampShadeEmissive: 1.45,
        coveEmissive: 1.15,
        beamOpacity: 0.14,
        patchOpacity: 0.16,
        beamColor: '#A6C6FF',
      },
    }

    const p = presets[mood]
    const dur = 1.1
    const ease = 'power2.inOut'

    const tweenColor = (col: THREE.Color, hex: string) => {
      const target = new THREE.Color(hex)
      gsap.to(col, { r: target.r, g: target.g, b: target.b, duration: dur, ease })
    }

    gsap.to(this.renderer, { toneMappingExposure: p.exposure, duration: dur, ease })
    gsap.to(this.scene, { environmentIntensity: p.envIntensity, duration: dur, ease })

    tweenColor(this.hemiLight.color, p.hemiSky)
    tweenColor(this.hemiLight.groundColor, p.hemiGround)
    gsap.to(this.hemiLight, { intensity: p.hemiInt, duration: dur, ease })

    tweenColor(this.sunLight.color, p.sunColor)
    gsap.to(this.sunLight, { intensity: p.sunInt, duration: dur, ease })
    gsap.to(this.sunLight.position, {
      x: p.sunPos[0],
      y: p.sunPos[1],
      z: p.sunPos[2],
      duration: dur,
      ease,
    })

    tweenColor(this.fillLight.color, p.fillColor)
    gsap.to(this.fillLight, { intensity: p.fillInt, duration: dur, ease })

    gsap.to(this.lampLight, { intensity: p.lampInt, duration: dur, ease })
    gsap.to(this.centerWarmLight, { intensity: p.centerInt, duration: dur, ease })

    for (const sl of this.sconceLights) {
      gsap.to(sl, { intensity: p.sconceInt, duration: dur, ease })
    }
    for (const sm of this.sconceShadeMats) {
      gsap.to(sm, { emissiveIntensity: p.sconceEmissive, duration: dur, ease })
    }
    if (this.lampShadeMat) {
      gsap.to(this.lampShadeMat, { emissiveIntensity: p.lampShadeEmissive, duration: dur, ease })
    }
    if (this.coveLightMat) {
      gsap.to(this.coveLightMat, { emissiveIntensity: p.coveEmissive, duration: dur, ease })
    }
    if (this.courtyardLanternMat) {
      gsap.to(this.courtyardLanternMat, {
        emissiveIntensity: mood === 'night' ? 1.55 : mood === 'dusk' ? 1.05 : 0.25,
        duration: dur,
        ease,
      })
    }
    if (this.courtyardLanternLight) {
      gsap.to(this.courtyardLanternLight, {
        intensity: mood === 'night' ? 3.2 : mood === 'dusk' ? 1.8 : 0.2,
        duration: dur,
        ease,
      })
    }
    if (this.sunBeamMat) {
      gsap.to(this.sunBeamMat, { opacity: p.beamOpacity, duration: dur, ease })
      tweenColor(this.sunBeamMat.color, p.beamColor)
    }
    if (this.sunPatchMat) {
      gsap.to(this.sunPatchMat, { opacity: p.patchOpacity, duration: dur, ease })
      tweenColor(this.sunPatchMat.color, p.beamColor)
    }
  }

  private buildArchitecturalShell(): void {
    const { map: woodFloorMap, bumpMap: woodFloorBump, roughnessMap: woodFloorRough } = createWoodFloorTextures()
    const wallTex = createWallPlasterTexture()
    const rugTex = createRugTexture()

    this.rosewoodMat = new THREE.MeshStandardMaterial({
      color: '#5A361D',
      roughness: 0.38,
      metalness: 0.06,
      bumpMap: woodFloorBump,
      bumpScale: 0.007,
    })
    this.walnutMat = new THREE.MeshStandardMaterial({
      color: '#8C5B35',
      roughness: 0.44,
      metalness: 0.05,
    })
    this.brassMat = new THREE.MeshStandardMaterial({ color: '#E0AF54', roughness: 0.22, metalness: 0.85 })
    const wainscotMat = new THREE.MeshStandardMaterial({ color: '#C9AA82', roughness: 0.7 })
    const wallMat = new THREE.MeshStandardMaterial({ map: wallTex, roughness: 0.9 })

    // Grounded museum diorama island base (7.6m x 7.6m for generous home layout)
    this.addContactAO(0, -0.54, 0, 9.8, 9.8, false, 0.55)

    const floorBase = new THREE.Mesh(
      new RoundedBoxGeometry(7.6, 0.32, 7.6, 4, 0.06),
      new THREE.MeshStandardMaterial({
        map: woodFloorMap,
        bumpMap: woodFloorBump,
        bumpScale: 0.02,
        roughnessMap: woodFloorRough,
        roughness: 0.48,
        metalness: 0.04,
      }),
    )
    floorBase.position.set(0, -0.16, 0)
    floorBase.receiveShadow = true
    this.roomRoot.add(floorBase)

    const plinthMid = new THREE.Mesh(new RoundedBoxGeometry(7.86, 0.16, 7.86, 4, 0.04), this.rosewoodMat)
    plinthMid.position.set(0, -0.38, 0)
    plinthMid.receiveShadow = true
    this.roomRoot.add(plinthMid)

    const plinthBrassMat = new THREE.MeshStandardMaterial({ color: '#CFA04E', roughness: 0.42, metalness: 0.65 })
    const plinthBrass = new THREE.Mesh(new RoundedBoxGeometry(7.9, 0.03, 7.9, 2, 0.01), plinthBrassMat)
    plinthBrass.position.set(0, -0.31, 0)
    this.roomRoot.add(plinthBrass)

    // Warm golden lattice sunlight patch falling across both wooden floor & rug
    this.sunPatchMat = new THREE.MeshBasicMaterial({
      map: createFloorSunPatchTexture(),
      color: '#FFEAC2',
      transparent: true,
      opacity: 0.42,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
    const sunPatch = new THREE.Mesh(new THREE.PlaneGeometry(3.9, 3.3), this.sunPatchMat)
    sunPatch.rotation.x = -Math.PI / 2
    sunPatch.position.set(-0.95, 0.046, 0.48)
    this.roomRoot.add(sunPatch)

    // L-shaped cozy warm walls (seamless extruded left wall with clean window cutout)
    const backWall = new THREE.Mesh(new RoundedBoxGeometry(7.6, 4.18, 0.3, 2, 0.04), wallMat)
    backWall.position.set(0, 2.09, -3.65)
    backWall.receiveShadow = true
    backWall.castShadow = true
    this.roomRoot.add(backWall)

    const leftWallShape = new THREE.Shape()
    leftWallShape.moveTo(-3.8, 0)
    leftWallShape.lineTo(3.8, 0)
    leftWallShape.lineTo(3.8, 4.18)
    leftWallShape.lineTo(-3.8, 4.18)
    leftWallShape.closePath()

    const windowHole = new THREE.Path()
    windowHole.moveTo(-1.42, 1.35)
    windowHole.lineTo(1.42, 1.35)
    windowHole.lineTo(1.42, 3.25)
    windowHole.lineTo(-1.42, 3.25)
    windowHole.closePath()
    leftWallShape.holes.push(windowHole)

    const leftWallGeo = new THREE.ExtrudeGeometry(leftWallShape, {
      depth: 0.3,
      bevelEnabled: false,
    })
    // Normalize planar UVs to [0..1] across full wall width & height so plaster gradient is seamless
    const lwPos = leftWallGeo.attributes.position
    const lwUv = leftWallGeo.attributes.uv
    for (let i = 0; i < lwPos.count; i++) {
      const u = (lwPos.getX(i) + 3.8) / 7.6
      const v = lwPos.getY(i) / 4.18
      lwUv.setXY(i, u, v)
    }
    lwUv.needsUpdate = true
    leftWallGeo.rotateY(Math.PI / 2)

    const leftWall = new THREE.Mesh(leftWallGeo, wallMat)
    leftWall.position.set(-3.8, 0, 0)
    leftWall.receiveShadow = true
    leftWall.castShadow = true
    this.roomRoot.add(leftWall)

    // Warm wainscoting + chair rails + baseboards + crown molding
    const backWainscot = new THREE.Mesh(new THREE.BoxGeometry(7.32, 0.96, 0.05), wainscotMat)
    backWainscot.position.set(0.14, 0.56, -3.48)
    backWainscot.receiveShadow = true
    this.roomRoot.add(backWainscot)

    const backRail = new THREE.Mesh(new RoundedBoxGeometry(7.38, 0.075, 0.095, 2, 0.02), this.rosewoodMat)
    backRail.position.set(0.14, 1.06, -3.46)
    this.roomRoot.add(backRail)

    const leftWainscot = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.96, 7.32), wainscotMat)
    leftWainscot.position.set(-3.48, 0.56, 0.14)
    leftWainscot.receiveShadow = true
    this.roomRoot.add(leftWainscot)

    const leftRail = new THREE.Mesh(new RoundedBoxGeometry(0.095, 0.075, 7.38, 2, 0.02), this.rosewoodMat)
    leftRail.position.set(-3.46, 1.06, 0.14)
    this.roomRoot.add(leftRail)

    const backBase = new THREE.Mesh(new THREE.BoxGeometry(7.34, 0.16, 0.08), this.rosewoodMat)
    backBase.position.set(0.14, 0.08, -3.46)
    this.roomRoot.add(backBase)

    const leftBase = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.16, 7.34), this.rosewoodMat)
    leftBase.position.set(-3.46, 0.08, 0.14)
    this.roomRoot.add(leftBase)

    const backCrown = new THREE.Mesh(new RoundedBoxGeometry(7.64, 0.11, 0.36, 2, 0.02), this.rosewoodMat)
    backCrown.position.set(0, 4.16, -3.64)
    this.roomRoot.add(backCrown)

    const leftCrown = new THREE.Mesh(new RoundedBoxGeometry(0.36, 0.11, 7.64, 2, 0.02), this.rosewoodMat)
    leftCrown.position.set(-3.64, 4.16, 0)
    this.roomRoot.add(leftCrown)

    this.buildArchitecturalDetails()
    this.buildCourtyardBalcony()
    this.buildChineseWindow()
    this.buildWallClock()
    this.buildWallPainting()
    this.buildWallSconces()
    this.buildRug(rugTex)
    this.buildFloorLamp()
    this.buildWallCalendar()
    this.buildMemoryBox()
    this.buildCompanionCat()
  }

  /** New-Chinese molded wainscot panels, vertical lattice screens, corner pillars & warm cove lighting */
  private buildArchitecturalDetails(): void {
    const moldingMat = new THREE.MeshStandardMaterial({ color: '#B38E64', roughness: 0.62 })

    // 1. Molded wainscot picture-frame panels along back wall & left wall
    for (const bx of [-2.4, -0.7, 1.0, 2.7]) {
      const panelOuter = new THREE.Mesh(new THREE.BoxGeometry(1.36, 0.58, 0.025), moldingMat)
      panelOuter.position.set(bx, 0.57, -3.455)
      panelOuter.receiveShadow = true
      this.roomRoot.add(panelOuter)

      const panelInner = new THREE.Mesh(
        new THREE.BoxGeometry(1.24, 0.46, 0.028),
        new THREE.MeshStandardMaterial({ color: '#CEB089', roughness: 0.74 }),
      )
      panelInner.position.set(bx, 0.57, -3.452)
      panelInner.receiveShadow = true
      this.roomRoot.add(panelInner)
    }

    for (const lz of [-2.35, -0.7, 0.95, 2.55]) {
      const panelOuter = new THREE.Mesh(new THREE.BoxGeometry(0.025, 0.58, 1.28), moldingMat)
      panelOuter.position.set(-3.455, 0.57, lz)
      panelOuter.receiveShadow = true
      this.roomRoot.add(panelOuter)

      const panelInner = new THREE.Mesh(
        new THREE.BoxGeometry(0.028, 0.46, 1.16),
        new THREE.MeshStandardMaterial({ color: '#CEB089', roughness: 0.74 }),
      )
      panelInner.position.set(-3.452, 0.57, lz)
      panelInner.receiveShadow = true
      this.roomRoot.add(panelInner)
    }

    // 2. Refined New-Chinese vertical wood lattice accent panels flanking the center sideboard area
    for (const sideX of [-1.42, 1.42]) {
      const screenGroup = new THREE.Group()
      screenGroup.position.set(sideX, 2.56, -3.45)

      const frameTop = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.045, 0.055), this.rosewoodMat)
      frameTop.position.y = 1.44
      const frameBot = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.045, 0.055), this.rosewoodMat)
      frameBot.position.y = -1.44
      screenGroup.add(frameTop, frameBot)

      for (const sx of [-0.14, -0.07, 0, 0.07, 0.14]) {
        const slat = new THREE.Mesh(new THREE.BoxGeometry(0.026, 2.86, 0.042), this.walnutMat)
        slat.position.x = sx
        slat.castShadow = true
        screenGroup.add(slat)
      }

      // Delicate brass center accent ring inlaid into the wooden slats
      const brassAccent = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.022, 0.05), this.brassMat)
      brassAccent.position.y = 0.25
      screenGroup.add(brassAccent)
      this.roomRoot.add(screenGroup)
    }

    // 3. Architectural rosewood corner & edge columns anchoring the diorama shell
    for (const [cx, cz] of [
      [-3.56, -3.56],
      [3.74, -3.62],
      [-3.62, 3.74],
    ]) {
      const col = new THREE.Mesh(new RoundedBoxGeometry(0.14, 4.18, 0.14, 2, 0.02), this.rosewoodMat)
      col.position.set(cx, 2.09, cz)
      col.castShadow = true
      col.receiveShadow = true
      this.roomRoot.add(col)
    }

    // 4. Hidden warm architectural cove light strips beneath the crown molding (glows richly at dusk/night)
    this.coveLightMat = new THREE.MeshStandardMaterial({
      color: '#FFF1D2',
      emissive: '#FFB85C',
      emissiveIntensity: 0.28,
      roughness: 0.3,
    })
    const backCove = new THREE.Mesh(new THREE.BoxGeometry(7.2, 0.032, 0.03), this.coveLightMat)
    backCove.position.set(0.1, 4.07, -3.47)
    this.roomRoot.add(backCove)

    const leftCove = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.032, 7.2), this.coveLightMat)
    leftCove.position.set(-3.47, 4.07, 0.1)
    this.roomRoot.add(leftCove)
  }

  /** Symmetrical New-Chinese brass & frosted-silk wall sconces flanking the round painting */
  private buildWallSconces(): void {
    for (const sx of [-1.02, 1.02]) {
      const sconce = new THREE.Group()
      sconce.position.set(sx, 2.86, -3.46)

      const backplate = new THREE.Mesh(new RoundedBoxGeometry(0.12, 0.34, 0.035, 3, 0.014), this.rosewoodMat)
      sconce.add(backplate)

      const brassPlate = new THREE.Mesh(new RoundedBoxGeometry(0.08, 0.26, 0.042, 2, 0.01), this.brassMat)
      sconce.add(brassPlate)

      const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.14, 10), this.brassMat)
      arm.rotation.x = Math.PI / 2
      arm.position.set(0, -0.02, 0.08)
      sconce.add(arm)

      const shadeMat = new THREE.MeshStandardMaterial({
        color: '#FFF4DC',
        emissive: '#FFAE48',
        emissiveIntensity: 0.45,
        roughness: 0.55,
      })
      this.sconceShadeMats.push(shadeMat)

      const lantern = new THREE.Mesh(new THREE.CylinderGeometry(0.068, 0.082, 0.24, 24), shadeMat)
      lantern.position.set(0, 0.04, 0.14)
      sconce.add(lantern)

      const capTop = new THREE.Mesh(new THREE.TorusGeometry(0.068, 0.008, 8, 24), this.brassMat)
      capTop.rotation.x = Math.PI / 2
      capTop.position.set(0, 0.16, 0.14)
      const capBot = new THREE.Mesh(new THREE.TorusGeometry(0.082, 0.009, 8, 24), this.brassMat)
      capBot.rotation.x = Math.PI / 2
      capBot.position.set(0, -0.08, 0.14)
      sconce.add(capTop, capBot)

      const light = new THREE.PointLight('#FFB25C', 0.6, 4.6, 1.8)
      light.position.set(0, 0.04, 0.24)
      sconce.add(light)
      this.sconceLights.push(light)

      this.roomRoot.add(sconce)
    }
  }

  /** Assemble genuine cozy lived-in home CC0 Poly Haven glTF furniture + exact alignment */
  private async loadCozyHomeModels(): Promise<void> {
    try {
      const [
        sofa,
        armchair,
        coffeeTable,
        sideboard,
        bookshelf,
        teaSet,
        tallPlant,
        smallPlant,
        cornerPlant,
        vase,
        books,
      ] = await Promise.all([
        this.loadNormalizedGltf('/models/Sofa_01/Sofa_01_1k.gltf', { width: 2.75 }),
        this.loadNormalizedGltf('/models/GreenChair_01/GreenChair_01_1k.gltf', { width: 1.08 }),
        this.loadNormalizedGltf('/models/coffee_table_round_01/coffee_table_round_01_1k.gltf', { width: 1.52 }),
        this.loadNormalizedGltf('/models/chinese_console_table/chinese_console_table_1k.gltf', { width: 2.45 }),
        this.loadNormalizedGltf('/models/wooden_display_shelves_01/wooden_display_shelves_01_1k.gltf', { height: 2.15 }),
        this.loadNormalizedGltf('/models/tea_set_01/tea_set_01_1k.gltf', { width: 1.08 }),
        this.loadNormalizedGltf('/models/potted_plant_02/potted_plant_02_1k.gltf', { height: 1.58 }),
        this.loadNormalizedGltf('/models/potted_plant_04/potted_plant_04_1k.gltf', { height: 0.36 }),
        this.loadNormalizedGltf('/models/potted_plant_01/potted_plant_01_1k.gltf', { height: 1.05 }),
        this.loadNormalizedGltf('/models/antique_ceramic_vase_01/antique_ceramic_vase_01_1k.gltf', { height: 0.44 }),
        this.loadNormalizedGltf('/models/book_encyclopedia_set_01/book_encyclopedia_set_01_1k.gltf', { width: 0.56 }),
      ])

      if (this.isDisposed) return

      // 1. Tall warm wooden bookshelf tucked neatly in back-left corner, gently warmed to harmonize with room
      const warmWoodTint = new THREE.Color('#E8D0B4')
      bookshelf.group.traverse((child) => {
        if ((child as THREE.Mesh).isMesh) {
          const mats = Array.isArray((child as THREE.Mesh).material)
            ? ((child as THREE.Mesh).material as THREE.Material[])
            : [(child as THREE.Mesh).material as THREE.Material]
          for (const m of mats) {
            if (m && 'color' in m) {
              ;(m as THREE.MeshStandardMaterial).color.multiply(warmWoodTint)
            }
          }
        }
      })
      bookshelf.group.position.set(-2.55, 0, -3.12)
      bookshelf.group.rotation.y = Math.PI / 2
      this.roomRoot.add(bookshelf.group)
      this.addContactAO(-2.55, 0.008, -3.12, bookshelf.size.z + 0.3, bookshelf.size.x + 0.3, false, 0.72)

      // Populate bookshelf shelves with encyclopedia books & small potted plant
      books.group.position.set(-2.55, 1.15, -3.08)
      this.roomRoot.add(books.group)

      smallPlant.group.position.set(-2.55, 1.62, -3.08)
      this.roomRoot.add(smallPlant.group)

      // 2. Waist-height Chinese wooden console sideboard centered along back wall
      sideboard.group.position.set(0.0, 0, -3.02)
      this.roomRoot.add(sideboard.group)
      this.addContactAO(0.0, 0.008, -3.02, sideboard.size.x + 0.35, sideboard.size.z + 0.35, false, 0.75)
      const cabinetTopY = sideboard.size.y

      // 3. Plush upholstered Sofa_01 facing cleanly forward (+Z)
      sofa.group.position.set(0.32, 0, -0.95)
      this.roomRoot.add(sofa.group)
      this.addContactAO(0.32, 0.008, -0.95, sofa.size.x + 0.35, sofa.size.z + 0.35, false, 0.75)

      // Warm embroidered square Chinese throw pillows resting naturally on the sofa seat & backrest
      const fabricBump = createFabricBumpTexture()
      const p1 = new THREE.Mesh(
        createPuffyCushionGeometry(0.45, 0.43, 0.16, 0.28),
        new THREE.MeshStandardMaterial({
          map: createBrocadePillowTexture('#E4AD56', '#FFF3D4'),
          roughness: 0.84,
          bumpMap: fabricBump,
          bumpScale: 0.01,
        }),
      )
      p1.position.set(-0.68, sofa.size.y * 0.57, -1.03)
      p1.rotation.set(-0.22, 0.36, 0.1)
      p1.castShadow = true
      this.roomRoot.add(p1)

      const p2 = new THREE.Mesh(
        createPuffyCushionGeometry(0.4, 0.39, 0.15, 0.28),
        new THREE.MeshStandardMaterial({
          map: createBrocadePillowTexture('#C96A47', '#F7D4A2'),
          roughness: 0.84,
          bumpMap: fabricBump,
          bumpScale: 0.01,
        }),
      )
      p2.position.set(-0.26, sofa.size.y * 0.55, -1.06)
      p2.rotation.set(-0.2, -0.14, -0.06)
      p2.castShadow = true
      this.roomRoot.add(p2)

      // Cozy knitted throw blanket draped naturally over the sofa's right armrest
      const blanketMat = new THREE.MeshStandardMaterial({
        map: createKnittedBlanketTexture(),
        roughness: 0.9,
        bumpMap: fabricBump,
        bumpScale: 0.014,
        side: THREE.DoubleSide,
      })
      const blanket = new THREE.Mesh(createDrapedBlanketGeometry(), blanketMat)
      blanket.position.set(1.64, sofa.size.y * 0.64, -0.82)
      blanket.rotation.y = Math.PI
      blanket.scale.set(0.88, 0.85, 0.78)
      blanket.castShadow = true
      blanket.receiveShadow = true
      this.roomRoot.add(blanket)

      // Place cute companion cat 小栖 right on the right seat cushion of Sofa_01
      const seatTopY = sofa.size.y * 0.42
      this.companionGroup.parent!.position.set(0.98, seatTopY, -0.82)

      // 4. Cozy green accent armchair angled warmly toward the round coffee table
      armchair.group.position.set(-2.05, 0.036, 0.55)
      armchair.group.rotation.y = Math.PI * 0.34
      this.roomRoot.add(armchair.group)
      this.addContactAO(-2.05, 0.044, 0.55, 1.35, 1.35, true, 0.68)

      // 5. Round wooden coffee table generously spaced in front of sofa (ZERO clipping!)
      coffeeTable.group.position.set(0.15, 0.036, 1.15)
      this.roomRoot.add(coffeeTable.group)
      this.addContactAO(0.15, 0.044, 1.15, coffeeTable.size.x + 0.3, coffeeTable.size.z + 0.3, true, 0.68)
      const tableTopY = 0.036 + coffeeTable.size.y

      // 6. Lush indoor houseplants & antique ceramic vase with 3D plum blossom branches
      tallPlant.group.position.set(-2.65, 0, 2.32)
      this.roomRoot.add(tallPlant.group)
      this.addContactAO(-2.65, 0.008, 2.32, 0.95, 0.95, true, 0.65)

      cornerPlant.group.position.set(2.92, 0, 1.15)
      this.roomRoot.add(cornerPlant.group)
      this.addContactAO(2.92, 0.008, 1.15, 0.85, 0.85, true, 0.6)

      vase.group.position.set(0.0, cabinetTopY, -3.04)
      this.roomRoot.add(vase.group)
      this.buildPlumBlossoms(0.0, cabinetTopY + 0.36, -3.04)

      // Lived-in elderly-care storytelling props on coffee table (osmanthus pastries, reading glasses & smart pillbox)
      this.buildCoffeeTableProps(0.15, tableTopY, 1.15)
      this.buildSmartPillbox(0.58, tableTopY, 0.98)

      // === INTERACTABLE 1: Crisp Forward-Facing Family Photo Frame on Sideboard Left ===
      this.buildPhotoFrame(-0.72, cabinetTopY, -2.96)

      // === INTERACTABLE 2: Warm Rounded Walnut Vintage Radio on Sideboard Right ===
      this.buildVintageRadio(0.72, cabinetTopY, -2.94)

      // === INTERACTABLE 3: Real Blender Ceramic Tea Set on a Carved Rosewood Tea Tray ===
      const teaWrapper = new THREE.Group()
      teaWrapper.position.set(0.15, tableTopY, 1.15)

      const trayW = 0.96
      const trayD = 0.64
      const trayBase = new THREE.Mesh(
        new RoundedBoxGeometry(trayW, 0.022, trayD, 3, 0.008),
        this.rosewoodMat,
      )
      trayBase.position.y = 0.011
      trayBase.castShadow = true
      trayBase.receiveShadow = true
      teaWrapper.add(trayBase)

      // Refined raised tray rims & slim brass corner inlays (fits cleanly inside round coffee table)
      const rimLongGeo = new RoundedBoxGeometry(trayW, 0.036, 0.024, 2, 0.007)
      const rimShortGeo = new RoundedBoxGeometry(0.024, 0.036, trayD, 2, 0.007)
      for (const rz of [-trayD / 2 + 0.012, trayD / 2 - 0.012]) {
        const rim = new THREE.Mesh(rimLongGeo, this.rosewoodMat)
        rim.position.set(0, 0.02, rz)
        rim.castShadow = true
        teaWrapper.add(rim)
      }
      for (const rx of [-trayW / 2 + 0.012, trayW / 2 - 0.012]) {
        const rim = new THREE.Mesh(rimShortGeo, this.rosewoodMat)
        rim.position.set(rx, 0.02, 0)
        rim.castShadow = true
        teaWrapper.add(rim)
      }
      for (const [cx, cz] of [
        [-trayW / 2 + 0.014, -trayD / 2 + 0.014],
        [trayW / 2 - 0.014, -trayD / 2 + 0.014],
        [-trayW / 2 + 0.014, trayD / 2 - 0.014],
        [trayW / 2 - 0.014, trayD / 2 - 0.014],
      ]) {
        const corner = new THREE.Mesh(
          new RoundedBoxGeometry(0.034, 0.04, 0.034, 2, 0.006),
          this.brassMat,
        )
        corner.position.set(cx, 0.021, cz)
        teaWrapper.add(corner)
      }

      teaSet.group.scale.setScalar(0.76)
      teaSet.group.position.y = 0.022
      teaWrapper.add(teaSet.group)
      this.attachTeaSteam(teaWrapper, teaSet.size.y * 0.76 + 0.022)
      this.registerInteractable('interact_tea', teaWrapper, [0, teaSet.size.y * 0.76 + 0.32, 0])

      this.callbacks.onModelsReady?.()
    } catch (err) {
      console.error('Failed to load cozy home glTF models:', err)
      this.callbacks.onModelsReady?.()
    }
  }

  private buildPhotoFrame(x: number, y: number, z: number): void {
    const group = new THREE.Group()
    group.position.set(x, y, z)
    group.rotation.y = 0.16

    const { canvas, texture } = createFamilyPhotoTexture('classic')
    this.photoCanvas = canvas
    this.photoTexture = texture

    const frameW = 0.78
    const frameH = 0.58
    const outer = new THREE.Mesh(new RoundedBoxGeometry(frameW, frameH, 0.06, 4, 0.02), this.rosewoodMat)
    outer.position.set(0, frameH / 2 + 0.01, 0)
    outer.castShadow = true
    group.add(outer)

    this.photoGlowMat = new THREE.MeshStandardMaterial({
      color: '#F5C469',
      emissive: '#FFB833',
      emissiveIntensity: 0.45,
      roughness: 0.25,
      metalness: 0.4,
    })
    const glowRim = new THREE.Mesh(new RoundedBoxGeometry(frameW - 0.065, frameH - 0.065, 0.066, 2, 0.012), this.photoGlowMat)
    glowRim.position.set(0, frameH / 2 + 0.01, 0.004)
    group.add(glowRim)

    this.photoPlaneMat = new THREE.MeshStandardMaterial({ map: this.photoTexture, roughness: 0.16 })
    const photoPlane = new THREE.Mesh(
      new THREE.PlaneGeometry(frameW - 0.12, frameH - 0.12),
      this.photoPlaneMat,
    )
    photoPlane.position.set(0, frameH / 2 + 0.01, 0.04)
    group.add(photoPlane)

    const stand = new THREE.Mesh(new RoundedBoxGeometry(0.18, 0.4, 0.04, 2, 0.01), this.rosewoodMat)
    stand.position.set(0, 0.21, -0.12)
    stand.rotation.x = 0.38
    group.add(stand)

    this.registerInteractable('interact_photo_frame', group, [0, frameH + 0.22, 0])
  }

  /** Upgraded Vintage Brass Gramophone with spinning vinyl record & sculpted horn */
  private buildVintageRadio(x: number, y: number, z: number): void {
    const group = new THREE.Group()
    group.position.set(x, y, z)
    group.rotation.y = -0.22

    // Carved walnut turntable base
    const base = new THREE.Mesh(new RoundedBoxGeometry(0.46, 0.2, 0.4, 4, 0.03), this.walnutMat)
    base.position.set(0, 0.11, 0)
    base.castShadow = true
    base.receiveShadow = true
    group.add(base)

    const trimRim = new THREE.Mesh(new RoundedBoxGeometry(0.49, 0.032, 0.43, 3, 0.012), this.rosewoodMat)
    trimRim.position.set(0, 0.025, 0)
    group.add(trimRim)

    const topRim = new THREE.Mesh(new RoundedBoxGeometry(0.475, 0.024, 0.415, 3, 0.01), this.brassMat)
    topRim.position.set(0, 0.21, 0)
    group.add(topRim)

    // Front brass grille & speed knob (keeps warm glowing nostalgia)
    const grille = new THREE.Mesh(
      new RoundedBoxGeometry(0.24, 0.1, 0.02, 2, 0.008),
      new THREE.MeshStandardMaterial({ map: createRadioGrilleTexture(), roughness: 0.55 }),
    )
    grille.position.set(-0.07, 0.11, 0.2)
    group.add(grille)

    const dialTex = createRadioDialTexture()
    const dial = new THREE.Mesh(
      new RoundedBoxGeometry(0.12, 0.06, 0.018, 2, 0.006),
      new THREE.MeshStandardMaterial({
        map: dialTex,
        emissiveMap: dialTex,
        emissive: '#FFCA6B',
        emissiveIntensity: 0.72,
        roughness: 0.2,
      }),
    )
    dial.position.set(0.13, 0.13, 0.2)
    group.add(dial)

    const knob = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.028, 0.036, 18), this.brassMat)
    knob.rotation.x = Math.PI / 2
    knob.position.set(0.13, 0.075, 0.205)
    group.add(knob)

    // Spinning glossy black vinyl record platter with crimson center label
    this.vinylRecord = new THREE.Group()
    this.vinylRecord.position.set(-0.02, 0.232, 0.02)

    const platter = new THREE.Mesh(
      new THREE.CylinderGeometry(0.165, 0.165, 0.012, 36),
      new THREE.MeshStandardMaterial({ color: '#171515', roughness: 0.18, metalness: 0.45 }),
    )
    this.vinylRecord.add(platter)

    const grooveRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.115, 0.003, 6, 36),
      new THREE.MeshStandardMaterial({ color: '#333030', roughness: 0.25, metalness: 0.6 }),
    )
    grooveRing.rotation.x = Math.PI / 2
    grooveRing.position.y = 0.007
    this.vinylRecord.add(grooveRing)

    const label = new THREE.Mesh(
      new THREE.CylinderGeometry(0.056, 0.056, 0.014, 24),
      new THREE.MeshStandardMaterial({ color: '#C43E2D', roughness: 0.45 }),
    )
    this.vinylRecord.add(label)

    // Tiny golden dot on label so rotation is visually unmistakable
    const marker = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 0.016, 10), this.brassMat)
    marker.position.set(0.032, 0.002, 0)
    this.vinylRecord.add(marker)

    const spindle = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.03, 10), this.brassMat)
    spindle.position.y = 0.012
    this.vinylRecord.add(spindle)
    group.add(this.vinylRecord)

    // Brass tonearm resting on the vinyl groove
    const tonearmPivot = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.028, 0.06, 14), this.brassMat)
    tonearmPivot.position.set(0.16, 0.24, -0.11)
    group.add(tonearmPivot)

    const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.19, 10), this.brassMat)
    arm.rotation.set(Math.PI / 2, 0, 0.58)
    arm.position.set(0.11, 0.265, -0.02)
    group.add(arm)

    // Sculpted brass horn bracket + curved neck + flared morning-glory bell
    const hornNeckCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0.14, 0.24, -0.12),
      new THREE.Vector3(0.18, 0.38, -0.14),
      new THREE.Vector3(0.11, 0.52, -0.08),
      new THREE.Vector3(0.02, 0.56, 0.01),
    ])
    const hornNeck = new THREE.Mesh(new THREE.TubeGeometry(hornNeckCurve, 22, 0.022, 12, false), this.brassMat)
    hornNeck.castShadow = true
    group.add(hornNeck)

    const bellPoints = [
      new THREE.Vector2(0.024, 0),
      new THREE.Vector2(0.045, 0.08),
      new THREE.Vector2(0.095, 0.18),
      new THREE.Vector2(0.175, 0.27),
      new THREE.Vector2(0.22, 0.31),
    ]
    const hornBellMat = new THREE.MeshStandardMaterial({
      color: '#E6B65A',
      roughness: 0.22,
      metalness: 0.86,
      side: THREE.DoubleSide,
    })
    const hornBell = new THREE.Mesh(new THREE.LatheGeometry(bellPoints, 32), hornBellMat)
    hornBell.position.set(0.02, 0.56, 0.01)
    hornBell.rotation.set(Math.PI * 0.46, 0, 0.22)
    hornBell.castShadow = true
    group.add(hornBell)

    this.attachRadioNotes(group, 0.66)
    this.registerInteractable('interact_radio', group, [0, 0.96, 0])
  }

  private attachRadioNotes(parent: THREE.Group, baseH: number): void {
    const noteShape = new THREE.Shape()
    noteShape.absellipse(0, 0, 0.038, 0.028, 0, Math.PI * 2, false, 0.35)
    const noteHeadGeo = new THREE.ExtrudeGeometry(noteShape, {
      depth: 0.018,
      bevelEnabled: true,
      bevelSize: 0.004,
      bevelThickness: 0.004,
    })

    const noteConfigs: [number, number, number, string, number][] = [
      [-0.12, baseH + 0.1, 0.03, '#FFD65A', 0],
      [0.05, baseH + 0.18, 0.05, '#FFA361', 2.1],
      [0.16, baseH + 0.09, -0.03, '#FFE58F', 4.2],
    ]
    for (const [nx, ny, nz, col, phase] of noteConfigs) {
      const note = new THREE.Group()
      const mat = new THREE.MeshStandardMaterial({
        color: col,
        emissive: col,
        emissiveIntensity: 1.0,
        roughness: 0.2,
      })
      const head = new THREE.Mesh(noteHeadGeo, mat)
      const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.13, 8), mat)
      stem.position.set(0.032, 0.065, 0.008)
      const flag = new THREE.Mesh(new RoundedBoxGeometry(0.06, 0.022, 0.016, 2, 0.004), mat)
      flag.position.set(0.056, 0.118, 0.008)
      flag.rotation.z = -0.35
      note.add(head, stem, flag)
      note.position.set(nx, ny, nz)
      parent.add(note)
      this.radioNotes.push({
        mesh: note,
        basePos: new THREE.Vector3(nx, ny, nz),
        phase,
        speed: 1.5,
      })
    }
  }

  private attachTeaSteam(parent: THREE.Group, baseH: number): void {
    const steamTex = createSteamSpriteTexture()
    for (let i = 0; i < 7; i++) {
      const mat = new THREE.SpriteMaterial({
        map: steamTex,
        transparent: true,
        opacity: 0.34,
        depthWrite: false,
      })
      const sprite = new THREE.Sprite(mat)
      const basePos = new THREE.Vector3((i % 2 === 0 ? -0.05 : 0.06), baseH * 0.72, (i % 3 - 1) * 0.04)
      sprite.position.copy(basePos)
      sprite.scale.set(0.14, 0.14, 1)
      parent.add(sprite)
      this.teaSteam.push({
        sprite,
        basePos,
        phase: (i / 7) * Math.PI * 2,
        speed: 0.68 + (i % 3) * 0.12,
      })
    }
  }

  private buildChineseWindow(): void {
    const winGroup = new THREE.Group()
    winGroup.position.set(-3.56, 2.3, 0)

    const topBar = new THREE.Mesh(new RoundedBoxGeometry(0.28, 0.12, 3.0, 2, 0.02), this.rosewoodMat)
    topBar.position.set(0, 0.94, 0)
    const botBar = new THREE.Mesh(new RoundedBoxGeometry(0.42, 0.12, 3.16, 3, 0.025), this.rosewoodMat)
    botBar.position.set(0.08, -0.94, 0)
    const leftBar = new THREE.Mesh(new RoundedBoxGeometry(0.28, 1.92, 0.12, 2, 0.02), this.rosewoodMat)
    leftBar.position.set(0, 0, -1.44)
    const rightBar = new THREE.Mesh(new RoundedBoxGeometry(0.28, 1.92, 0.12, 2, 0.02), this.rosewoodMat)
    rightBar.position.set(0, 0, 1.44)
    winGroup.add(topBar, botBar, leftBar, rightBar)

    for (const z of [-0.72, 0, 0.72]) {
      const vBar = new THREE.Mesh(new THREE.BoxGeometry(0.065, 1.82, 0.045), this.walnutMat)
      vBar.position.set(0, 0, z)
      vBar.castShadow = true
      winGroup.add(vBar)
    }
    for (const y of [-0.45, 0, 0.45]) {
      const hBar = new THREE.Mesh(new THREE.BoxGeometry(0.065, 0.045, 2.78), this.walnutMat)
      hBar.position.set(0, y, 0)
      hBar.castShadow = true
      winGroup.add(hBar)
    }
    const centerRing = new THREE.Mesh(new THREE.TorusGeometry(0.32, 0.024, 10, 32), this.rosewoodMat)
    centerRing.rotation.y = Math.PI / 2
    winGroup.add(centerRing)

    // Subtle translucent window glass so you look right through onto the 3D courtyard balcony
    const glass = new THREE.Mesh(
      new THREE.PlaneGeometry(2.78, 1.82),
      new THREE.MeshStandardMaterial({
        color: '#FFF6E0',
        transparent: true,
        opacity: 0.14,
        roughness: 0.08,
        metalness: 0.15,
        side: THREE.DoubleSide,
      }),
    )
    glass.rotation.y = Math.PI / 2
    glass.position.set(-0.09, 0, 0)
    winGroup.add(glass)

    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.026, 0.026, 3.65, 16), this.rosewoodMat)
    rod.rotation.x = Math.PI / 2
    rod.position.set(0.34, 1.14, 0)
    winGroup.add(rod)

    for (const fz of [-1.85, 1.85]) {
      const finial = new THREE.Mesh(new THREE.SphereGeometry(0.052, 16, 16), this.brassMat)
      finial.position.set(0.34, 1.14, fz)
      winGroup.add(finial)
    }

    const curtainMat = new THREE.MeshStandardMaterial({
      color: '#FBF2E1',
      roughness: 0.85,
      transparent: true,
      opacity: 0.86,
      side: THREE.DoubleSide,
    })
    for (const [cz, sign] of [[-1.32, -1], [1.32, 1]] as [number, -1 | 1][]) {
      const curtain = new THREE.Mesh(createSculptedCurtainGeometry(0.76, 2.16, sign), curtainMat)
      curtain.position.set(0.36, 0.04, cz)
      curtain.rotation.y = Math.PI / 2
      curtain.castShadow = true
      winGroup.add(curtain)
      this.curtains.push(curtain)
    }

    const beamTex = createSunbeamGradientTexture()
    this.sunBeamMat = new THREE.MeshBasicMaterial({
      map: beamTex,
      color: '#FFEAC2',
      transparent: true,
      opacity: 0.3,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    })
    for (const bz of [-0.52, 0.44]) {
      const beam = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 1.65), this.sunBeamMat)
      beam.position.set(1.52, -0.58, bz)
      beam.rotation.y = Math.PI * 0.08
      beam.rotation.z = -0.36
      winGroup.add(beam)
    }

    this.roomRoot.add(winGroup)
  }

  /** 3D Sunlit Chinese Courtyard Balcony outside the left window (timber deck, railing, swaying bamboo, stone lantern & distant sky) */
  private buildCourtyardBalcony(): void {
    const balcony = new THREE.Group()
    const deckMat = new THREE.MeshStandardMaterial({ color: '#7D5434', roughness: 0.72 })
    const stoneMat = new THREE.MeshStandardMaterial({ color: '#B4AA9C', roughness: 0.88 })

    // 1. Timber balcony deck extending outward from left wall
    const deck = new THREE.Mesh(new RoundedBoxGeometry(1.75, 0.28, 4.5, 3, 0.04), deckMat)
    deck.position.set(-4.65, -0.14, 0)
    deck.receiveShadow = true
    deck.castShadow = true
    balcony.add(deck)

    // 2. Chinese wooden railing along outer & side edges
    const outerTopRail = new THREE.Mesh(new RoundedBoxGeometry(0.08, 0.07, 4.42, 2, 0.015), this.rosewoodMat)
    outerTopRail.position.set(-5.42, 0.96, 0)
    const outerBotRail = new THREE.Mesh(new RoundedBoxGeometry(0.06, 0.05, 4.42, 2, 0.01), this.rosewoodMat)
    outerBotRail.position.set(-5.42, 0.16, 0)
    balcony.add(outerTopRail, outerBotRail)

    for (let bz = -2.15; bz <= 2.16; bz += 0.36) {
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.042, 0.82, 0.042), this.walnutMat)
      post.position.set(-5.42, 0.56, bz)
      post.castShadow = true
      balcony.add(post)
    }
    for (const sz of [-2.18, 2.18]) {
      const sideTop = new THREE.Mesh(new RoundedBoxGeometry(1.62, 0.07, 0.08, 2, 0.015), this.rosewoodMat)
      sideTop.position.set(-4.62, 0.96, sz)
      const cornerPost = new THREE.Mesh(new RoundedBoxGeometry(0.11, 1.06, 0.11, 2, 0.02), this.rosewoodMat)
      cornerPost.position.set(-5.42, 0.53, sz)
      balcony.add(sideTop, cornerPost)
    }

    // 3. Wooden planter box + 3D bamboo stalks & botanical leaves visible through the lattice window
    const planter = new THREE.Mesh(new RoundedBoxGeometry(0.48, 0.44, 2.7, 3, 0.02), this.rosewoodMat)
    planter.position.set(-4.95, 0.22, 0.25)
    planter.castShadow = true
    planter.receiveShadow = true
    balcony.add(planter)

    const soil = new THREE.Mesh(
      new THREE.BoxGeometry(0.4, 0.04, 2.6),
      new THREE.MeshStandardMaterial({ color: '#3E2B1E', roughness: 0.95 }),
    )
    soil.position.set(-4.95, 0.43, 0.25)
    balcony.add(soil)

    this.bambooGroup = new THREE.Group()
    this.bambooGroup.position.set(-4.95, 0.44, 0.25)
    const stalkMat = new THREE.MeshStandardMaterial({ color: '#5D8748', roughness: 0.52 })
    const leafMat = new THREE.MeshStandardMaterial({
      color: '#6C9B52',
      roughness: 0.58,
      side: THREE.DoubleSide,
    })
    const leafGeo = createBotanicalLeafGeometry(0.32, 0.09)

    const stalks: [number, number, number, number][] = [
      [-0.08, -0.95, 2.65, 0.05],
      [0.06, -0.52, 2.95, -0.04],
      [-0.04, -0.08, 2.45, 0.03],
      [0.08, 0.36, 3.05, -0.06],
      [-0.06, 0.78, 2.75, 0.04],
      [0.04, 1.12, 2.35, -0.03],
    ]
    for (const [sx, sz, sh, tilt] of stalks) {
      const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.032, sh, 10), stalkMat)
      stalk.position.set(sx, sh / 2, sz)
      stalk.rotation.z = tilt
      stalk.castShadow = true
      this.bambooGroup.add(stalk)

      // Leaf clusters along upper half visible right outside the window
      for (const ly of [sh * 0.58, sh * 0.76, sh * 0.92]) {
        for (let k = 0; k < 3; k++) {
          const leaf = new THREE.Mesh(leafGeo, leafMat)
          leaf.position.set(sx, ly, sz)
          leaf.rotation.set(0.55 + k * 0.2, k * 2.1 + sz, 0.4)
          this.bambooGroup.add(leaf)
        }
      }
    }
    balcony.add(this.bambooGroup)

    // 4. Traditional Chinese stone courtyard lantern (glows warmly at dusk & night)
    const lantern = new THREE.Group()
    lantern.position.set(-4.72, 0, -1.55)
    const lBase = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.26, 0.16, 6), stoneMat)
    lBase.position.y = 0.08
    const lPillar = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.1, 0.86, 6), stoneMat)
    lPillar.position.y = 0.58
    const lPlatform = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.16, 0.12, 6), stoneMat)
    lPlatform.position.y = 1.06
    this.courtyardLanternMat = new THREE.MeshStandardMaterial({
      color: '#FFF4D8',
      emissive: '#FFAE48',
      emissiveIntensity: 0.25,
      roughness: 0.5,
    })
    const lCore = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.28, 6), this.courtyardLanternMat)
    lCore.position.y = 1.26
    const lRoof = new THREE.Mesh(new THREE.ConeGeometry(0.32, 0.22, 6), stoneMat)
    lRoof.position.y = 1.5
    lantern.add(lBase, lPillar, lPlatform, lCore, lRoof)

    this.courtyardLanternLight = new THREE.PointLight('#FFAE52', 0.2, 5.2, 1.6)
    this.courtyardLanternLight.position.set(0, 1.28, 0)
    lantern.add(this.courtyardLanternLight)
    balcony.add(lantern)

    // 5. Distant dynamic sky backdrop standing behind the 3D courtyard balcony
    const { canvas: winCanvas, texture: windowBackdropTex } = createWindowBackdropTexture('afternoon')
    this.windowCanvas = winCanvas
    this.windowTexture = windowBackdropTex
    const skyBackdrop = new THREE.Mesh(
      new THREE.PlaneGeometry(4.45, 3.65),
      new THREE.MeshBasicMaterial({
        map: windowBackdropTex,
        side: THREE.DoubleSide,
      }),
    )
    skyBackdrop.rotation.y = Math.PI / 2
    skyBackdrop.position.set(-5.68, 2.12, 0)
    balcony.add(skyBackdrop)

    this.roomRoot.add(balcony)
  }

  /** Real-time Chinese rosewood pendulum wall clock synced to local system time */
  private buildWallClock(): void {
    const group = new THREE.Group()
    group.position.set(-3.45, 2.66, -2.42)
    group.rotation.y = Math.PI / 2

    const outerCase = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.36, 0.08, 36), this.rosewoodMat)
    outerCase.rotation.x = Math.PI / 2
    outerCase.castShadow = true
    group.add(outerCase)

    const brassRing = new THREE.Mesh(new THREE.TorusGeometry(0.33, 0.014, 12, 42), this.brassMat)
    brassRing.position.z = 0.042
    group.add(brassRing)

    const dial = new THREE.Mesh(
      new THREE.CircleGeometry(0.32, 36),
      new THREE.MeshStandardMaterial({ map: createClockFaceTexture(), roughness: 0.45 }),
    )
    dial.position.z = 0.043
    group.add(dial)

    const handMat = new THREE.MeshStandardMaterial({ color: '#2B180C', roughness: 0.35 })
    const secMat = new THREE.MeshStandardMaterial({ color: '#C43828', roughness: 0.35 })

    // Hour hand pivot
    this.clockHourHand = new THREE.Group()
    this.clockHourHand.position.z = 0.052
    const hMesh = new THREE.Mesh(new THREE.BoxGeometry(0.022, 0.16, 0.008), handMat)
    hMesh.position.y = 0.065
    this.clockHourHand.add(hMesh)
    group.add(this.clockHourHand)

    // Minute hand pivot
    this.clockMinuteHand = new THREE.Group()
    this.clockMinuteHand.position.z = 0.058
    const mMesh = new THREE.Mesh(new THREE.BoxGeometry(0.015, 0.23, 0.008), handMat)
    mMesh.position.y = 0.1
    this.clockMinuteHand.add(mMesh)
    group.add(this.clockMinuteHand)

    // Second hand pivot
    this.clockSecondHand = new THREE.Group()
    this.clockSecondHand.position.z = 0.064
    const sMesh = new THREE.Mesh(new THREE.BoxGeometry(0.007, 0.26, 0.006), secMat)
    sMesh.position.y = 0.095
    this.clockSecondHand.add(sMesh)
    group.add(this.clockSecondHand)

    const centerCap = new THREE.Mesh(new THREE.SphereGeometry(0.02, 12, 12), this.brassMat)
    centerCap.position.z = 0.068
    group.add(centerCap)

    // Swinging brass pendulum beneath clock case
    this.clockPendulum = new THREE.Group()
    this.clockPendulum.position.set(0, -0.26, 0.01)
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.36, 8), this.brassMat)
    rod.position.y = -0.18
    const bob = new THREE.Mesh(new THREE.CylinderGeometry(0.065, 0.065, 0.022, 24), this.brassMat)
    bob.rotation.x = Math.PI / 2
    bob.position.y = -0.36
    this.clockPendulum.add(rod, bob)
    group.add(this.clockPendulum)

    this.roomRoot.add(group)
  }

  /** Carved rosewood side table & openable Memory Keepsake Box beside the armchair */
  private buildMemoryBox(): void {
    const group = new THREE.Group()
    group.position.set(-2.45, 0, -0.68)
    this.addContactAO(-2.45, 0.008, -0.68, 0.72, 0.72, true, 0.6)

    // Refined Chinese round side table
    const top = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.3, 0.045, 32), this.rosewoodMat)
    top.position.y = 0.64
    top.castShadow = true
    top.receiveShadow = true
    group.add(top)

    const apron = new THREE.Mesh(new THREE.TorusGeometry(0.24, 0.018, 8, 28), this.rosewoodMat)
    apron.rotation.x = Math.PI / 2
    apron.position.y = 0.56
    group.add(apron)

    for (let i = 0; i < 4; i++) {
      const ang = (i * Math.PI) / 2 + Math.PI / 4
      const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.016, 0.63, 10), this.rosewoodMat)
      leg.position.set(Math.cos(ang) * 0.22, 0.315, Math.sin(ang) * 0.22)
      leg.castShadow = true
      group.add(leg)
    }

    // Carved keepsake chest resting on top of the side table
    const chest = new THREE.Group()
    chest.position.set(0, 0.665, 0)
    chest.rotation.y = 0.42

    const boxBody = new THREE.Mesh(new RoundedBoxGeometry(0.34, 0.14, 0.24, 3, 0.018), this.rosewoodMat)
    boxBody.position.y = 0.07
    boxBody.castShadow = true
    chest.add(boxBody)

    const velvet = new THREE.Mesh(
      new THREE.BoxGeometry(0.3, 0.02, 0.2),
      new THREE.MeshStandardMaterial({ color: '#8C2D28', roughness: 0.92 }),
    )
    velvet.position.y = 0.135
    chest.add(velvet)

    // Slightly ajar lid revealing warm nostalgic treasures inside
    const lidPivot = new THREE.Group()
    lidPivot.position.set(0, 0.14, -0.115)
    lidPivot.rotation.x = -0.62
    const lid = new THREE.Mesh(new RoundedBoxGeometry(0.35, 0.04, 0.245, 3, 0.015), this.rosewoodMat)
    lid.position.set(0, 0.02, 0.115)
    lid.castShadow = true
    lidPivot.add(lid)
    chest.add(lidPivot)

    // Brass front clasp & tiny golden pocket watch peeking out
    const clasp = new THREE.Mesh(new RoundedBoxGeometry(0.055, 0.045, 0.02, 2, 0.005), this.brassMat)
    clasp.position.set(0, 0.11, 0.122)
    chest.add(clasp)

    const watch = new THREE.Mesh(new THREE.CylinderGeometry(0.042, 0.042, 0.018, 20), this.brassMat)
    watch.position.set(-0.05, 0.155, 0.02)
    watch.rotation.z = 0.25
    chest.add(watch)

    const scroll = new THREE.Mesh(
      new THREE.CylinderGeometry(0.02, 0.02, 0.16, 12),
      new THREE.MeshStandardMaterial({ color: '#F5E4C3', roughness: 0.75 }),
    )
    scroll.rotation.z = Math.PI / 2
    scroll.rotation.y = -0.2
    scroll.position.set(0.05, 0.16, -0.02)
    chest.add(scroll)

    group.add(chest)
    this.registerInteractable('interact_memory_box', group, [0, 1.12, 0])
  }

  /** Elderly-friendly smart 3-compartment pillbox with breathing reminder LED ring */
  private buildSmartPillbox(x: number, y: number, z: number): void {
    const group = new THREE.Group()
    group.position.set(x, y, z)
    group.rotation.y = -0.35

    const shellMat = new THREE.MeshStandardMaterial({ color: '#FFFDF8', roughness: 0.22, metalness: 0.05 })
    const body = new THREE.Mesh(new RoundedBoxGeometry(0.24, 0.056, 0.14, 4, 0.02), shellMat)
    body.position.y = 0.028
    body.castShadow = true
    body.receiveShadow = true
    group.add(body)

    // Morning / Noon / Evening soft-coded compartments
    const lidColors = ['#F2B84B', '#58A883', '#E07A5F']
    for (let i = 0; i < 3; i++) {
      const cap = new THREE.Mesh(
        new RoundedBoxGeometry(0.064, 0.016, 0.1, 2, 0.006),
        new THREE.MeshStandardMaterial({ color: lidColors[i], roughness: 0.35 }),
      )
      cap.position.set(-0.072 + i * 0.072, 0.06, 0)
      group.add(cap)
    }

    // Soft breathing emerald LED reminder halo around base
    this.pillboxGlowMat = new THREE.MeshStandardMaterial({
      color: '#48C78E',
      emissive: '#38B87C',
      emissiveIntensity: 0.8,
      roughness: 0.2,
    })
    const ledRing = new THREE.Mesh(new RoundedBoxGeometry(0.252, 0.012, 0.152, 3, 0.006), this.pillboxGlowMat)
    ledRing.position.y = 0.012
    group.add(ledRing)

    this.registerInteractable('interact_pillbox', group, [0, 0.24, 0])
  }

  /** Weather particle systems: Jiangnan rain lines & drifting spring plum petals */
  private buildWeatherSystems(): void {
    // 1. 3D Falling Rain Lines outside the Chinese window over the courtyard balcony
    const rainCount = 220
    this.rainPositions = new Float32Array(rainCount * 6)
    for (let i = 0; i < rainCount; i++) {
      const rx = -5.5 + Math.random() * 1.75
      const ry = Math.random() * 4.2
      const rz = -2.2 + Math.random() * 4.4
      this.rainPositions[i * 6] = rx
      this.rainPositions[i * 6 + 1] = ry
      this.rainPositions[i * 6 + 2] = rz
      this.rainPositions[i * 6 + 3] = rx + 0.05
      this.rainPositions[i * 6 + 4] = ry - 0.24
      this.rainPositions[i * 6 + 5] = rz + 0.03
    }
    const rainGeo = new THREE.BufferGeometry()
    rainGeo.setAttribute('position', new THREE.BufferAttribute(this.rainPositions, 3))
    const rainMat = new THREE.LineBasicMaterial({
      color: '#D8EAFF',
      transparent: true,
      opacity: 0.58,
    })
    this.rainLines = new THREE.LineSegments(rainGeo, rainMat)
    this.rainLines.visible = false
    this.scene.add(this.rainLines)

    // 2. 3D Drifting Spring Plum/Cherry Petals
    this.petalsGroup = new THREE.Group()
    this.petalsGroup.visible = false
    const petalGeo = new THREE.CircleGeometry(0.036, 7)
    petalGeo.scale(1.3, 0.8, 1)
    const petalColors = ['#FFB6C1', '#FF9EAD', '#FFD6DF', '#F78CA2']
    for (let i = 0; i < 65; i++) {
      const mat = new THREE.MeshStandardMaterial({
        color: petalColors[i % petalColors.length],
        roughness: 0.55,
        side: THREE.DoubleSide,
      })
      const mesh = new THREE.Mesh(petalGeo, mat)
      mesh.position.set(
        -5.3 + Math.random() * 5.8,
        0.5 + Math.random() * 3.6,
        -2.4 + Math.random() * 4.8,
      )
      mesh.rotation.set(Math.random() * Math.PI, Math.random() * Math.PI, Math.random() * Math.PI)
      this.petalsGroup.add(mesh)
      this.petalItems.push({
        mesh,
        speedY: 0.26 + Math.random() * 0.24,
        driftX: 0.16 + Math.random() * 0.18,
        phase: Math.random() * Math.PI * 2,
        rotSpeed: 1.2 + Math.random() * 1.4,
      })
    }
    this.scene.add(this.petalsGroup)
  }

  private buildWallPainting(): void {
    const group = new THREE.Group()
    group.position.set(0.0, 2.86, -3.48)

    const outerFrame = new THREE.Mesh(new THREE.TorusGeometry(0.66, 0.045, 18, 56), this.rosewoodMat)
    outerFrame.castShadow = true
    group.add(outerFrame)

    const innerBrass = new THREE.Mesh(new THREE.TorusGeometry(0.615, 0.012, 12, 56), this.brassMat)
    innerBrass.position.z = 0.02
    group.add(innerBrass)

    const painting = new THREE.Mesh(
      new THREE.CircleGeometry(0.615, 56),
      new THREE.MeshStandardMaterial({ map: createChinesePaintingTexture(), roughness: 0.78 }),
    )
    painting.position.z = 0.012
    group.add(painting)

    this.roomRoot.add(group)
  }

  private buildRug(rugTex: THREE.CanvasTexture): void {
    const group = new THREE.Group()
    group.position.set(0.05, 0.024, 0.72)

    const rug = new THREE.Mesh(
      new RoundedBoxGeometry(4.5, 0.036, 3.55, 3, 0.014),
      new THREE.MeshStandardMaterial({ map: rugTex, roughness: 0.92 }),
    )
    rug.receiveShadow = true
    group.add(rug)

    const tasselMat = new THREE.MeshStandardMaterial({ color: '#EFE0C7', roughness: 0.9 })
    for (const side of [-2.28, 2.28]) {
      for (let tz = -1.62; tz <= 1.62; tz += 0.16) {
        const tassel = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.01, 0.04), tasselMat)
        tassel.position.set(side, -0.008, tz)
        group.add(tassel)
      }
    }

    this.roomRoot.add(group)
  }

  private buildFloorLamp(): void {
    this.addContactAO(2.88, 0.008, -2.52, 0.95, 0.95, true, 0.65)
    const lamp = new THREE.Group()
    lamp.position.set(2.88, 0, -2.52)

    const basePoints = [
      new THREE.Vector2(0.01, 0),
      new THREE.Vector2(0.28, 0),
      new THREE.Vector2(0.26, 0.05),
      new THREE.Vector2(0.11, 0.14),
      new THREE.Vector2(0.042, 0.22),
      new THREE.Vector2(0.034, 1.88),
      new THREE.Vector2(0.058, 1.95),
    ]
    const stand = new THREE.Mesh(new THREE.LatheGeometry(basePoints, 32), this.rosewoodMat)
    stand.castShadow = true
    lamp.add(stand)

    for (const cy of [0.22, 1.05, 1.76]) {
      const collar = new THREE.Mesh(new THREE.TorusGeometry(0.04, 0.01, 10, 24), this.brassMat)
      collar.rotation.x = Math.PI / 2
      collar.position.y = cy
      lamp.add(collar)
    }

    this.lampShadeMat = new THREE.MeshStandardMaterial({
      color: '#FFF0CC',
      emissive: '#FFAE48',
      emissiveIntensity: 0.7,
      roughness: 0.65,
      side: THREE.DoubleSide,
    })
    const shadeGeo = new THREE.CylinderGeometry(0.22, 0.42, 0.48, 56, 1, true)
    const pos = shadeGeo.attributes.position
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i)
      const z = pos.getZ(i)
      const angle = Math.atan2(z, x)
      const pleat = 1 + Math.sin(angle * 24) * 0.034
      pos.setX(i, x * pleat)
      pos.setZ(i, z * pleat)
    }
    shadeGeo.computeVertexNormals()
    const shade = new THREE.Mesh(shadeGeo, this.lampShadeMat)
    shade.position.set(0, 2.04, 0)
    shade.castShadow = true
    lamp.add(shade)

    // Refined brass trim rings & inner spider spokes so top of shade looks finished from above
    const topRim = new THREE.Mesh(new THREE.TorusGeometry(0.222, 0.009, 10, 48), this.brassMat)
    topRim.rotation.x = Math.PI / 2
    topRim.position.y = 2.28
    lamp.add(topRim)

    const botRim = new THREE.Mesh(new THREE.TorusGeometry(0.422, 0.01, 10, 48), this.brassMat)
    botRim.rotation.x = Math.PI / 2
    botRim.position.y = 1.8
    lamp.add(botRim)

    for (let s = 0; s < 3; s++) {
      const spoke = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, 0.22, 6), this.brassMat)
      spoke.rotation.z = Math.PI / 2
      spoke.rotation.y = (s * Math.PI * 2) / 3
      spoke.position.set(Math.cos((s * Math.PI * 2) / 3) * 0.11, 2.26, -Math.sin((s * Math.PI * 2) / 3) * 0.11)
      lamp.add(spoke)
    }

    const finial = new THREE.Mesh(new THREE.SphereGeometry(0.026, 14, 14), this.brassMat)
    finial.position.y = 2.31
    lamp.add(finial)

    const bulb = new THREE.Mesh(
      new THREE.SphereGeometry(0.08, 16, 16),
      new THREE.MeshBasicMaterial({ color: '#FFF5D0' }),
    )
    bulb.position.set(0, 1.98, 0)
    lamp.add(bulb)

    this.roomRoot.add(lamp)
  }

  private registerInteractable(id: InteractableId, obj: THREE.Object3D, anchorOffset: [number, number, number]): void {
    obj.name = id
    this.interactables.set(id, obj)

    const anchor = new THREE.Object3D()
    anchor.position.set(...anchorOffset)
    obj.add(anchor)
    this.labelAnchors.set(id, anchor)

    this.roomRoot.add(obj)
  }

  private buildWallCalendar(): void {
    const group = new THREE.Group()
    group.position.set(2.48, 2.74, -3.45)

    this.calendarPivot = new THREE.Group()
    this.calendarPivot.position.set(0, 0.46, 0)
    group.add(this.calendarPivot)

    const { canvas, texture } = createCalendarTexture(false)
    this.calendarCanvas = canvas
    this.calendarTexture = texture

    const hanger = new THREE.Mesh(new RoundedBoxGeometry(0.82, 0.09, 0.07, 2, 0.02), this.rosewoodMat)
    hanger.position.set(0, 0, 0.02)
    this.calendarPivot.add(hanger)

    const paperBlock = new THREE.Mesh(
      new RoundedBoxGeometry(0.76, 0.94, 0.055, 2, 0.01),
      new THREE.MeshStandardMaterial({ color: '#F5ECDC', roughness: 0.85 }),
    )
    paperBlock.position.set(0, -0.49, 0.015)
    paperBlock.castShadow = true
    this.calendarPivot.add(paperBlock)

    const frontSheet = new THREE.Mesh(
      new THREE.PlaneGeometry(0.73, 0.91),
      new THREE.MeshStandardMaterial({ map: this.calendarTexture, roughness: 0.7 }),
    )
    frontSheet.position.set(0, -0.49, 0.046)
    this.calendarPivot.add(frontSheet)

    this.registerInteractable('interact_calendar', group, [0, 0.65, 0.1])
  }

  private buildCompanionCat(): void {
    const group = new THREE.Group()
    group.position.set(1.02, 0.45, -0.82)
    group.rotation.y = 0.12
    group.scale.setScalar(0.74)

    this.companionGroup = new THREE.Group()
    group.add(this.companionGroup)

    const porcelainMat = new THREE.MeshStandardMaterial({ color: '#FFFBF3', roughness: 0.16, metalness: 0.06 })
    const earInnerMat = new THREE.MeshStandardMaterial({ color: '#F5B5A4', roughness: 0.42 })
    const scarfMat = new THREE.MeshStandardMaterial({ color: '#D6653E', roughness: 0.78 })

    const body = new THREE.Mesh(new THREE.SphereGeometry(0.32, 36, 28), porcelainMat)
    body.scale.set(1, 0.95, 0.92)
    body.position.set(0, 0.28, 0)
    body.castShadow = true
    this.companionGroup.add(body)

    for (const [ax, rz, ry] of [[-0.27, 0.52, 0.36], [0.27, -0.52, -0.36]]) {
      const arm = new THREE.Mesh(new THREE.CapsuleGeometry(0.058, 0.13, 10, 16), porcelainMat)
      arm.position.set(ax, 0.32, 0.14)
      arm.rotation.set(-0.35, ry, rz)
      arm.castShadow = true
      this.companionGroup.add(arm)
    }
    for (const px of [-0.14, 0.14]) {
      const paw = new THREE.Mesh(new THREE.SphereGeometry(0.084, 16, 14), porcelainMat)
      paw.scale.set(1, 0.68, 1.25)
      paw.position.set(px, 0.065, 0.2)
      this.companionGroup.add(paw)
      const pad = new THREE.Mesh(new THREE.SphereGeometry(0.044, 12, 10), earInnerMat)
      pad.scale.set(1, 0.55, 0.8)
      pad.position.set(px, 0.06, 0.275)
      this.companionGroup.add(pad)
    }

    const tailCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0.08, 0.14, -0.26),
      new THREE.Vector3(0.24, 0.22, -0.34),
      new THREE.Vector3(0.32, 0.38, -0.28),
    ])
    this.companionTail = new THREE.Mesh(new THREE.TubeGeometry(tailCurve, 16, 0.034, 12, false), porcelainMat)
    this.companionGroup.add(this.companionTail)

    const scarf = new THREE.Mesh(new THREE.TorusGeometry(0.24, 0.044, 14, 32), scarfMat)
    scarf.rotation.x = Math.PI / 2
    scarf.position.set(0, 0.5, 0.02)
    this.companionGroup.add(scarf)

    // Cozy knitted scarf drape tail tucked to the side
    const scarfTail = new THREE.Mesh(new RoundedBoxGeometry(0.095, 0.19, 0.042, 3, 0.018), scarfMat)
    scarfTail.position.set(0.14, 0.4, 0.23)
    scarfTail.rotation.set(-0.18, 0.24, -0.22)
    this.companionGroup.add(scarfTail)

    const bell = new THREE.Mesh(new THREE.SphereGeometry(0.056, 16, 16), this.brassMat)
    bell.position.set(0, 0.48, 0.27)
    this.companionGroup.add(bell)

    const head = new THREE.Mesh(new RoundedBoxGeometry(0.58, 0.46, 0.48, 6, 0.2), porcelainMat)
    head.position.set(0, 0.76, 0)
    head.castShadow = true
    this.companionGroup.add(head)

    for (const [ex, rz] of [[-0.2, 0.28], [0.2, -0.28]]) {
      const ear = new THREE.Mesh(new THREE.ConeGeometry(0.11, 0.2, 20), porcelainMat)
      ear.position.set(ex, 1.04, 0.02)
      ear.rotation.z = rz
      ear.castShadow = true
      this.companionGroup.add(ear)

      const inner = new THREE.Mesh(new THREE.ConeGeometry(0.058, 0.12, 14), earInnerMat)
      inner.position.set(ex, 1.03, 0.056)
      inner.rotation.z = rz
      this.companionGroup.add(inner)
    }

    const { texture: faceTex, redraw } = createCompanionFaceTexture()
    this.companionFaceRedraw = redraw

    // Smooth pill-rounded visor recessed naturally into the porcelain head contour
    const visorBezel = new THREE.Mesh(
      new RoundedBoxGeometry(0.45, 0.26, 0.09, 6, 0.095),
      new THREE.MeshStandardMaterial({ color: '#1C1714', roughness: 0.14, metalness: 0.25 }),
    )
    visorBezel.position.set(0, 0.75, 0.205)
    this.companionGroup.add(visorBezel)

    const facePlane = new THREE.Mesh(
      new THREE.PlaneGeometry(0.38, 0.21),
      new THREE.MeshStandardMaterial({
        map: faceTex,
        emissiveMap: faceTex,
        emissive: '#FFFFFF',
        emissiveIntensity: 0.9,
        roughness: 0.15,
      }),
    )
    facePlane.position.set(0, 0.75, 0.252)
    this.companionGroup.add(facePlane)

    this.registerInteractable('interact_companion', group, [0, 1.42, 0])
  }

  /** 3D sculpted plum blossom branches arching out of the antique ceramic vase */
  private buildPlumBlossoms(x: number, y: number, z: number): void {
    const group = new THREE.Group()
    group.position.set(x, y, z)
    this.plumBranches = group

    const barkMat = new THREE.MeshStandardMaterial({ color: '#3E2518', roughness: 0.85 })
    const blossomMat = new THREE.MeshStandardMaterial({ color: '#E05A66', roughness: 0.48 })
    const budMat = new THREE.MeshStandardMaterial({ color: '#F79BA2', roughness: 0.42 })
    const stamenMat = new THREE.MeshStandardMaterial({ color: '#FFD966', emissive: '#D49A2A', emissiveIntensity: 0.3 })

    const branchCurves = [
      new THREE.CatmullRomCurve3([
        new THREE.Vector3(0, -0.04, 0),
        new THREE.Vector3(-0.06, 0.14, 0.02),
        new THREE.Vector3(-0.18, 0.34, 0.06),
        new THREE.Vector3(-0.28, 0.48, 0.04),
      ]),
      new THREE.CatmullRomCurve3([
        new THREE.Vector3(0, -0.04, 0),
        new THREE.Vector3(0.05, 0.18, -0.01),
        new THREE.Vector3(0.16, 0.38, 0.04),
        new THREE.Vector3(0.24, 0.56, 0.02),
      ]),
      new THREE.CatmullRomCurve3([
        new THREE.Vector3(0, -0.04, 0),
        new THREE.Vector3(-0.01, 0.16, 0.04),
        new THREE.Vector3(0.06, 0.3, 0.1),
      ]),
    ]

    for (const curve of branchCurves) {
      const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 16, 0.0085, 7, false), barkMat)
      tube.castShadow = true
      group.add(tube)

      for (const t of [0.42, 0.62, 0.78, 0.92, 1.0]) {
        const pt = curve.getPoint(t)
        const flower = new THREE.Group()
        flower.position.copy(pt)
        flower.position.x += (t - 0.7) * 0.03
        flower.position.z += 0.014

        for (let p = 0; p < 5; p++) {
          const ang = (p * Math.PI * 2) / 5
          const petal = new THREE.Mesh(new THREE.SphereGeometry(0.015, 8, 8), t > 0.85 ? budMat : blossomMat)
          petal.scale.set(1, 0.65, 1)
          petal.position.set(Math.cos(ang) * 0.015, Math.sin(ang) * 0.015, 0)
          flower.add(petal)
        }
        const center = new THREE.Mesh(new THREE.SphereGeometry(0.008, 8, 8), stamenMat)
        flower.add(center)
        group.add(flower)
      }
    }

    this.roomRoot.add(group)
  }

  /** Celadon pastry dish with golden osmanthus cakes & elderly reading glasses on the coffee table */
  private buildCoffeeTableProps(cx: number, tableY: number, cz: number): void {
    const props = new THREE.Group()
    props.position.set(cx, tableY, cz)

    // 1. Celadon porcelain pastry dish with 3 golden osmanthus cakes (桂花糕), fully inside table rim
    const celadonMat = new THREE.MeshStandardMaterial({ color: '#B7D0C4', roughness: 0.22, metalness: 0.08 })
    const dish = new THREE.Mesh(new THREE.CylinderGeometry(0.118, 0.082, 0.02, 28), celadonMat)
    dish.position.set(-0.16, 0.01, 0.46)
    dish.castShadow = true
    dish.receiveShadow = true
    props.add(dish)

    const cakeMat = new THREE.MeshStandardMaterial({ color: '#E8B85B', roughness: 0.65 })
    const toppingMat = new THREE.MeshStandardMaterial({ color: '#C67B28', roughness: 0.55 })
    for (const [px, pz, rot] of [
      [-0.185, 0.445, 0.2],
      [-0.125, 0.455, -0.35],
      [-0.16, 0.495, 0.7],
    ]) {
      const cake = new THREE.Mesh(new RoundedBoxGeometry(0.056, 0.028, 0.04, 2, 0.007), cakeMat)
      cake.position.set(px, 0.029, pz)
      cake.rotation.y = rot
      cake.castShadow = true
      props.add(cake)

      const glaze = new THREE.Mesh(new RoundedBoxGeometry(0.052, 0.007, 0.036, 2, 0.003), toppingMat)
      glaze.position.set(px, 0.044, pz)
      glaze.rotation.y = rot
      props.add(glaze)
    }

    // 2. Delicate gold-rimmed reading glasses resting beside the tea tray
    const glasses = new THREE.Group()
    glasses.position.set(0.24, 0.016, 0.46)
    glasses.rotation.y = -0.35

    const lensMat = new THREE.MeshStandardMaterial({
      color: '#E8F3FF',
      roughness: 0.08,
      metalness: 0.1,
      transparent: true,
      opacity: 0.42,
    })
    for (const lx of [-0.048, 0.048]) {
      const rim = new THREE.Mesh(new THREE.TorusGeometry(0.036, 0.0045, 8, 24), this.brassMat)
      rim.rotation.x = Math.PI / 2
      rim.position.x = lx
      glasses.add(rim)

      const lens = new THREE.Mesh(new THREE.CircleGeometry(0.034, 20), lensMat)
      lens.rotation.x = -Math.PI / 2
      lens.position.x = lx
      glasses.add(lens)
    }
    const bridge = new THREE.Mesh(new THREE.CylinderGeometry(0.0035, 0.0035, 0.028, 8), this.brassMat)
    bridge.rotation.z = Math.PI / 2
    glasses.add(bridge)

    for (const [tx, rz] of [[-0.084, 0.08], [0.084, -0.08]]) {
      const temple = new THREE.Mesh(new THREE.CylinderGeometry(0.0035, 0.0035, 0.14, 8), this.brassMat)
      temple.rotation.x = Math.PI / 2
      temple.rotation.z = rz
      temple.position.set(tx, 0, -0.072)
      glasses.add(temple)
    }
    props.add(glasses)

    this.roomRoot.add(props)
  }

  private buildSunlightDust(): void {
    const count = 95
    const positions = new Float32Array(count * 3)
    for (let i = 0; i < count; i++) {
      positions[i * 3] = -3.1 + Math.random() * 5.2
      positions[i * 3 + 1] = 0.35 + Math.random() * 3.1
      positions[i * 3 + 2] = -2.2 + Math.random() * 4.4
    }
    this.dustBasePositions = new Float32Array(positions)

    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3))

    const mat = new THREE.PointsMaterial({
      color: '#FFE8A6',
      map: createDustSpriteTexture(),
      size: 0.085,
      transparent: true,
      opacity: 0.72,
      alphaTest: 0.01,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
    this.dustPoints = new THREE.Points(geo, mat)
    this.scene.add(this.dustPoints)
  }

  public setPhotoTheme(theme: PhotoTheme): void {
    if (!this.photoCanvas) return
    drawFamilyPhoto(this.photoCanvas, theme, null)
    this.photoTexture.needsUpdate = true
    if (this.photoPlaneMat) {
      this.photoPlaneMat.map = this.photoTexture
      this.photoPlaneMat.needsUpdate = true
    }
  }

  /** Load a real family album image from the main frontend API directly onto the 3D rosewood photo frame */
  public setPhotoImageUrl(url: string): void {
    if (!url || !this.photoPlaneMat) return
    this.textureLoader.load(
      url,
      (tex) => {
        if (this.isDisposed || !this.photoPlaneMat) return
        tex.colorSpace = THREE.SRGBColorSpace
        this.photoPlaneMat.map = tex
        this.photoPlaneMat.needsUpdate = true
      },
      undefined,
      () => {
        // Fallback silently to procedural family portrait
      },
    )
  }

  /** Spawn a burst of floating 3D pink hearts & happy bounce when petting companion cat 小栖 */
  public petCompanion(): void {
    this.petBoostUntil = this.clock.getElapsedTime() + 2.8
    if (!this.companionGroup?.parent) return
    const origin = new THREE.Vector3()
    this.companionGroup.getWorldPosition(origin)

    const heartShape = new THREE.Shape()
    heartShape.moveTo(0, 0.025)
    heartShape.bezierCurveTo(0, 0.048, -0.04, 0.048, -0.04, 0.018)
    heartShape.bezierCurveTo(-0.04, -0.008, 0, -0.028, 0, -0.042)
    heartShape.bezierCurveTo(0, -0.028, 0.04, -0.008, 0.04, 0.018)
    heartShape.bezierCurveTo(0.04, 0.048, 0, 0.048, 0, 0.025)

    const geo = new THREE.ExtrudeGeometry(heartShape, { depth: 0.014, bevelEnabled: false })
    for (let i = 0; i < 6; i++) {
      const mat = new THREE.MeshStandardMaterial({
        color: i % 2 === 0 ? '#FF7B9C' : '#FF5C8A',
        emissive: '#FF5C8A',
        emissiveIntensity: 0.65,
        transparent: true,
        opacity: 1,
        roughness: 0.3,
      })
      const mesh = new THREE.Mesh(geo, mat)
      mesh.position.set(
        origin.x + (Math.random() - 0.5) * 0.42,
        origin.y + 0.68 + Math.random() * 0.18,
        origin.z + (Math.random() - 0.5) * 0.28,
      )
      mesh.scale.setScalar(0.85 + Math.random() * 0.55)
      this.scene.add(mesh)
      this.heartParticles.push({
        mesh,
        vel: new THREE.Vector3((Math.random() - 0.5) * 0.22, 0.48 + Math.random() * 0.25, (Math.random() - 0.5) * 0.16),
        life: 0,
        maxLife: 1.5 + Math.random() * 0.6,
      })
    }
  }

  public setWeatherMode(mode: WeatherMode): void {
    this.weatherMode = mode
    if (this.rainLines) this.rainLines.visible = mode === 'rain'
    if (this.petalsGroup) this.petalsGroup.visible = mode === 'petals'
  }

  public setCameraView(viewId: CameraViewId): void {
    this.autoTourActive = false
    this.focusedId = null
    const preset = CAMERA_VIEWS[viewId]
    gsap.killTweensOf(this.camera.position)
    gsap.killTweensOf(this.controls.target)
    gsap.to(this.camera.position, {
      x: preset.pos[0],
      y: preset.pos[1],
      z: preset.pos[2],
      duration: 1.0,
      ease: 'power2.inOut',
    })
    gsap.to(this.controls.target, {
      x: preset.target[0],
      y: preset.target[1],
      z: preset.target[2],
      duration: 1.0,
      ease: 'power2.inOut',
      onUpdate: () => this.controls.update(),
      onComplete: () => {
        this.controls.enabled = true
      },
    })
  }

  public setAutoTour(active: boolean): void {
    this.autoTourActive = active
    if (active) {
      this.focusedId = null
      this.controls.enabled = true
      gsap.killTweensOf(this.camera.position)
      gsap.killTweensOf(this.controls.target)
    }
  }

  public triggerFamilyMessageEffect(): void {
    this.setPhotoTheme('spring_trip')
    this.radioActive = true
    this.calendarShakeActive = true
    drawCalendarCanvas(this.calendarCanvas, true)
    this.calendarTexture.needsUpdate = true
  }

  public setHoveredExternal(id: InteractableId | null): void {
    if (this.focusedId) return
    this.applyHover(id)
  }

  public focusOn(id: InteractableId): void {
    this.focusedId = id
    this.applyHover(null)
    this.controls.enabled = false
    const preset = FOCUS_PRESETS[id]
    gsap.killTweensOf(this.camera.position)
    gsap.killTweensOf(this.controls.target)
    gsap.to(this.camera.position, {
      x: preset.pos[0],
      y: preset.pos[1],
      z: preset.pos[2],
      duration: 0.8,
      ease: 'power2.inOut',
    })
    gsap.to(this.controls.target, {
      x: preset.target[0],
      y: preset.target[1],
      z: preset.target[2],
      duration: 0.8,
      ease: 'power2.inOut',
      onUpdate: () => this.controls.update(),
    })
  }

  public resetOverview(): void {
    this.focusedId = null
    gsap.killTweensOf(this.camera.position)
    gsap.killTweensOf(this.controls.target)
    gsap.to(this.camera.position, {
      x: OVERVIEW_CAMERA.pos[0],
      y: OVERVIEW_CAMERA.pos[1],
      z: OVERVIEW_CAMERA.pos[2],
      duration: 0.8,
      ease: 'power2.inOut',
    })
    gsap.to(this.controls.target, {
      x: OVERVIEW_CAMERA.target[0],
      y: OVERVIEW_CAMERA.target[1],
      z: OVERVIEW_CAMERA.target[2],
      duration: 0.8,
      ease: 'power2.inOut',
      onUpdate: () => this.controls.update(),
      onComplete: () => {
        this.controls.enabled = true
      },
    })
  }

  private findInteractableId(obj: THREE.Object3D | null): InteractableId | null {
    let cur: THREE.Object3D | null = obj
    while (cur) {
      if (cur.name.startsWith('interact_')) {
        return cur.name as InteractableId
      }
      cur = cur.parent
    }
    return null
  }

  private applyHover(id: InteractableId | null): void {
    if (this.hoveredId === id) return
    this.hoveredId = id
    if (id && this.interactables.has(id)) {
      this.outlinePass.selectedObjects = [this.interactables.get(id)!]
      this.renderer.domElement.style.cursor = 'pointer'
    } else {
      this.outlinePass.selectedObjects = []
      this.renderer.domElement.style.cursor = 'grab'
    }
    this.callbacks.onHoverChange(id)
  }

  private onPointerMove = (e: PointerEvent): void => {
    if (this.focusedId) return
    const rect = this.renderer.domElement.getBoundingClientRect()
    this.pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1
    this.pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1
    this.raycaster.setFromCamera(this.pointer, this.camera)
    const hits = this.raycaster.intersectObjects(Array.from(this.interactables.values()), true)
    const hitId = hits.length > 0 ? this.findInteractableId(hits[0].object) : null
    this.applyHover(hitId)
  }

  private pointerDownPos = { x: 0, y: 0 }

  private onPointerDown = (e: PointerEvent): void => {
    this.pointerDownPos = { x: e.clientX, y: e.clientY }
    if (this.autoTourActive) {
      this.autoTourActive = false
    }
  }

  private onPointerUp = (e: PointerEvent): void => {
    if (this.focusedId) return
    if (Math.hypot(e.clientX - this.pointerDownPos.x, e.clientY - this.pointerDownPos.y) > 8) return
    const rect = this.renderer.domElement.getBoundingClientRect()
    this.pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1
    this.pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1
    this.raycaster.setFromCamera(this.pointer, this.camera)
    const hits = this.raycaster.intersectObjects(Array.from(this.interactables.values()), true)
    const hitId = hits.length > 0 ? this.findInteractableId(hits[0].object) : null
    if (hitId) {
      this.callbacks.onSelect(hitId)
    }
  }

  private onResize = (): void => {
    const width = this.container.clientWidth || window.innerWidth
    const height = this.container.clientHeight || window.innerHeight
    this.camera.aspect = width / height
    this.camera.updateProjectionMatrix()
    this.renderer.setSize(width, height)
    this.composer.setSize(width, height)
  }

  private bindEvents(): void {
    this.renderer.domElement.style.cursor = 'grab'
    this.renderer.domElement.addEventListener('pointermove', this.onPointerMove)
    this.renderer.domElement.addEventListener('pointerdown', this.onPointerDown)
    this.renderer.domElement.addEventListener('pointerup', this.onPointerUp)
    window.addEventListener('resize', this.onResize)
  }

  private updateAnchors(): void {
    const width = this.container.clientWidth || window.innerWidth
    const height = this.container.clientHeight || window.innerHeight
    const anchors: ProjectedAnchor[] = []
    const worldPos = new THREE.Vector3()
    for (const [id, anchor] of this.labelAnchors.entries()) {
      anchor.getWorldPosition(worldPos)
      worldPos.project(this.camera)
      const x = (worldPos.x * 0.5 + 0.5) * width
      const y = (-worldPos.y * 0.5 + 0.5) * height
      anchors.push({
        id,
        x,
        y,
        visible: worldPos.z < 1 && !this.focusedId,
      })
    }
    this.callbacks.onAnchorsUpdate(anchors)
  }

  private animate = (): void => {
    if (this.isDisposed) return
    this.animId = requestAnimationFrame(this.animate)
    const t = this.clock.getElapsedTime()

    if (this.photoGlowMat) {
      this.photoGlowMat.emissiveIntensity = 0.38 + Math.sin(t * 2.2) * 0.24
    }

    this.curtains.forEach((curtain, idx) => {
      curtain.rotation.z = Math.sin(t * 1.1 + idx * 1.4) * 0.036
    })

    if (this.plumBranches) {
      this.plumBranches.rotation.z = Math.sin(t * 0.9) * 0.018
    }

    if (this.bambooGroup) {
      this.bambooGroup.rotation.z = Math.sin(t * 0.85) * 0.024
      this.bambooGroup.rotation.x = Math.cos(t * 0.65) * 0.014
    }

    if (this.vinylRecord) {
      this.vinylRecord.rotation.y -= this.radioActive ? 0.045 : 0.016
    }

    // Real-time Chinese wall clock synced to local system time
    if (this.clockHourHand && this.clockMinuteHand && this.clockSecondHand) {
      const now = new Date()
      const sec = now.getSeconds() + now.getMilliseconds() / 1000
      const min = now.getMinutes() + sec / 60
      const hr = (now.getHours() % 12) + min / 60
      this.clockSecondHand.rotation.z = -(sec / 60) * Math.PI * 2
      this.clockMinuteHand.rotation.z = -(min / 60) * Math.PI * 2
      this.clockHourHand.rotation.z = -(hr / 12) * Math.PI * 2
      if (this.clockPendulum) {
        this.clockPendulum.rotation.z = Math.sin(t * 3.14) * 0.14
      }
    }

    if (this.pillboxGlowMat) {
      this.pillboxGlowMat.emissiveIntensity = 0.55 + Math.sin(t * 2.6) * 0.45
    }

    // Update falling rain outside window
    if (this.weatherMode === 'rain' && this.rainLines) {
      const attr = this.rainLines.geometry.getAttribute('position') as THREE.BufferAttribute
      const arr = attr.array as Float32Array
      for (let i = 0; i < arr.length; i += 6) {
        arr[i + 1] -= 0.13
        arr[i + 4] -= 0.13
        arr[i] += 0.014
        arr[i + 3] += 0.014
        if (arr[i + 1] < 0) {
          const rx = -5.5 + Math.random() * 1.75
          const ry = 3.8 + Math.random() * 0.6
          const rz = -2.2 + Math.random() * 4.4
          arr[i] = rx
          arr[i + 1] = ry
          arr[i + 2] = rz
          arr[i + 3] = rx + 0.05
          arr[i + 4] = ry - 0.24
          arr[i + 5] = rz + 0.03
        }
      }
      attr.needsUpdate = true
    }

    // Update drifting spring plum petals
    if (this.weatherMode === 'petals' && this.petalsGroup) {
      for (const item of this.petalItems) {
        item.mesh.position.y -= item.speedY * 0.016
        item.mesh.position.x += item.driftX * 0.012 + Math.sin(t * 1.4 + item.phase) * 0.004
        item.mesh.position.z += Math.cos(t * 1.1 + item.phase) * 0.004
        item.mesh.rotation.x += item.rotSpeed * 0.016
        item.mesh.rotation.y += item.rotSpeed * 0.012
        if (item.mesh.position.y < 0.05 || item.mesh.position.x > 3.2) {
          item.mesh.position.set(
            -5.2 + Math.random() * 4.8,
            3.6 + Math.random() * 0.6,
            -2.4 + Math.random() * 4.8,
          )
        }
      }
    }

    // Update floating 3D heart particles when petting 小栖
    for (let i = this.heartParticles.length - 1; i >= 0; i--) {
      const hp = this.heartParticles[i]
      hp.life += 0.016
      hp.mesh.position.addScaledVector(hp.vel, 0.016)
      hp.mesh.rotation.y += 0.04
      const mat = hp.mesh.material as THREE.MeshStandardMaterial
      mat.opacity = Math.max(0, 1 - hp.life / hp.maxLife)
      if (hp.life >= hp.maxLife) {
        this.scene.remove(hp.mesh)
        hp.mesh.geometry.dispose()
        mat.dispose()
        this.heartParticles.splice(i, 1)
      }
    }

    // Graceful cinematic auto-tour orbit
    if (this.autoTourActive && !this.focusedId) {
      const angle = Math.PI * 0.25 + Math.sin(t * 0.22) * 0.42
      const radius = 10.6 + Math.sin(t * 0.35) * 0.8
      this.camera.position.x = Math.sin(angle) * radius
      this.camera.position.z = Math.cos(angle) * radius
      this.camera.position.y = 5.3 + Math.sin(t * 0.28) * 0.55
      this.controls.target.set(0.05, 1.05, -0.1)
    }

    for (const item of this.radioNotes) {
      const boost = this.radioActive ? 1.85 : 1.0
      const cycle = ((t * item.speed * boost + item.phase) % 3.2) / 3.2
      item.mesh.position.y = item.basePos.y + cycle * (this.radioActive ? 0.55 : 0.34)
      item.mesh.position.x = item.basePos.x + Math.sin(t * 2.4 + item.phase) * 0.07
      item.mesh.rotation.y = Math.sin(t * 1.8 + item.phase) * 0.5
      const s = this.radioActive ? 1.15 : 0.84
      item.mesh.scale.setScalar(s * (0.75 + Math.sin(cycle * Math.PI) * 0.35))
    }

    for (const puff of this.teaSteam) {
      const cycle = ((t * puff.speed + puff.phase) % 2.6) / 2.6
      puff.sprite.position.y = puff.basePos.y + cycle * 0.54
      puff.sprite.position.x = puff.basePos.x + Math.sin(t * 1.4 + puff.phase) * 0.05
      const size = 0.1 + cycle * 0.2
      puff.sprite.scale.set(size, size, 1)
      puff.sprite.material.opacity = Math.sin(cycle * Math.PI) * 0.34
    }

    const isExcited = t < this.petBoostUntil
    const bounceSpeed = isExcited ? 7.5 : 2.1
    const bounceAmp = isExcited ? 0.052 : 0.018
    this.companionGroup.position.y = Math.abs(Math.sin(t * bounceSpeed)) * bounceAmp
    this.companionGroup.scale.y = 1 + Math.sin(t * bounceSpeed) * (isExcited ? 0.055 : 0.022)
    this.companionGroup.rotation.z = Math.sin(t * (isExcited ? 4.5 : 1.1)) * (isExcited ? 0.08 : 0.024)
    this.companionTail.rotation.z = Math.sin(t * (isExcited ? 8.2 : 2.8)) * (isExcited ? 0.28 : 0.14)
    const isBlinking = t % 4.2 > 4.02
    if (isBlinking !== this.lastBlinkState) {
      this.lastBlinkState = isBlinking
      this.companionFaceRedraw(isBlinking, true)
    }

    this.calendarPivot.rotation.z = this.calendarShakeActive
      ? Math.sin(t * 4.2) * 0.075
      : Math.sin(t * 1.2) * 0.012

    const posAttr = this.dustPoints.geometry.getAttribute('position') as THREE.BufferAttribute
    for (let i = 0; i < posAttr.count; i++) {
      const bx = this.dustBasePositions[i * 3]
      const by = this.dustBasePositions[i * 3 + 1]
      const bz = this.dustBasePositions[i * 3 + 2]
      posAttr.setXYZ(
        i,
        bx + Math.sin(t * 0.32 + i) * 0.14,
        by + Math.cos(t * 0.26 + i * 0.7) * 0.12,
        bz + Math.sin(t * 0.28 + i * 1.3) * 0.12,
      )
    }
    posAttr.needsUpdate = true

    this.controls.update()
    this.composer.render()
    this.updateAnchors()
  }

  public dispose(): void {
    this.isDisposed = true
    cancelAnimationFrame(this.animId)
    this.renderer.domElement.removeEventListener('pointermove', this.onPointerMove)
    this.renderer.domElement.removeEventListener('pointerdown', this.onPointerDown)
    this.renderer.domElement.removeEventListener('pointerup', this.onPointerUp)
    window.removeEventListener('resize', this.onResize)
    this.controls.dispose()
    this.envRT?.dispose()
    this.renderer.dispose()
    this.renderer.domElement.remove()
  }
}
