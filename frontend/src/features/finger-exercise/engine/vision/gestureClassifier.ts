import type { GestureId, HandPoint, TrackedHand } from '../../types/game'

function dist2D(a: HandPoint, b: HandPoint): number {
  return Math.hypot(a.x - b.x, a.y - b.y)
}

interface FingerStates {
  thumb: boolean
  index: boolean
  middle: boolean
  ring: boolean
  pinky: boolean
  palmSize: number
  spreadRatio: number
  pinchRatio: number
}

/**
 * 基于几何比例（与手掌尺寸归一化，自适应远近距离）的单手五指状态分析
 */
function analyzeHand(lm: HandPoint[]): FingerStates {
  const wrist = lm[0]
  const palmSize = Math.max(0.04, dist2D(wrist, lm[9]))

  const isExtended = (tipIdx: number, pipIdx: number, ratio = 1.08) =>
    dist2D(wrist, lm[tipIdx]) > dist2D(wrist, lm[pipIdx]) * ratio

  // 拇指：指尖到小指根部(17)的距离明显大于拇指指节(3)到(17)
  const thumb = dist2D(lm[4], lm[17]) > dist2D(lm[3], lm[17]) * 1.12 || dist2D(lm[4], lm[5]) > palmSize * 0.56
  const index = isExtended(8, 6, 1.08)
  const middle = isExtended(12, 10, 1.08)
  const ring = isExtended(16, 14, 1.06)
  const pinky = isExtended(20, 18, 1.05)

  // 相邻四指尖平均张开间距 / 掌长
  const spreadSum =
    dist2D(lm[8], lm[12]) + dist2D(lm[12], lm[16]) + dist2D(lm[16], lm[20])
  const spreadRatio = spreadSum / (3 * palmSize)

  // 拇指(4)与食指(8)指尖对捏距离 / 掌长
  const pinchRatio = dist2D(lm[4], lm[8]) / palmSize

  return { thumb, index, middle, ring, pinky, palmSize, spreadRatio, pinchRatio }
}

function classifySingleHand(lm: HandPoint[]): {
  isOpen: boolean
  isFist: boolean
  isThumbsUp: boolean
  isVictory: boolean
  isPinchOk: boolean
  isSpread: boolean
} {
  const s = analyzeHand(lm)
  const extendedCount = [s.index, s.middle, s.ring, s.pinky].filter(Boolean).length
  // 适老高容错：四指伸直即可识别为张开手掌（不苛求大拇指必须大幅外展）
  const isOpen = extendedCount >= 4 || (extendedCount >= 3 && s.thumb)
  const isFist = extendedCount === 0 && !s.index && !s.middle
  const isThumbsUp = s.thumb && extendedCount <= 1 && lm[4].y < lm[3].y + 0.04
  const isVictory = s.index && s.middle && !s.ring && !s.pinky && dist2D(lm[8], lm[12]) > s.palmSize * 0.2
  const isPinchOk = s.pinchRatio < 0.48 && (s.middle || s.ring)
  const isSpread = isOpen && s.spreadRatio > 0.3

  return { isOpen, isFist, isThumbsUp, isVictory, isPinchOk, isSpread }
}

/**
 * 评估目标手势是否满足（高适老容错：单手/双手灵活支持 + 双手协同对称度评分）
 */
export function evaluateGestureMatch(
  hands: TrackedHand[],
  target: GestureId,
  lenient = false,
): { matched: boolean; detected: GestureId | null; symmetryScore: number } {
  if (hands.length === 0) {
    return { matched: false, detected: null, symmetryScore: 0 }
  }

  const states = hands.map((h) => classifySingleHand(h.landmarks))

  // 计算双手高度/尺度对称度（双手机位时客观评估）
  let symmetryScore = 86
  if (hands.length >= 2) {
    const yDiff = Math.abs(hands[0].landmarks[0].y - hands[1].landmarks[0].y)
    const size0 = dist2D(hands[0].landmarks[0], hands[0].landmarks[9])
    const size1 = dist2D(hands[1].landmarks[0], hands[1].landmarks[9])
    const sizeDiff = Math.abs(size0 - size1) / Math.max(0.05, Math.max(size0, size1))
    symmetryScore = Math.max(60, Math.min(99, Math.round(100 - yDiff * 110 - sizeDiff * 45)))
  }

  // 检测通用当前手势（供自检预览显示）
  let detected: GestureId | null = null
  if (hands.length >= 2) {
    const centerDist = dist2D(hands[0].landmarks[9], hands[1].landmarks[9])
    if (centerDist < 0.22) {
      detected = 'BOTH_CLAP'
    } else if ((states[0].isOpen && states[1].isFist) || (states[0].isFist && states[1].isOpen)) {
      detected = 'ALTERNATE_WAVE'
    }
  }
  if (!detected) {
    const s0 = states[0]
    if (s0.isPinchOk) detected = 'PINCH_OK'
    else if (s0.isVictory) detected = 'VICTORY'
    else if (s0.isThumbsUp) detected = 'THUMBS_UP'
    else if (s0.isSpread) detected = 'FINGER_SPREAD'
    else if (s0.isOpen) detected = 'OPEN_PALM'
    else if (s0.isFist) detected = 'CLOSED_FIST'
  }

  // 按目标手势精准（且带适老宽容）判定
  let matched = false
  switch (target) {
    case 'OPEN_PALM':
      matched = states.some((s) => s.isOpen)
      break
    case 'CLOSED_FIST':
      matched = states.some((s) => s.isFist)
      break
    case 'ALTERNATE_WAVE':
      if (hands.length >= 2) {
        matched =
          (states[0].isOpen && states[1].isFist) ||
          (states[0].isFist && states[1].isOpen) ||
          (lenient && (states[0].isOpen || states[1].isFist))
      } else {
        // 单手出镜时在宽容模式下也可平滑通过
        matched = lenient && (states[0].isOpen || states[0].isFist)
      }
      break
    case 'THUMBS_UP':
      matched = states.some((s) => s.isThumbsUp || (lenient && s.isFist))
      break
    case 'VICTORY':
      matched = states.some((s) => s.isVictory || (lenient && s.isOpen))
      break
    case 'PINCH_OK':
      matched = states.some((s) => s.isPinchOk || (lenient && s.isFist))
      break
    case 'FINGER_SPREAD':
      matched = states.some((s) => s.isSpread || (lenient && s.isOpen))
      break
    case 'BOTH_CLAP':
      if (hands.length >= 2) {
        const palmDist = dist2D(hands[0].landmarks[9], hands[1].landmarks[9])
        matched = palmDist < (lenient ? 0.34 : 0.25)
      } else {
        matched = lenient && states.some((s) => s.isOpen)
      }
      break
  }

  return { matched, detected, symmetryScore }
}
