import * as THREE from 'three'

export interface WoodTextureSet {
  map: THREE.CanvasTexture
  roughnessMap: THREE.CanvasTexture
  dispose: () => void
}

/**
 * 程序化生成高细节暖红木剧场地板 PBR 纹理
 */
export function createWarmWoodTextures(): WoodTextureSet {
  const size = 1024

  const colorCanvas = document.createElement('canvas')
  colorCanvas.width = size
  colorCanvas.height = size
  const ctx = colorCanvas.getContext('2d')!

  ctx.fillStyle = '#5a321a'
  ctx.fillRect(0, 0, size, size)

  const plankCount = 10
  const plankH = size / plankCount
  for (let i = 0; i < plankCount; i++) {
    const y = i * plankH
    const shade = ((i * 7) % 5) * 6 - 12
    const r = 106 + shade
    const g = 58 + Math.round(shade * 0.6)
    const b = 30 + Math.round(shade * 0.4)

    const grad = ctx.createLinearGradient(0, y, size, y + plankH)
    grad.addColorStop(0, `rgb(${r}, ${g}, ${b})`)
    grad.addColorStop(0.45, `rgb(${r + 16}, ${g + 10}, ${b + 5})`)
    grad.addColorStop(1, `rgb(${r - 8}, ${g - 5}, ${b - 2})`)
    ctx.fillStyle = grad
    ctx.fillRect(0, y, size, plankH)

    // 细腻木纹纤维
    ctx.strokeStyle = 'rgba(38, 16, 6, 0.24)'
    ctx.lineWidth = 1.4
    for (let gIdx = 0; gIdx < 12; gIdx++) {
      const gy = y + ((gIdx + 0.5) / 12) * plankH
      ctx.beginPath()
      ctx.moveTo(0, gy)
      for (let x = 0; x <= size; x += 32) {
        ctx.lineTo(x, gy + Math.sin(x * 0.018 + i * 2.1 + gIdx) * 3)
      }
      ctx.stroke()
    }

    // 木板拼缝与微光边缘
    ctx.fillStyle = 'rgba(22, 9, 3, 0.62)'
    ctx.fillRect(0, y, size, 2.5)
    ctx.fillStyle = 'rgba(255, 212, 148, 0.07)'
    ctx.fillRect(0, y + 2.5, size, 1.5)

    const seamX = ((i * 251 + 140) % (size - 120)) + 60
    ctx.fillStyle = 'rgba(22, 9, 3, 0.55)'
    ctx.fillRect(seamX, y, 2.5, plankH)
  }

  const roughCanvas = document.createElement('canvas')
  roughCanvas.width = size
  roughCanvas.height = size
  const rctx = roughCanvas.getContext('2d')!
  rctx.fillStyle = '#585858'
  rctx.fillRect(0, 0, size, size)
  for (let i = 0; i < plankCount; i++) {
    const y = i * plankH
    const tone = 72 + (i % 3) * 14
    rctx.fillStyle = `rgb(${tone}, ${tone}, ${tone})`
    rctx.fillRect(0, y + 3, size, plankH - 4)
    rctx.fillStyle = '#d4d4d4'
    rctx.fillRect(0, y, size, 3)
  }

  const map = new THREE.CanvasTexture(colorCanvas)
  map.colorSpace = THREE.SRGBColorSpace
  map.wrapS = THREE.RepeatWrapping
  map.wrapT = THREE.RepeatWrapping
  map.repeat.set(3, 3)

  const roughnessMap = new THREE.CanvasTexture(roughCanvas)
  roughnessMap.wrapS = THREE.RepeatWrapping
  roughnessMap.wrapT = THREE.RepeatWrapping
  roughnessMap.repeat.set(3, 3)

  return {
    map,
    roughnessMap,
    dispose: () => {
      map.dispose()
      roughnessMap.dispose()
    },
  }
}

/**
 * 复古东方暖金剧场天幕背景纹理（暖红金光晕 + 淡雅云纹放射线）
 */
export function createTheaterBackdropTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 1024
  canvas.height = 512
  const ctx = canvas.getContext('2d')!

  const grad = ctx.createRadialGradient(512, 310, 40, 512, 290, 560)
  grad.addColorStop(0, '#8d4822')
  grad.addColorStop(0.35, '#592318')
  grad.addColorStop(0.75, '#331310')
  grad.addColorStop(1, '#1d0b0a')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 1024, 512)

  // 舞台中心柔和暖金放射光束纹
  ctx.save()
  ctx.translate(512, 320)
  for (let i = 0; i < 24; i++) {
    ctx.rotate(Math.PI / 12)
    ctx.fillStyle = i % 2 === 0 ? 'rgba(255, 206, 118, 0.045)' : 'rgba(255, 206, 118, 0)'
    ctx.beginPath()
    ctx.moveTo(0, 0)
    ctx.lineTo(-26, -540)
    ctx.lineTo(26, -540)
    ctx.closePath()
    ctx.fill()
  }
  ctx.restore()

  // 精致金色细纹双拱装饰线
  ctx.strokeStyle = 'rgba(244, 190, 92, 0.22)'
  ctx.lineWidth = 2
  for (const r of [190, 220, 310]) {
    ctx.beginPath()
    ctx.arc(512, 330, r, Math.PI, Math.PI * 2)
    ctx.stroke()
  }

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/**
 * 舞台中央复古花纹绒面圆地毯纹理
 */
export function createStageRugTexture(): THREE.CanvasTexture {
  const size = 512
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  const c = size / 2

  const grad = ctx.createRadialGradient(c, c, 20, c, c, 248)
  grad.addColorStop(0, '#9e2b25')
  grad.addColorStop(0.72, '#7d1e1b')
  grad.addColorStop(0.88, '#c8832f')
  grad.addColorStop(0.94, '#6e1917')
  grad.addColorStop(1, '#e8b053')
  ctx.fillStyle = grad
  ctx.beginPath()
  ctx.arc(c, c, 248, 0, Math.PI * 2)
  ctx.fill()

  // 金线花瓣饰环
  ctx.strokeStyle = 'rgba(255, 224, 152, 0.55)'
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.arc(c, c, 208, 0, Math.PI * 2)
  ctx.stroke()

  ctx.save()
  ctx.translate(c, c)
  ctx.strokeStyle = 'rgba(255, 224, 152, 0.32)'
  ctx.lineWidth = 2
  for (let i = 0; i < 16; i++) {
    ctx.rotate(Math.PI / 8)
    ctx.beginPath()
    ctx.ellipse(0, -145, 22, 42, 0, 0, Math.PI * 2)
    ctx.stroke()
  }
  ctx.restore()

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/**
 * 程序化生成暖金色发光音符/花瓣 Sprite 纹理
 */
export function createNoteSpriteTexture(symbol: '♪' | '♫' | '✦' | 'petal' = '♪'): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 128
  const ctx = canvas.getContext('2d')!

  if (symbol === 'petal') {
    const grad = ctx.createRadialGradient(64, 54, 6, 64, 64, 46)
    grad.addColorStop(0, '#fff9e6')
    grad.addColorStop(0.55, '#ffd79b')
    grad.addColorStop(1, 'rgba(244, 168, 92, 0)')
    ctx.fillStyle = grad
    ctx.beginPath()
    ctx.ellipse(64, 64, 24, 40, 0.25, 0, Math.PI * 2)
    ctx.fill()
  } else {
    const glow = ctx.createRadialGradient(64, 64, 6, 64, 64, 58)
    glow.addColorStop(0, 'rgba(255, 236, 178, 0.96)')
    glow.addColorStop(0.42, 'rgba(244, 178, 68, 0.44)')
    glow.addColorStop(1, 'rgba(244, 178, 68, 0)')
    ctx.fillStyle = glow
    ctx.fillRect(0, 0, 128, 128)

    ctx.fillStyle = '#fff9e4'
    ctx.font = 'bold 64px "Noto Serif SC", serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.shadowColor = '#f4b649'
    ctx.shadowBlur = 18
    ctx.fillText(symbol, 64, 66)
  }

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/**
 * 程序化生成柔和圆点微尘纹理
 */
export function createDustTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 64
  canvas.height = 64
  const ctx = canvas.getContext('2d')!
  const grad = ctx.createRadialGradient(32, 32, 2, 32, 32, 30)
  grad.addColorStop(0, 'rgba(255, 244, 210, 1)')
  grad.addColorStop(0.4, 'rgba(255, 206, 118, 0.55)')
  grad.addColorStop(1, 'rgba(255, 206, 118, 0)')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 64, 64)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}
