import type { HandPoint } from '../../types/game'

/**
 * 自研一维 One-Euro 滤波器（低速时强平滑消除抖动，高速运动时低延迟跟随）
 */
class OneEuro1D {
  private prevX: number | null = null
  private prevDx = 0
  private readonly minCutoff: number
  private readonly beta: number
  private readonly dCutoff: number

  constructor(minCutoff = 1.4, beta = 0.04, dCutoff = 1.0) {
    this.minCutoff = minCutoff
    this.beta = beta
    this.dCutoff = dCutoff
  }

  private alpha(cutoff: number, dt: number): number {
    const tau = 1 / (2 * Math.PI * cutoff)
    return 1 / (1 + tau / Math.max(0.001, dt))
  }

  filter(x: number, dt: number): number {
    if (this.prevX === null) {
      this.prevX = x
      this.prevDx = 0
      return x
    }
    const dx = (x - this.prevX) / Math.max(0.001, dt)
    const aD = this.alpha(this.dCutoff, dt)
    const edX = aD * dx + (1 - aD) * this.prevDx
    const cutoff = this.minCutoff + this.beta * Math.abs(edX)
    const a = this.alpha(cutoff, dt)
    const filtered = a * x + (1 - a) * this.prevX
    this.prevX = filtered
    this.prevDx = edX
    return filtered
  }

  reset() {
    this.prevX = null
    this.prevDx = 0
  }
}

/**
 * 21 点 3D 手部骨架抗抖滤波器 + 抖动指数评估器
 */
export class HandLandmarkFilter {
  private filters: Array<[OneEuro1D, OneEuro1D, OneEuro1D]> = []
  private lastRaw: HandPoint[] | null = null

  constructor() {
    for (let i = 0; i < 21; i++) {
      this.filters.push([new OneEuro1D(1.5, 0.05), new OneEuro1D(1.5, 0.05), new OneEuro1D(1.2, 0.03)])
    }
  }

  apply(raw: HandPoint[], dt: number): { smoothed: HandPoint[]; jitter: number } {
    let jitterSum = 0
    const smoothed: HandPoint[] = raw.map((p, i) => {
      const f = this.filters[i]
      const sx = f[0].filter(p.x, dt)
      const sy = f[1].filter(p.y, dt)
      const sz = f[2].filter(p.z, dt)
      if (this.lastRaw && this.lastRaw[i]) {
        const prev = this.lastRaw[i]
        jitterSum += Math.hypot(p.x - prev.x, p.y - prev.y)
      }
      return { x: sx, y: sy, z: sz }
    })
    this.lastRaw = raw.map((p) => ({ ...p }))
    return { smoothed, jitter: jitterSum / 21 }
  }

  reset() {
    this.filters.forEach(([fx, fy, fz]) => {
      fx.reset()
      fy.reset()
      fz.reset()
    })
    this.lastRaw = null
  }
}
