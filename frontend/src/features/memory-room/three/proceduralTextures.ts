import * as THREE from 'three'
import { FAMILY_MEMBERS, type FamilyMember, type PhotoTheme } from '../data/mockFamily'

function makeCanvas(width: number, height: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('2D canvas context unavailable')
  return [canvas, ctx]
}

/** Soft baked ambient-occlusion contact shadow decal to ground every piece of furniture */
export function createContactAOTexture(round = false): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(256, 256)
  ctx.clearRect(0, 0, 256, 256)
  if (round) {
    const grad = ctx.createRadialGradient(128, 128, 22, 128, 128, 124)
    grad.addColorStop(0, 'rgba(42, 22, 8, 0.46)')
    grad.addColorStop(0.55, 'rgba(42, 22, 8, 0.22)')
    grad.addColorStop(1, 'rgba(42, 22, 8, 0.0)')
    ctx.fillStyle = grad
    ctx.fillRect(0, 0, 256, 256)
  } else {
    // Soft feathered rounded rectangle AO
    ctx.save()
    ctx.shadowColor = 'rgba(38, 20, 8, 0.45)'
    ctx.shadowBlur = 34
    ctx.fillStyle = 'rgba(38, 20, 8, 0.36)'
    ctx.beginPath()
    ctx.roundRect(42, 42, 172, 172, 28)
    ctx.fill()
    ctx.restore()
  }
  const tex = new THREE.CanvasTexture(canvas)
  return tex
}

/** High-resolution warm honey-walnut parquet floor with bump & roughness maps */
export function createWoodFloorTextures(): {
  map: THREE.CanvasTexture
  bumpMap: THREE.CanvasTexture
  roughnessMap: THREE.CanvasTexture
} {
  const [canvas, ctx] = makeCanvas(1024, 1024)
  const [bCanvas, bCtx] = makeCanvas(1024, 1024)
  const [rCanvas, rCtx] = makeCanvas(1024, 1024)

  ctx.fillStyle = '#B87E4B'
  ctx.fillRect(0, 0, 1024, 1024)
  bCtx.fillStyle = '#808080'
  bCtx.fillRect(0, 0, 1024, 1024)
  rCtx.fillStyle = '#7A7A7A'
  rCtx.fillRect(0, 0, 1024, 1024)

  const plankH = 128
  const tones = ['#BA804D', '#C68D59', '#AE7543', '#C08652', '#CC9460', '#B37947']

  for (let row = 0; row < 8; row++) {
    const y = row * plankH
    const offset = (row % 2) * 256
    for (let col = -1; col < 3; col++) {
      const x = col * 512 + offset
      const tone = tones[(row * 5 + col + 6) % tones.length]
      ctx.fillStyle = tone
      ctx.fillRect(x + 2, y + 2, 508, plankH - 4)

      // Soft lacquer sheen gradient per plank
      const grad = ctx.createLinearGradient(x, y, x, y + plankH)
      grad.addColorStop(0, 'rgba(255, 240, 214, 0.14)')
      grad.addColorStop(0.45, 'rgba(255, 240, 214, 0.0)')
      grad.addColorStop(1, 'rgba(58, 30, 10, 0.16)')
      ctx.fillStyle = grad
      ctx.fillRect(x + 2, y + 2, 508, plankH - 4)

      // Rich organic wood grain + subtle cathedral knots
      for (let g = 0; g < 18; g++) {
        const gy = y + 7 + g * 6.6
        const bend = ((g + row) % 2 === 0 ? 1 : -1) * (2.5 + (g % 3))
        ctx.strokeStyle = g % 3 === 0 ? 'rgba(74, 38, 14, 0.16)' : 'rgba(110, 62, 24, 0.1)'
        ctx.lineWidth = g % 4 === 0 ? 2.1 : 1.2
        ctx.beginPath()
        ctx.moveTo(x, gy)
        ctx.bezierCurveTo(x + 170, gy + bend, x + 340, gy - bend, x + 512, gy)
        ctx.stroke()

        bCtx.strokeStyle = 'rgba(105, 105, 105, 0.55)'
        bCtx.lineWidth = 1.4
        bCtx.beginPath()
        bCtx.moveTo(x, gy)
        bCtx.bezierCurveTo(x + 170, gy + bend, x + 340, gy - bend, x + 512, gy)
        bCtx.stroke()
      }

      // Plank bevel seam
      ctx.strokeStyle = 'rgba(52, 26, 10, 0.52)'
      ctx.lineWidth = 3
      ctx.strokeRect(x, y, 512, plankH)
      bCtx.strokeStyle = '#181818'
      bCtx.lineWidth = 5
      bCtx.strokeRect(x, y, 512, plankH)
      rCtx.strokeStyle = '#E0E0E0'
      rCtx.lineWidth = 5
      rCtx.strokeRect(x, y, 512, plankH)
    }
  }

  const map = new THREE.CanvasTexture(canvas)
  map.colorSpace = THREE.SRGBColorSpace
  map.wrapS = map.wrapT = THREE.RepeatWrapping
  map.repeat.set(2.2, 2.2)

  const bumpMap = new THREE.CanvasTexture(bCanvas)
  bumpMap.wrapS = bumpMap.wrapT = THREE.RepeatWrapping
  bumpMap.repeat.set(2.2, 2.2)

  const roughnessMap = new THREE.CanvasTexture(rCanvas)
  roughnessMap.wrapS = roughnessMap.wrapT = THREE.RepeatWrapping
  roughnessMap.repeat.set(2.2, 2.2)

  return { map, bumpMap, roughnessMap }
}

export function createWallPlasterTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(512, 512)
  const grad = ctx.createLinearGradient(0, 0, 0, 512)
  grad.addColorStop(0, '#E6D4B8')
  grad.addColorStop(0.55, '#DBC4A2')
  grad.addColorStop(1, '#CCB08A')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 512, 512)

  // Fine woven silk wallcovering texture
  ctx.fillStyle = 'rgba(255, 246, 228, 0.16)'
  for (let x = 0; x < 512; x += 8) ctx.fillRect(x, 0, 1.5, 512)
  ctx.fillStyle = 'rgba(148, 114, 76, 0.08)'
  for (let y = 0; y < 512; y += 8) ctx.fillRect(0, y, 512, 1.2)

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping
  return tex
}

export function createFabricBumpTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(256, 256)
  ctx.fillStyle = '#808080'
  ctx.fillRect(0, 0, 256, 256)
  for (let y = 0; y < 256; y += 3) {
    ctx.fillStyle = y % 6 === 0 ? '#989898' : '#6A6A6A'
    ctx.fillRect(0, y, 256, 1.5)
  }
  for (let x = 0; x < 256; x += 3) {
    ctx.fillStyle = x % 6 === 0 ? 'rgba(160,160,160,0.45)' : 'rgba(100,100,100,0.45)'
    ctx.fillRect(x, 0, 1.5, 256)
  }
  const tex = new THREE.CanvasTexture(canvas)
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping
  tex.repeat.set(7, 7)
  return tex
}

/** Embroidered New-Chinese throw pillow pattern */
export function createBrocadePillowTexture(baseColor: string, accentColor: string): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(256, 256)
  ctx.fillStyle = baseColor
  ctx.fillRect(0, 0, 256, 256)

  ctx.strokeStyle = accentColor
  ctx.lineWidth = 3
  ctx.strokeRect(18, 18, 220, 220)

  // Center cloud/flower embroidery motif
  ctx.save()
  ctx.translate(128, 128)
  ctx.strokeStyle = accentColor
  ctx.lineWidth = 4
  for (let i = 0; i < 6; i++) {
    ctx.rotate(Math.PI / 3)
    ctx.beginPath()
    ctx.ellipse(0, -34, 14, 24, 0, 0, Math.PI * 2)
    ctx.stroke()
  }
  ctx.fillStyle = accentColor
  ctx.beginPath()
  ctx.arc(0, 0, 10, 0, Math.PI * 2)
  ctx.fill()
  ctx.restore()

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

export function createRugTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(1024, 1024)
  ctx.fillStyle = '#EFE0C7'
  ctx.fillRect(0, 0, 1024, 1024)

  // Outer warm terracotta woven border
  ctx.strokeStyle = '#B8643E'
  ctx.lineWidth = 54
  ctx.strokeRect(52, 52, 920, 920)

  // Golden silk trim
  ctx.strokeStyle = '#DFB062'
  ctx.lineWidth = 10
  ctx.strokeRect(94, 94, 836, 836)

  // Sage green inner border
  ctx.strokeStyle = '#607F66'
  ctx.lineWidth = 22
  ctx.strokeRect(122, 122, 780, 780)

  // Corner Chinese cloud-scroll ornaments
  ctx.strokeStyle = '#B8643E'
  ctx.lineWidth = 6
  for (const [cx, cy] of [[186, 186], [838, 186], [186, 838], [838, 838]]) {
    ctx.beginPath()
    ctx.arc(cx, cy, 26, 0, Math.PI * 2)
    ctx.stroke()
    ctx.beginPath()
    ctx.arc(cx, cy, 12, 0, Math.PI * 2)
    ctx.stroke()
  }

  // Center lotus medallion
  ctx.save()
  ctx.translate(512, 512)
  ctx.strokeStyle = 'rgba(184, 100, 62, 0.36)'
  ctx.lineWidth = 6
  ctx.beginPath()
  ctx.arc(0, 0, 178, 0, Math.PI * 2)
  ctx.stroke()
  for (let i = 0; i < 12; i++) {
    ctx.rotate(Math.PI / 6)
    ctx.fillStyle = i % 2 === 0 ? 'rgba(184, 100, 62, 0.2)' : 'rgba(96, 127, 102, 0.2)'
    ctx.beginPath()
    ctx.ellipse(0, -92, 22, 54, 0, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.restore()

  // Wool weft threads
  ctx.fillStyle = 'rgba(110, 72, 42, 0.08)'
  for (let y = 0; y < 1024; y += 5) ctx.fillRect(0, y, 1024, 2)

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** Detailed vintage illuminated amber radio frequency dial */
export function createRadioDialTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(256, 112)
  const grad = ctx.createLinearGradient(0, 0, 0, 112)
  grad.addColorStop(0, '#FFE4A1')
  grad.addColorStop(0.5, '#FFF4D2')
  grad.addColorStop(1, '#F5C96B')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 256, 112)

  ctx.strokeStyle = '#6B421E'
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.moveTo(16, 62)
  ctx.lineTo(240, 62)
  ctx.stroke()

  ctx.fillStyle = '#4A2B10'
  ctx.font = 'bold 18px sans-serif'
  ctx.textAlign = 'center'
  const marks = ['88', '92', '96', '100', '104', '108']
  marks.forEach((m, i) => {
    const x = 24 + i * 41
    ctx.fillRect(x - 1, 46, 2, 16)
    ctx.fillText(m, x, 38)
  })
  ctx.font = 'bold 14px sans-serif'
  ctx.fillText('FM · 温馨亲情频道', 128, 92)

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

export function createRadioGrilleTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(256, 160)
  const bg = ctx.createLinearGradient(0, 0, 0, 160)
  bg.addColorStop(0, '#E8CEA0')
  bg.addColorStop(1, '#CAA468')
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, 256, 160)

  ctx.fillStyle = '#755029'
  for (let y = 7; y < 156; y += 8) {
    for (let x = 7; x < 252; x += 8) {
      ctx.beginPath()
      ctx.arc(x, y, 2.0, 0, Math.PI * 2)
      ctx.fill()
    }
  }
  // Subtle horizontal brass accent ribs
  ctx.fillStyle = 'rgba(218, 174, 92, 0.65)'
  ctx.fillRect(0, 48, 256, 5)
  ctx.fillRect(0, 108, 256, 5)

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** Slatted bamboo Chinese tea tray texture */
export function createBambooTrayTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(256, 256)
  ctx.fillStyle = '#5B391E'
  ctx.fillRect(0, 0, 256, 256)

  for (let y = 14; y < 242; y += 20) {
    const grad = ctx.createLinearGradient(0, y, 0, y + 14)
    grad.addColorStop(0, '#C9975E')
    grad.addColorStop(1, '#AE7B44')
    ctx.fillStyle = grad
    ctx.beginPath()
    ctx.roundRect(14, y, 228, 14, 4)
    ctx.fill()
  }
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

export function createChinesePaintingTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(512, 512)
  const grad = ctx.createRadialGradient(256, 256, 30, 256, 256, 256)
  grad.addColorStop(0, '#FFF9EC')
  grad.addColorStop(0.75, '#F4E4C6')
  grad.addColorStop(1, '#DFC59A')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 512, 512)

  // Soft distant misty mountains (山水留白)
  ctx.fillStyle = 'rgba(138, 152, 138, 0.22)'
  ctx.beginPath()
  ctx.moveTo(0, 390)
  ctx.quadraticCurveTo(130, 290, 260, 345)
  ctx.quadraticCurveTo(380, 275, 512, 360)
  ctx.lineTo(512, 512)
  ctx.lineTo(0, 512)
  ctx.closePath()
  ctx.fill()

  // Warm golden moon
  ctx.fillStyle = 'rgba(238, 198, 122, 0.48)'
  ctx.beginPath()
  ctx.arc(325, 165, 86, 0, Math.PI * 2)
  ctx.fill()

  // Ink plum branch
  ctx.strokeStyle = '#473225'
  ctx.lineWidth = 9
  ctx.lineCap = 'round'
  ctx.beginPath()
  ctx.moveTo(56, 412)
  ctx.quadraticCurveTo(185, 322, 265, 235)
  ctx.quadraticCurveTo(335, 165, 428, 145)
  ctx.stroke()

  ctx.lineWidth = 5
  ctx.beginPath()
  ctx.moveTo(215, 280)
  ctx.quadraticCurveTo(190, 200, 130, 165)
  ctx.stroke()
  ctx.beginPath()
  ctx.moveTo(290, 210)
  ctx.quadraticCurveTo(360, 225, 415, 265)
  ctx.stroke()

  const blossoms = [
    [138, 166, 13], [176, 192, 11], [238, 252, 14], [278, 218, 12],
    [325, 178, 15], [372, 154, 12], [412, 148, 10], [365, 232, 11], [404, 258, 9],
  ]
  for (const [bx, by, br] of blossoms) {
    ctx.fillStyle = '#D15B47'
    for (let p = 0; p < 5; p++) {
      const a = (p / 5) * Math.PI * 2
      ctx.beginPath()
      ctx.arc(bx + Math.cos(a) * br * 0.55, by + Math.sin(a) * br * 0.55, br * 0.48, 0, Math.PI * 2)
      ctx.fill()
    }
    ctx.fillStyle = '#F7C95B'
    ctx.beginPath()
    ctx.arc(bx, by, br * 0.28, 0, Math.PI * 2)
    ctx.fill()
  }

  ctx.fillStyle = '#3B281E'
  ctx.font = 'bold 54px "KaiTi", "STKaiti", "Microsoft YaHei", serif'
  ctx.textAlign = 'center'
  ctx.fillText('家', 118, 290)
  ctx.fillText('和', 118, 356)

  ctx.fillStyle = '#B83A2D'
  ctx.fillRect(102, 374, 32, 32)
  ctx.fillStyle = '#FFF6E5'
  ctx.font = 'bold 18px serif'
  ctx.fillText('福', 118, 396)

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** Dynamic OLED facial expression canvas for companion cat 小栖 */
export function createCompanionFaceTexture(): {
  canvas: HTMLCanvasElement
  texture: THREE.CanvasTexture
  redraw: (blink: boolean, happy: boolean) => void
} {
  const [canvas, ctx] = makeCanvas(256, 144)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace

  const redraw = (blink: boolean, happy: boolean) => {
    ctx.fillStyle = '#1E1916'
    ctx.fillRect(0, 0, 256, 144)

    // Soft screen inner vignette
    const grad = ctx.createRadialGradient(128, 72, 20, 128, 72, 130)
    grad.addColorStop(0, 'rgba(255, 220, 130, 0.12)')
    grad.addColorStop(1, 'rgba(0, 0, 0, 0)')
    ctx.fillStyle = grad
    ctx.fillRect(0, 0, 256, 144)

    // Rosy glowing cheeks
    ctx.fillStyle = 'rgba(255, 138, 122, 0.55)'
    ctx.beginPath()
    ctx.ellipse(46, 92, 18, 10, 0, 0, Math.PI * 2)
    ctx.ellipse(210, 92, 18, 10, 0, 0, Math.PI * 2)
    ctx.fill()

    // Glowing golden eyes
    ctx.strokeStyle = '#FFE488'
    ctx.fillStyle = '#FFE488'
    ctx.lineWidth = 9
    ctx.lineCap = 'round'
    ctx.shadowColor = '#FFB833'
    ctx.shadowBlur = 12

    if (blink) {
      ctx.beginPath()
      ctx.moveTo(64, 68)
      ctx.lineTo(100, 68)
      ctx.moveTo(156, 68)
      ctx.lineTo(192, 68)
      ctx.stroke()
    } else if (happy) {
      ctx.beginPath()
      ctx.arc(82, 74, 18, Math.PI * 1.12, Math.PI * 1.88)
      ctx.stroke()
      ctx.beginPath()
      ctx.arc(174, 74, 18, Math.PI * 1.12, Math.PI * 1.88)
      ctx.stroke()
    } else {
      ctx.beginPath()
      ctx.arc(82, 66, 15, 0, Math.PI * 2)
      ctx.arc(174, 66, 15, 0, Math.PI * 2)
      ctx.fill()
      ctx.shadowBlur = 0
      ctx.fillStyle = '#FFFDF5'
      ctx.beginPath()
      ctx.arc(88, 60, 5, 0, Math.PI * 2)
      ctx.arc(180, 60, 5, 0, Math.PI * 2)
      ctx.fill()
    }

    // Tiny cute cat mouth "w"
    ctx.shadowBlur = 6
    ctx.strokeStyle = '#FFD980'
    ctx.lineWidth = 5
    ctx.beginPath()
    ctx.arc(118, 92, 10, 0.15 * Math.PI, 0.85 * Math.PI)
    ctx.arc(138, 92, 10, 0.15 * Math.PI, 0.85 * Math.PI)
    ctx.stroke()
    ctx.shadowBlur = 0

    texture.needsUpdate = true
  }

  redraw(false, true)
  return { canvas, texture, redraw }
}

export function createSunbeamGradientTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(256, 256)
  ctx.clearRect(0, 0, 256, 256)

  // Horizontal falloff from window (left) into room (right)
  const hGrad = ctx.createLinearGradient(0, 0, 256, 0)
  hGrad.addColorStop(0.0, 'rgba(255, 234, 172, 0.0)')
  hGrad.addColorStop(0.12, 'rgba(255, 234, 172, 0.34)')
  hGrad.addColorStop(0.55, 'rgba(255, 222, 144, 0.14)')
  hGrad.addColorStop(1.0, 'rgba(255, 215, 130, 0.0)')
  ctx.fillStyle = hGrad
  ctx.fillRect(0, 0, 256, 256)

  // Soft vertical edge mask so top & bottom edges never show hard quad corners
  ctx.globalCompositeOperation = 'destination-in'
  const vGrad = ctx.createLinearGradient(0, 0, 0, 256)
  vGrad.addColorStop(0.0, 'rgba(255, 255, 255, 0.0)')
  vGrad.addColorStop(0.22, 'rgba(255, 255, 255, 0.95)')
  vGrad.addColorStop(0.78, 'rgba(255, 255, 255, 0.95)')
  vGrad.addColorStop(1.0, 'rgba(255, 255, 255, 0.0)')
  ctx.fillStyle = vGrad
  ctx.fillRect(0, 0, 256, 256)
  ctx.globalCompositeOperation = 'source-over'

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

export function createFloorSunPatchTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(512, 512)
  ctx.clearRect(0, 0, 512, 512)
  const grad = ctx.createRadialGradient(220, 256, 20, 256, 256, 250)
  grad.addColorStop(0, 'rgba(255, 226, 148, 0.46)')
  grad.addColorStop(0.7, 'rgba(255, 214, 128, 0.18)')
  grad.addColorStop(1, 'rgba(255, 214, 128, 0.0)')
  ctx.fillStyle = grad
  ctx.fillRect(28, 44, 456, 424)

  ctx.globalCompositeOperation = 'destination-out'
  ctx.fillStyle = 'rgba(0,0,0,0.68)'
  for (const x of [175, 335]) ctx.fillRect(x, 0, 14, 512)
  for (const y of [175, 335]) ctx.fillRect(0, y, 512, 14)
  ctx.globalCompositeOperation = 'source-over'

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

export function createSteamSpriteTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(128, 128)
  const grad = ctx.createRadialGradient(64, 64, 6, 64, 64, 60)
  grad.addColorStop(0, 'rgba(255, 252, 245, 0.72)')
  grad.addColorStop(0.5, 'rgba(255, 248, 236, 0.28)')
  grad.addColorStop(1, 'rgba(255, 248, 236, 0.0)')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 128, 128)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** Soft glowing golden bokeh circle for floating sunlight dust motes (avoids harsh square WebGL points) */
export function createDustSpriteTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(64, 64)
  ctx.clearRect(0, 0, 64, 64)
  const grad = ctx.createRadialGradient(32, 32, 2, 32, 32, 30)
  grad.addColorStop(0, 'rgba(255, 248, 214, 1.0)')
  grad.addColorStop(0.45, 'rgba(255, 228, 152, 0.65)')
  grad.addColorStop(1, 'rgba(255, 214, 120, 0.0)')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 64, 64)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

export type LightingMood = 'afternoon' | 'dusk' | 'night'

/** Redrawable golden-hour / dusk / moonlit sky & courtyard foliage outside the Chinese window */
export function drawWindowBackdrop(canvas: HTMLCanvasElement, mood: LightingMood = 'afternoon'): void {
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const w = canvas.width
  const h = canvas.height

  const sky = ctx.createLinearGradient(0, 0, 0, h)
  if (mood === 'afternoon') {
    sky.addColorStop(0, '#FFE7AE')
    sky.addColorStop(0.55, '#FFD382')
    sky.addColorStop(1, '#F2B86B')
  } else if (mood === 'dusk') {
    sky.addColorStop(0, '#6F4975')
    sky.addColorStop(0.42, '#C86752')
    sky.addColorStop(0.78, '#F29A52')
    sky.addColorStop(1, '#FFD08A')
  } else {
    sky.addColorStop(0, '#101B38')
    sky.addColorStop(0.55, '#1B2E58')
    sky.addColorStop(1, '#2B4270')
  }
  ctx.fillStyle = sky
  ctx.fillRect(0, 0, w, h)

  if (mood === 'night') {
    // Soft crescent moon & glowing lunar halo
    const moonHalo = ctx.createRadialGradient(148, 108, 14, 148, 108, 130)
    moonHalo.addColorStop(0, 'rgba(255, 246, 210, 0.92)')
    moonHalo.addColorStop(0.3, 'rgba(205, 224, 255, 0.35)')
    moonHalo.addColorStop(1, 'rgba(130, 170, 235, 0.0)')
    ctx.fillStyle = moonHalo
    ctx.fillRect(0, 0, w, h)

    // Pure luminous crescent moon (drawn via clipped path without dark disc artifact)
    ctx.save()
    ctx.translate(148, 108)
    ctx.rotate(-0.35)
    ctx.fillStyle = '#FFF7D6'
    ctx.beginPath()
    ctx.arc(0, 0, 26, Math.PI * 0.25, Math.PI * 1.75, false)
    ctx.quadraticCurveTo(-8, 0, 26 * Math.cos(Math.PI * 0.25), 26 * Math.sin(Math.PI * 0.25))
    ctx.closePath()
    ctx.fill()
    ctx.restore()

    // Twinkling stars
    ctx.fillStyle = 'rgba(255, 248, 224, 0.85)'
    for (const [sx, sy, sr] of [
      [58, 52, 2.2],
      [252, 64, 2.6],
      [340, 44, 1.8],
      [415, 86, 2.4],
      [296, 128, 1.7],
      [88, 166, 1.6],
      [462, 146, 2.0],
      [212, 184, 1.5],
    ]) {
      ctx.beginPath()
      ctx.arc(sx, sy, sr, 0, Math.PI * 2)
      ctx.fill()
    }
  } else {
    // Warm afternoon or low sunset sun halo
    const sy = mood === 'dusk' ? 235 : 118
    const sunGlow = ctx.createRadialGradient(152, sy, 12, 152, sy, 195)
    sunGlow.addColorStop(0, mood === 'dusk' ? 'rgba(255, 224, 154, 0.95)' : 'rgba(255, 252, 232, 0.92)')
    sunGlow.addColorStop(0.4, mood === 'dusk' ? 'rgba(255, 156, 92, 0.48)' : 'rgba(255, 236, 176, 0.45)')
    sunGlow.addColorStop(1, 'rgba(255, 215, 130, 0.0)')
    ctx.fillStyle = sunGlow
    ctx.fillRect(0, 0, w, h)
  }

  // Soft distant courtyard trees / bamboo canopy silhouettes
  ctx.fillStyle =
    mood === 'night'
      ? 'rgba(12, 22, 46, 0.62)'
      : mood === 'dusk'
        ? 'rgba(84, 42, 46, 0.36)'
        : 'rgba(176, 140, 86, 0.26)'
  for (const [cx, cy, r] of [
    [60, 340, 90],
    [155, 355, 82],
    [290, 360, 96],
    [430, 332, 108],
    [475, 250, 74],
  ]) {
    ctx.beginPath()
    ctx.arc(cx, cy, r, 0, Math.PI * 2)
    ctx.fill()
  }

  // Delicate foreground sunlit willow/osmanthus leaves near top-right corner
  ctx.fillStyle =
    mood === 'night'
      ? 'rgba(18, 32, 62, 0.48)'
      : mood === 'dusk'
        ? 'rgba(92, 46, 44, 0.3)'
        : 'rgba(138, 124, 72, 0.22)'
  for (let i = 0; i < 14; i++) {
    const lx = 330 + i * 13
    const ly = 36 + Math.sin(i * 0.9) * 28 + (i % 3) * 14
    ctx.save()
    ctx.translate(lx, ly)
    ctx.rotate(-0.4 + (i % 4) * 0.22)
    ctx.beginPath()
    ctx.ellipse(0, 0, 22, 8, 0, 0, Math.PI * 2)
    ctx.fill()
    ctx.restore()
  }
}

export function createWindowBackdropTexture(mood: LightingMood = 'afternoon'): {
  canvas: HTMLCanvasElement
  texture: THREE.CanvasTexture
} {
  const [canvas] = makeCanvas(512, 384)
  drawWindowBackdrop(canvas, mood)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  return { canvas, texture }
}

/** Cozy herringbone-knit terracotta & cream throw blanket texture */
export function createKnittedBlanketTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(256, 256)
  ctx.fillStyle = '#D98654'
  ctx.fillRect(0, 0, 256, 256)

  // Warm woven cream & ochre stripes
  const stripes: [number, number, string][] = [
    [0, 24, '#F4E4C8'],
    [34, 10, '#A84B2C'],
    [118, 18, '#F4E4C8'],
    [212, 10, '#A84B2C'],
    [232, 24, '#F4E4C8'],
  ]
  for (const [sy, sh, col] of stripes) {
    ctx.fillStyle = col
    ctx.fillRect(0, sy, 256, sh)
  }

  // Fine knitted chevron weave
  ctx.strokeStyle = 'rgba(90, 42, 18, 0.14)'
  ctx.lineWidth = 1.5
  for (let y = 0; y < 256; y += 8) {
    ctx.beginPath()
    for (let x = 0; x <= 256; x += 12) {
      ctx.lineTo(x, y + (x % 24 === 0 ? 0 : 4))
    }
    ctx.stroke()
  }

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping
  return tex
}

function drawPersonInPhoto(
  ctx: CanvasRenderingContext2D,
  member: FamilyMember,
  cx: number,
  cy: number,
  scale: number,
) {
  ctx.save()
  ctx.translate(cx, cy)
  ctx.scale(scale, scale)

  // Soft drop shadow behind portrait person
  ctx.shadowColor = 'rgba(72, 42, 18, 0.18)'
  ctx.shadowBlur = 10
  ctx.shadowOffsetY = 4

  // Sweater with subtle shading
  const shirtGrad = ctx.createLinearGradient(-50, 40, 50, 120)
  shirtGrad.addColorStop(0, member.shirtColor)
  shirtGrad.addColorStop(1, member.accentColor)
  ctx.fillStyle = shirtGrad
  ctx.beginPath()
  ctx.ellipse(0, 82, 54, 48, 0, Math.PI, Math.PI * 2)
  ctx.lineTo(54, 118)
  ctx.lineTo(-54, 118)
  ctx.closePath()
  ctx.fill()
  ctx.shadowBlur = 0
  ctx.shadowOffsetY = 0

  ctx.fillStyle = '#FFF7EB'
  ctx.beginPath()
  ctx.arc(0, 38, 16, 0, Math.PI)
  ctx.fill()

  ctx.fillStyle = '#F4C39E'
  ctx.fillRect(-10, 18, 20, 22)

  ctx.fillStyle = member.hairColor
  if (member.id === 'daughter') {
    ctx.beginPath()
    ctx.ellipse(0, -4, 44, 46, 0, 0, Math.PI * 2)
    ctx.fill()
  } else if (member.id === 'granddaughter') {
    ctx.beginPath()
    ctx.arc(-44, -8, 18, 0, Math.PI * 2)
    ctx.arc(44, -8, 18, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = '#E06055'
    ctx.beginPath()
    ctx.arc(-32, -18, 6, 0, Math.PI * 2)
    ctx.arc(32, -18, 6, 0, Math.PI * 2)
    ctx.fill()
  }

  // Face with warm skin radial gradient
  const faceGrad = ctx.createRadialGradient(-8, -18, 6, 0, -8, 38)
  faceGrad.addColorStop(0, '#FFE9D4')
  faceGrad.addColorStop(1, '#F5CBA9')
  ctx.fillStyle = faceGrad
  ctx.beginPath()
  ctx.arc(0, -10, 36, 0, Math.PI * 2)
  ctx.fill()

  ctx.beginPath()
  ctx.arc(-35, -8, 7, 0, Math.PI * 2)
  ctx.arc(35, -8, 7, 0, Math.PI * 2)
  ctx.fill()

  ctx.fillStyle = member.hairColor
  if (member.id === 'grandson') {
    ctx.fillStyle = '#3F7D6E'
    ctx.beginPath()
    ctx.arc(0, -20, 37, Math.PI, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = '#2D5E52'
    ctx.beginPath()
    ctx.ellipse(12, -20, 38, 8, -0.06, 0, Math.PI * 2)
    ctx.fill()
  } else {
    ctx.beginPath()
    ctx.arc(0, -18, 37, Math.PI * 1.04, Math.PI * 1.96)
    ctx.quadraticCurveTo(10, -28, -36, -18)
    ctx.fill()
  }

  ctx.fillStyle = 'rgba(240, 128, 114, 0.38)'
  ctx.beginPath()
  ctx.ellipse(-18, 0, 7, 4.5, 0, 0, Math.PI * 2)
  ctx.ellipse(18, 0, 7, 4.5, 0, 0, Math.PI * 2)
  ctx.fill()

  ctx.strokeStyle = '#36261E'
  ctx.lineWidth = 3.2
  ctx.lineCap = 'round'
  ctx.beginPath()
  ctx.arc(-13, -10, 5.5, Math.PI * 1.15, Math.PI * 1.85)
  ctx.stroke()
  ctx.beginPath()
  ctx.arc(13, -10, 5.5, Math.PI * 1.15, Math.PI * 1.85)
  ctx.stroke()

  if (member.id === 'daughter') {
    ctx.strokeStyle = '#6E4A2E'
    ctx.lineWidth = 2.6
    ctx.beginPath()
    ctx.arc(-13, -10, 11, 0, Math.PI * 2)
    ctx.stroke()
    ctx.beginPath()
    ctx.arc(13, -10, 11, 0, Math.PI * 2)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(-2, -10)
    ctx.lineTo(2, -10)
    ctx.stroke()
  }

  ctx.strokeStyle = '#A84B3C'
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.arc(0, 3, 10, 0.15 * Math.PI, 0.85 * Math.PI)
  ctx.stroke()

  ctx.restore()
}

export function drawFamilyPhoto(
  canvas: HTMLCanvasElement,
  theme: PhotoTheme,
  highlightMemberId?: FamilyMember['id'] | null,
): void {
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const w = canvas.width
  const h = canvas.height

  const bg = ctx.createLinearGradient(0, 0, 0, h)
  if (theme === 'classic') {
    bg.addColorStop(0, '#FFF1D6')
    bg.addColorStop(0.65, '#FADCB0')
    bg.addColorStop(1, '#E7BE8A')
  } else {
    bg.addColorStop(0, '#DDF2FF')
    bg.addColorStop(0.58, '#EBF7D8')
    bg.addColorStop(1, '#B8DC9B')
  }
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, w, h)

  if (theme === 'classic') {
    ctx.fillStyle = 'rgba(255, 224, 150, 0.45)'
    ctx.beginPath()
    ctx.arc(320, 120, 120, 0, Math.PI * 2)
    ctx.fill()

    for (const lx of [84, 556]) {
      ctx.strokeStyle = '#B84A39'
      ctx.lineWidth = 3
      ctx.beginPath()
      ctx.moveTo(lx, 0)
      ctx.lineTo(lx, 44)
      ctx.stroke()
      ctx.fillStyle = '#D9534F'
      ctx.beginPath()
      ctx.ellipse(lx, 68, 22, 26, 0, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = '#F7C948'
      ctx.fillRect(lx - 10, 41, 20, 6)
      ctx.fillRect(lx - 10, 92, 20, 6)
    }
  } else {
    ctx.fillStyle = '#FFE07D'
    ctx.beginPath()
    ctx.arc(540, 74, 38, 0, Math.PI * 2)
    ctx.fill()

    ctx.fillStyle = '#9BC97C'
    ctx.beginPath()
    ctx.ellipse(170, 415, 260, 120, 0, Math.PI, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = '#88BC6C'
    ctx.beginPath()
    ctx.ellipse(480, 420, 260, 115, 0, Math.PI, Math.PI * 2)
    ctx.fill()

    ctx.fillStyle = '#FFB7C5'
    const petals = [
      [70, 70], [115, 52], [150, 88], [260, 56], [420, 68], [480, 48], [590, 115], [58, 145],
    ]
    for (const [px, py] of petals) {
      ctx.beginPath()
      ctx.ellipse(px, py, 8, 5, 0.5, 0, Math.PI * 2)
      ctx.fill()
    }
  }

  const daughter = FAMILY_MEMBERS.find((m) => m.id === 'daughter')!
  const son = FAMILY_MEMBERS.find((m) => m.id === 'son')!
  const granddaughter = FAMILY_MEMBERS.find((m) => m.id === 'granddaughter')!
  const grandson = FAMILY_MEMBERS.find((m) => m.id === 'grandson')!

  drawPersonInPhoto(ctx, daughter, daughter.photoAnchor.x, daughter.photoAnchor.y, 1.04)
  drawPersonInPhoto(ctx, son, son.photoAnchor.x, son.photoAnchor.y, 1.08)

  ctx.fillStyle = theme === 'classic' ? 'rgba(255, 248, 232, 0.88)' : 'rgba(255, 255, 255, 0.9)'
  ctx.beginPath()
  ctx.roundRect(262, 338, 116, 42, 21)
  ctx.fill()
  ctx.fillStyle = '#A64E2E'
  ctx.font = 'bold 20px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText(theme === 'classic' ? '温馨全家福' : '春游新合照', 320, 366)

  drawPersonInPhoto(ctx, granddaughter, granddaughter.photoAnchor.x, granddaughter.photoAnchor.y, 0.86)
  drawPersonInPhoto(ctx, grandson, grandson.photoAnchor.x, grandson.photoAnchor.y, 0.86)

  if (highlightMemberId) {
    const target = FAMILY_MEMBERS.find((m) => m.id === highlightMemberId)
    if (target) {
      const { x, y, r } = target.photoAnchor
      ctx.save()
      ctx.fillStyle = 'rgba(42, 28, 16, 0.34)'
      ctx.fillRect(0, 0, w, h)

      ctx.beginPath()
      ctx.arc(x, y + 6, r + 10, 0, Math.PI * 2)
      ctx.clip()
      ctx.fillStyle = theme === 'classic' ? '#FFF2D6' : '#EBF7DE'
      ctx.fillRect(x - r - 20, y - r - 20, (r + 20) * 2, (r + 20) * 2)
      const scale = target.id === 'son' ? 1.08 : target.id === 'daughter' ? 1.04 : 0.86
      drawPersonInPhoto(ctx, target, x, y, scale)
      ctx.restore()

      ctx.save()
      ctx.strokeStyle = '#FFD24C'
      ctx.lineWidth = 8
      ctx.shadowColor = '#FFAE00'
      ctx.shadowBlur = 18
      ctx.beginPath()
      ctx.arc(x, y + 6, r + 10, 0, Math.PI * 2)
      ctx.stroke()

      const pillY = Math.max(26, y - r - 26)
      ctx.shadowBlur = 0
      ctx.fillStyle = '#FFAE00'
      ctx.beginPath()
      ctx.roundRect(x - 56, pillY - 18, 112, 34, 17)
      ctx.fill()
      ctx.fillStyle = '#3B2310'
      ctx.font = 'bold 19px "Microsoft YaHei", sans-serif'
      ctx.textAlign = 'center'
      ctx.fillText('TA 是谁？', x, pillY + 6)
      ctx.restore()
    }
  }

  ctx.strokeStyle = '#FFF9F0'
  ctx.lineWidth = 14
  ctx.strokeRect(7, 7, w - 14, h - 14)
}

export function createFamilyPhotoTexture(theme: PhotoTheme): {
  canvas: HTMLCanvasElement
  texture: THREE.CanvasTexture
} {
  const [canvas] = makeCanvas(640, 440)
  drawFamilyPhoto(canvas, theme, null)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  return { canvas, texture }
}

export function drawCalendarCanvas(canvas: HTMLCanvasElement, hasNewReminder: boolean): void {
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const w = canvas.width
  const h = canvas.height

  const now = new Date()
  const year = now.getFullYear()
  const month = now.getMonth() + 1
  const day = now.getDate()
  const weekdays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
  const weekday = weekdays[now.getDay()]

  ctx.fillStyle = '#FFFDF7'
  ctx.fillRect(0, 0, w, h)

  ctx.fillStyle = '#C43828'
  ctx.fillRect(0, 0, w, 108)

  ctx.fillStyle = '#4A2B1D'
  ctx.beginPath()
  ctx.arc(82, 28, 10, 0, Math.PI * 2)
  ctx.arc(w - 82, 28, 10, 0, Math.PI * 2)
  ctx.fill()

  ctx.fillStyle = '#FFF8E8'
  ctx.font = 'bold 34px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText(`${year}年 ${month}月`, w / 2, 82)

  ctx.fillStyle = '#C43828'
  ctx.font = 'bold 172px "Microsoft YaHei", sans-serif'
  ctx.fillText(String(day), w / 2, 286)

  ctx.fillStyle = '#3B2820'
  ctx.font = 'bold 38px "Microsoft YaHei", sans-serif'
  ctx.fillText(weekday, w / 2, 352)

  ctx.fillStyle = hasNewReminder ? '#FFAE00' : '#F2E4CE'
  ctx.beginPath()
  ctx.roundRect(24, 386, w - 48, 72, 16)
  ctx.fill()

  ctx.fillStyle = hasNewReminder ? '#3D220A' : '#6E4E34'
  ctx.font = 'bold 28px "Microsoft YaHei", sans-serif'
  ctx.fillText(hasNewReminder ? '★ 新提醒：周日团圆饭' : '今日宜：喝茶聊天', w / 2, 432)

  ctx.strokeStyle = '#D9C3A3'
  ctx.lineWidth = 8
  ctx.strokeRect(4, 4, w - 8, h - 8)
}

export function createCalendarTexture(hasNewReminder = false): {
  canvas: HTMLCanvasElement
  texture: THREE.CanvasTexture
} {
  const [canvas] = makeCanvas(384, 480)
  drawCalendarCanvas(canvas, hasNewReminder)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  return { canvas, texture }
}

/** Crisp vintage Chinese ivory wall-clock dial with warm brass markers & clear numerals */
export function createClockFaceTexture(): THREE.CanvasTexture {
  const [canvas, ctx] = makeCanvas(512, 512)
  const cx = 256
  const cy = 256

  const grad = ctx.createRadialGradient(cx, cy, 24, cx, cy, 248)
  grad.addColorStop(0, '#FFFDF6')
  grad.addColorStop(0.84, '#F5E9D3')
  grad.addColorStop(1, '#E0C9A4')
  ctx.fillStyle = grad
  ctx.beginPath()
  ctx.arc(cx, cy, 250, 0, Math.PI * 2)
  ctx.fill()

  ctx.strokeStyle = '#9C7240'
  ctx.lineWidth = 6
  ctx.beginPath()
  ctx.arc(cx, cy, 232, 0, Math.PI * 2)
  ctx.stroke()

  // 60 minute ticks
  for (let i = 0; i < 60; i++) {
    const ang = (i / 60) * Math.PI * 2 - Math.PI / 2
    const isHour = i % 5 === 0
    const r0 = isHour ? 204 : 216
    const r1 = 226
    ctx.strokeStyle = isHour ? '#4A2B16' : '#9B7B56'
    ctx.lineWidth = isHour ? 6 : 2.5
    ctx.beginPath()
    ctx.moveTo(cx + Math.cos(ang) * r0, cy + Math.sin(ang) * r0)
    ctx.lineTo(cx + Math.cos(ang) * r1, cy + Math.sin(ang) * r1)
    ctx.stroke()
  }

  // Clear elderly-friendly numerals
  ctx.fillStyle = '#3C2210'
  ctx.font = 'bold 42px Georgia, "Microsoft YaHei", serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  for (let n = 1; n <= 12; n++) {
    const ang = (n / 12) * Math.PI * 2 - Math.PI / 2
    ctx.fillText(String(n), cx + Math.cos(ang) * 168, cy + Math.sin(ang) * 168)
  }

  ctx.fillStyle = '#9C6234'
  ctx.font = 'bold 20px "Microsoft YaHei", sans-serif'
  ctx.fillText('岁 月 静 好', cx, cy + 78)

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}
