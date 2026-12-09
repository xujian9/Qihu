import * as THREE from 'three'

/**
 * Vertex-sculpted plush sofa cushion / throw pillow.
 * Inflates the center organically and pinches corners/edges like real upholstery.
 */
export function createPuffyCushionGeometry(
  width: number,
  height: number,
  depth: number,
  puffiness = 0.24,
  tuftDepth = 0.0,
): THREE.BufferGeometry {
  const geo = new THREE.BoxGeometry(width, height, depth, 18, 18, 10)
  const pos = geo.attributes.position
  const hw = width / 2
  const hh = height / 2
  const hd = depth / 2

  for (let i = 0; i < pos.count; i++) {
    let x = pos.getX(i)
    let y = pos.getY(i)
    let z = pos.getZ(i)

    const nx = x / hw
    const ny = y / hh
    const nz = z / hd

    // Keep square throw-pillow silhouette with gently pinched corners (NOT egg-shaped)
    const edgeX = Math.cos(Math.min(1, Math.abs(nx)) * Math.PI * 0.5)
    const edgeY = Math.cos(Math.min(1, Math.abs(ny)) * Math.PI * 0.5)

    // Slight natural waist pinch along mid-edges, soft corner ear flare
    const cornerFactor = Math.abs(nx) * Math.abs(ny)
    const waistPull = 1 - (1 - cornerFactor) * 0.04
    x *= waistPull
    y *= waistPull

    // Taper thickness (Z) smoothly toward pillow seams & corners, inflate plush center
    const seamTaper = 0.22 + 0.78 * Math.pow(edgeX * edgeY, 0.55)
    z = z * seamTaper + Math.sign(nz) * edgeX * edgeY * hd * puffiness * 1.45

    // Subtle organic sag/gravity fullness near bottom half
    const gravityBulge = ny < 0 ? Math.abs(ny) * edgeX * hd * 0.14 : 0
    z += Math.sign(nz) * gravityBulge

    // Optional subtle center button-tuft dimple
    if (tuftDepth > 0) {
      const distCenter = Math.hypot(nx, ny)
      const dimple = Math.exp(-distCenter * distCenter * 7.5) * tuftDepth
      z -= Math.sign(nz) * dimple
    }

    pos.setXYZ(i, x, y, z)
  }

  geo.computeVertexNormals()
  return geo
}

/**
 * Sculpted sinusoidal sheer curtain drapery with graceful mid-height tie-back cinch.
 */
export function createSculptedCurtainGeometry(
  width: number,
  height: number,
  sideSign: -1 | 1,
): THREE.BufferGeometry {
  const geo = new THREE.PlaneGeometry(width, height, 24, 28)
  const pos = geo.attributes.position

  for (let i = 0; i < pos.count; i++) {
    let x = pos.getX(i)
    const y = pos.getY(i)

    // Normalized vertical [0 top -> 1 bottom]
    const v = 0.5 - y / height
    // Pleat waves deepen gracefully toward bottom
    const pleat = Math.sin((x / width) * Math.PI * 7.5) * (0.045 + v * 0.035)
    // Gentle tie-back curve pulling curtain slightly outward near 60% height
    const tie = Math.exp(-Math.pow((v - 0.6) * 3.8, 2))
    const cinchWidth = 1 - tie * 0.36
    x = x * cinchWidth + sideSign * tie * width * 0.22

    // Gentle outward billow near floor
    const billow = Math.sin(v * Math.PI) * 0.06
    pos.setXYZ(i, x, y, pleat + billow)
  }

  geo.computeVertexNormals()
  return geo
}

/**
 * Smooth chamfered oval tabletop (New-Chinese aesthetic).
 */
export function createOvalTableTopGeometry(rx: number, rz: number, thickness: number): THREE.BufferGeometry {
  const shape = new THREE.Shape()
  shape.absellipse(0, 0, rx, rz, 0, Math.PI * 2, false, 0)
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: thickness,
    bevelEnabled: true,
    bevelSegments: 5,
    steps: 1,
    bevelSize: 0.03,
    bevelThickness: 0.028,
    curveSegments: 48,
  })
  geo.rotateX(-Math.PI / 2)
  geo.center()
  return geo
}

/**
 * Organic botanical leaf blade (replaces blocky blob foliage).
 */
export function createBotanicalLeafGeometry(length = 0.28, maxWidth = 0.13): THREE.BufferGeometry {
  const shape = new THREE.Shape()
  shape.moveTo(0, 0)
  shape.bezierCurveTo(maxWidth * 0.9, length * 0.24, maxWidth, length * 0.72, 0, length)
  shape.bezierCurveTo(-maxWidth, length * 0.72, -maxWidth * 0.9, length * 0.24, 0, 0)

  const geo = new THREE.ShapeGeometry(shape, 10)
  const pos = geo.attributes.position
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i)
    const y = pos.getY(i)
    const t = y / length
    // Natural downward arch along length + gentle V-cup across width
    const arch = Math.sin(t * Math.PI) * 0.045 - t * t * 0.06
    const cup = Math.abs(x) * 0.18
    pos.setZ(i, arch + cup)
  }
  geo.computeVertexNormals()
  return geo
}

/**
 * Smooth draped knitted throw blanket hugging a curved sofa armrest.
 */
export function createDrapedBlanketGeometry(): THREE.BufferGeometry {
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.22, 0.02, 0),
    new THREE.Vector3(0.06, 0.09, 0),
    new THREE.Vector3(-0.14, 0.06, 0),
    new THREE.Vector3(-0.22, -0.14, 0),
    new THREE.Vector3(-0.24, -0.44, 0),
    new THREE.Vector3(-0.26, -0.62, 0),
  ])

  const depth = 0.66
  const segU = 22
  const segV = 12
  const geo = new THREE.PlaneGeometry(1, depth, segU, segV)
  const pos = geo.attributes.position

  for (let i = 0; i < pos.count; i++) {
    const u = pos.getX(i) + 0.5
    const v = pos.getY(i)
    const pt = curve.getPoint(Math.min(1, Math.max(0, u)))
    const fold = Math.sin((v / depth) * Math.PI * 5) * 0.014
    pos.setXYZ(i, pt.x + fold, pt.y + Math.abs(fold) * 0.4, v)
  }
  geo.computeVertexNormals()
  return geo
}

/**
 * S-curve porcelain teapot spout using TubeGeometry.
 */
export function createTeapotSpoutGeometry(): THREE.BufferGeometry {
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.14, 0.1, 0),
    new THREE.Vector3(0.22, 0.14, 0),
    new THREE.Vector3(0.26, 0.24, 0),
    new THREE.Vector3(0.31, 0.28, 0),
  ])
  return new THREE.TubeGeometry(curve, 20, 0.022, 12, false)
}

/**
 * Graceful arched porcelain teapot handle using TubeGeometry.
 */
export function createTeapotHandleGeometry(): THREE.BufferGeometry {
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-0.12, 0.25, 0),
    new THREE.Vector3(-0.25, 0.27, 0),
    new THREE.Vector3(-0.28, 0.17, 0),
    new THREE.Vector3(-0.22, 0.09, 0),
    new THREE.Vector3(-0.14, 0.08, 0),
  ])
  return new THREE.TubeGeometry(curve, 22, 0.017, 10, false)
}
