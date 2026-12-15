import type { SongId } from '../../types/game'

interface NoteEvent {
  midi: number
  beats: number
  vel?: number
}

interface SongScore {
  melody: NoteEvent[]
  chords: number[][]
}

const SCORES: Record<SongId, SongScore> = {
  jasmine: {
    melody: [
      { midi: 64, beats: 1, vel: 0.95 }, { midi: 64, beats: 0.5, vel: 0.8 }, { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 69, beats: 0.5, vel: 0.95 }, { midi: 72, beats: 0.5, vel: 1.05 }, { midi: 72, beats: 0.5, vel: 0.9 }, { midi: 69, beats: 0.5, vel: 0.85 },
      { midi: 67, beats: 1, vel: 0.95 }, { midi: 67, beats: 0.5, vel: 0.8 }, { midi: 69, beats: 0.5, vel: 0.86 }, { midi: 67, beats: 2, vel: 0.92 },
      { midi: 64, beats: 1, vel: 0.92 }, { midi: 64, beats: 0.5, vel: 0.78 }, { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 69, beats: 0.5, vel: 0.95 }, { midi: 72, beats: 0.5, vel: 1.05 }, { midi: 72, beats: 0.5, vel: 0.9 }, { midi: 69, beats: 0.5, vel: 0.84 },
      { midi: 67, beats: 1, vel: 0.95 }, { midi: 67, beats: 0.5, vel: 0.8 }, { midi: 69, beats: 0.5, vel: 0.86 }, { midi: 67, beats: 2, vel: 0.9 },
      { midi: 67, beats: 1, vel: 0.92 }, { midi: 67, beats: 1, vel: 0.86 }, { midi: 67, beats: 1, vel: 0.92 }, { midi: 64, beats: 0.5, vel: 0.8 }, { midi: 67, beats: 0.5, vel: 0.86 },
      { midi: 69, beats: 1, vel: 0.98 }, { midi: 69, beats: 1, vel: 0.9 }, { midi: 67, beats: 2, vel: 0.92 },
      { midi: 64, beats: 1, vel: 0.92 }, { midi: 62, beats: 0.5, vel: 0.8 }, { midi: 64, beats: 0.5, vel: 0.84 }, { midi: 67, beats: 1, vel: 0.94 }, { midi: 64, beats: 0.5, vel: 0.82 }, { midi: 62, beats: 0.5, vel: 0.78 },
      { midi: 60, beats: 1, vel: 0.92 }, { midi: 60, beats: 0.5, vel: 0.8 }, { midi: 62, beats: 0.5, vel: 0.84 }, { midi: 60, beats: 2, vel: 0.88 },
    ],
    chords: [
      [48, 55, 60, 64],
      [53, 57, 60, 65],
      [48, 55, 60, 64],
      [55, 59, 62, 67],
      [48, 55, 60, 64],
      [53, 57, 60, 65],
      [55, 59, 62, 67],
      [48, 55, 60, 64],
    ],
  },
  clouds: {
    melody: [
      { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 69, beats: 0.5, vel: 0.94 }, { midi: 72, beats: 1, vel: 1.02 }, { midi: 69, beats: 0.5, vel: 0.85 }, { midi: 67, beats: 0.5, vel: 0.82 }, { midi: 64, beats: 1, vel: 0.9 },
      { midi: 62, beats: 0.5, vel: 0.82 }, { midi: 64, beats: 0.5, vel: 0.88 }, { midi: 67, beats: 1.5, vel: 0.96 }, { midi: 64, beats: 0.5, vel: 0.82 }, { midi: 62, beats: 1, vel: 0.86 },
      { midi: 60, beats: 0.5, vel: 0.86 }, { midi: 62, beats: 0.5, vel: 0.9 }, { midi: 64, beats: 1, vel: 0.95 }, { midi: 67, beats: 1, vel: 0.98 }, { midi: 69, beats: 1, vel: 1.0 },
      { midi: 67, beats: 2, vel: 0.94 }, { midi: 64, beats: 1, vel: 0.85 }, { midi: 0, beats: 1 },
      { midi: 72, beats: 1, vel: 1.02 }, { midi: 74, beats: 0.5, vel: 0.96 }, { midi: 72, beats: 0.5, vel: 0.92 }, { midi: 69, beats: 1, vel: 0.94 }, { midi: 67, beats: 1, vel: 0.9 },
      { midi: 69, beats: 0.5, vel: 0.88 }, { midi: 72, beats: 0.5, vel: 0.96 }, { midi: 69, beats: 1, vel: 0.92 }, { midi: 67, beats: 1, vel: 0.88 }, { midi: 64, beats: 1, vel: 0.86 },
      { midi: 62, beats: 1, vel: 0.9 }, { midi: 64, beats: 0.5, vel: 0.84 }, { midi: 67, beats: 0.5, vel: 0.9 }, { midi: 64, beats: 1, vel: 0.88 }, { midi: 62, beats: 1, vel: 0.82 },
      { midi: 60, beats: 3, vel: 0.9 }, { midi: 0, beats: 1 },
    ],
    chords: [
      [48, 52, 55, 60],
      [50, 55, 59, 62],
      [45, 52, 57, 60],
      [48, 52, 55, 60],
      [53, 57, 60, 65],
      [48, 52, 55, 60],
      [55, 59, 62, 67],
      [48, 52, 55, 60],
    ],
  },
  sweet: {
    melody: [
      { midi: 64, beats: 0.5, vel: 0.86 }, { midi: 67, beats: 0.5, vel: 0.92 }, { midi: 69, beats: 1, vel: 1.0 }, { midi: 64, beats: 0.5, vel: 0.84 }, { midi: 62, beats: 0.5, vel: 0.8 }, { midi: 60, beats: 1, vel: 0.9 },
      { midi: 62, beats: 0.5, vel: 0.84 }, { midi: 64, beats: 0.5, vel: 0.9 }, { midi: 67, beats: 1, vel: 0.96 }, { midi: 64, beats: 2, vel: 0.9 },
      { midi: 69, beats: 0.5, vel: 0.96 }, { midi: 67, beats: 0.5, vel: 0.9 }, { midi: 64, beats: 1, vel: 0.92 }, { midi: 62, beats: 0.5, vel: 0.82 }, { midi: 60, beats: 0.5, vel: 0.8 }, { midi: 62, beats: 1, vel: 0.88 },
      { midi: 60, beats: 3, vel: 0.9 }, { midi: 0, beats: 1 },
      { midi: 67, beats: 0.5, vel: 0.92 }, { midi: 69, beats: 0.5, vel: 0.98 }, { midi: 72, beats: 1, vel: 1.05 }, { midi: 72, beats: 0.5, vel: 0.92 }, { midi: 69, beats: 0.5, vel: 0.88 }, { midi: 67, beats: 1, vel: 0.92 },
      { midi: 69, beats: 0.5, vel: 0.94 }, { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 64, beats: 1, vel: 0.9 }, { midi: 67, beats: 2, vel: 0.92 },
      { midi: 64, beats: 0.5, vel: 0.86 }, { midi: 67, beats: 0.5, vel: 0.92 }, { midi: 69, beats: 1, vel: 0.96 }, { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 64, beats: 0.5, vel: 0.84 }, { midi: 62, beats: 1, vel: 0.86 },
      { midi: 60, beats: 3, vel: 0.9 }, { midi: 0, beats: 1 },
    ],
    chords: [
      [48, 55, 60, 64],
      [45, 52, 57, 60],
      [53, 57, 60, 65],
      [48, 55, 60, 64],
      [53, 57, 60, 65],
      [48, 55, 60, 64],
      [55, 59, 62, 67],
      [48, 55, 60, 64],
    ],
  },
  // 《月亮代表我的心》经典温柔慢板
  moon: {
    melody: [
      { midi: 60, beats: 1, vel: 0.88 }, { midi: 64, beats: 1.5, vel: 0.94 }, { midi: 67, beats: 0.5, vel: 0.86 }, { midi: 72, beats: 1, vel: 1.0 },
      { midi: 71, beats: 1.5, vel: 0.94 }, { midi: 69, beats: 0.5, vel: 0.86 }, { midi: 67, beats: 2, vel: 0.9 },
      { midi: 65, beats: 1, vel: 0.92 }, { midi: 64, beats: 1, vel: 0.88 }, { midi: 62, beats: 1, vel: 0.85 }, { midi: 60, beats: 1, vel: 0.9 },
      { midi: 62, beats: 3, vel: 0.88 }, { midi: 0, beats: 1 },
      { midi: 60, beats: 1, vel: 0.88 }, { midi: 64, beats: 1.5, vel: 0.95 }, { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 72, beats: 1, vel: 1.02 },
      { midi: 71, beats: 1, vel: 0.94 }, { midi: 69, beats: 1, vel: 0.9 }, { midi: 67, beats: 2, vel: 0.92 },
      { midi: 69, beats: 1.5, vel: 0.96 }, { midi: 67, beats: 0.5, vel: 0.86 }, { midi: 64, beats: 1, vel: 0.88 }, { midi: 62, beats: 1, vel: 0.84 },
      { midi: 60, beats: 3, vel: 0.9 }, { midi: 0, beats: 1 },
    ],
    chords: [
      [48, 55, 60, 64],
      [45, 52, 57, 60],
      [53, 57, 60, 65],
      [55, 59, 62, 67],
      [48, 55, 60, 64],
      [45, 52, 57, 60],
      [53, 57, 60, 65],
      [48, 55, 60, 64],
    ],
  },
  // 《康定情歌》欢快西部五声民谣
  kangding: {
    melody: [
      { midi: 64, beats: 0.5, vel: 0.92 }, { midi: 67, beats: 0.5, vel: 0.95 }, { midi: 69, beats: 1, vel: 1.02 }, { midi: 69, beats: 0.5, vel: 0.88 }, { midi: 72, beats: 0.5, vel: 0.98 }, { midi: 69, beats: 1, vel: 0.92 },
      { midi: 67, beats: 0.5, vel: 0.9 }, { midi: 69, beats: 0.5, vel: 0.94 }, { midi: 67, beats: 1, vel: 0.92 }, { midi: 64, beats: 2, vel: 0.88 },
      { midi: 64, beats: 0.5, vel: 0.9 }, { midi: 67, beats: 0.5, vel: 0.94 }, { midi: 69, beats: 1, vel: 1.0 }, { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 64, beats: 0.5, vel: 0.85 }, { midi: 62, beats: 1, vel: 0.86 },
      { midi: 60, beats: 1, vel: 0.92 }, { midi: 62, beats: 1, vel: 0.88 }, { midi: 64, beats: 2, vel: 0.9 },
      { midi: 72, beats: 1, vel: 1.04 }, { midi: 72, beats: 0.5, vel: 0.9 }, { midi: 74, beats: 0.5, vel: 0.98 }, { midi: 72, beats: 1, vel: 0.95 }, { midi: 69, beats: 1, vel: 0.9 },
      { midi: 67, beats: 1, vel: 0.94 }, { midi: 69, beats: 0.5, vel: 0.9 }, { midi: 67, beats: 0.5, vel: 0.86 }, { midi: 64, beats: 2, vel: 0.9 },
      { midi: 62, beats: 0.5, vel: 0.86 }, { midi: 64, beats: 0.5, vel: 0.9 }, { midi: 67, beats: 1, vel: 0.96 }, { midi: 64, beats: 0.5, vel: 0.86 }, { midi: 62, beats: 0.5, vel: 0.82 }, { midi: 60, beats: 1, vel: 0.88 },
      { midi: 60, beats: 3, vel: 0.92 }, { midi: 0, beats: 1 },
    ],
    chords: [
      [45, 52, 57, 60],
      [48, 55, 60, 64],
      [45, 52, 57, 60],
      [55, 59, 62, 67],
      [48, 55, 60, 64],
      [53, 57, 60, 65],
      [55, 59, 62, 67],
      [48, 55, 60, 64],
    ],
  },
  // 《送别》经典学堂乐歌（长亭外古道边）
  farewell: {
    melody: [
      { midi: 67, beats: 1, vel: 0.92 }, { midi: 64, beats: 0.5, vel: 0.82 }, { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 72, beats: 2, vel: 1.0 },
      { midi: 69, beats: 1, vel: 0.94 }, { midi: 72, beats: 1, vel: 0.98 }, { midi: 67, beats: 2, vel: 0.9 },
      { midi: 67, beats: 1, vel: 0.9 }, { midi: 60, beats: 0.5, vel: 0.82 }, { midi: 62, beats: 0.5, vel: 0.84 }, { midi: 64, beats: 1, vel: 0.9 }, { midi: 62, beats: 0.5, vel: 0.82 }, { midi: 60, beats: 0.5, vel: 0.8 },
      { midi: 62, beats: 3, vel: 0.88 }, { midi: 0, beats: 1 },
      { midi: 67, beats: 1, vel: 0.92 }, { midi: 64, beats: 0.5, vel: 0.84 }, { midi: 67, beats: 0.5, vel: 0.88 }, { midi: 72, beats: 1.5, vel: 1.02 }, { midi: 71, beats: 0.5, vel: 0.92 },
      { midi: 69, beats: 1, vel: 0.95 }, { midi: 72, beats: 1, vel: 0.98 }, { midi: 67, beats: 2, vel: 0.92 },
      { midi: 67, beats: 1, vel: 0.9 }, { midi: 62, beats: 0.5, vel: 0.84 }, { midi: 64, beats: 0.5, vel: 0.88 }, { midi: 65, beats: 1, vel: 0.92 }, { midi: 62, beats: 1, vel: 0.85 },
      { midi: 60, beats: 3, vel: 0.92 }, { midi: 0, beats: 1 },
    ],
    chords: [
      [48, 55, 60, 64],
      [53, 57, 60, 65],
      [48, 55, 60, 64],
      [55, 59, 62, 67],
      [48, 55, 60, 64],
      [53, 57, 60, 65],
      [55, 59, 62, 67],
      [48, 55, 60, 64],
    ],
  },
}

function midiToFreq(midi: number): number {
  return 440 * Math.pow(2, (midi - 69) / 12)
}

/**
 * Karplus-Strong 真实物理拨弦建模（离线生成温润木质古筝/尼龙弦采样，零电子振荡器味！）
 */
function synthesizePluckedStringBuffer(ctx: AudioContext, freq: number, durationSec = 2.0): AudioBuffer {
  const sampleRate = ctx.sampleRate
  const length = Math.floor(sampleRate * durationSec)
  const buffer = ctx.createBuffer(1, length, sampleRate)
  const out = buffer.getChannelData(0)

  const period = Math.max(8, Math.round(sampleRate / freq))
  const ring = new Float32Array(period)

  // 用低通平滑后的柔和白噪激励弦体，模拟指腹/玳瑁柔和拨弦
  let prevNoise = 0
  for (let i = 0; i < period; i++) {
    const white = Math.random() * 2 - 1
    prevNoise = prevNoise * 0.55 + white * 0.45
    ring[i] = prevNoise
  }

  // 阻尼系数随音高自适应（高音自然衰减稍快，低音余韵更绵长）
  const damping = freq > 500 ? 0.9945 : 0.9968
  let ptr = 0
  let lpState = 0

  for (let i = 0; i < length; i++) {
    const nextPtr = (ptr + 1) % period
    const avg = 0.5 * (ring[ptr] + ring[nextPtr]) * damping
    ring[ptr] = avg

    // 柔和起音包络（6ms）+ 模拟木质共鸣箱轻低通
    const attack = i < 260 ? i / 260 : 1
    lpState = lpState * 0.25 + avg * 0.75
    out[i] = lpState * attack * 0.85

    ptr = nextPtr
  }

  return buffer
}

export type BeatCallback = (beatIndex: number, isDownbeat: boolean) => void

/**
 * 高自然度物理拨弦民乐引擎（Karplus-Strong 真实弦振采样池 + 立体声木厅混响）
 */
export class FolkMusicEngine {
  private ctx: AudioContext | null = null
  private masterGain: GainNode | null = null
  private duckGain: GainNode | null = null
  private reverbNode: ConvolverNode | null = null
  private stringCache = new Map<number, AudioBuffer>()

  private songId: SongId = 'jasmine'
  private bpm = 72
  private volume = 0.78
  private muted = false

  private running = false
  private schedulerTimer: number | null = null
  private beatCallbacks = new Set<BeatCallback>()

  private nextBeatTime = 0
  private beatIndex = 0
  private nextMelodyTime = 0
  private melodyIndex = 0
  private scheduledTimers: number[] = []

  private ensureContext(): AudioContext {
    if (this.ctx) {
      if (this.ctx.state === 'suspended') {
        void this.ctx.resume()
      }
      return this.ctx
    }

    const ctx = new AudioContext()
    this.ctx = ctx

    const master = ctx.createGain()
    master.gain.value = this.muted ? 0 : this.volume
    master.connect(ctx.destination)
    this.masterGain = master

    // 木质琴箱温暖共振 EQ（320Hz 微微增厚，3.2kHz 之上柔顺滚降）
    const bodyEq = ctx.createBiquadFilter()
    bodyEq.type = 'peaking'
    bodyEq.frequency.value = 320
    bodyEq.Q.value = 1.0
    bodyEq.gain.value = 3.2

    const warmth = ctx.createBiquadFilter()
    warmth.type = 'lowpass'
    warmth.frequency.value = 3200
    warmth.Q.value = 0.55

    bodyEq.connect(warmth)
    warmth.connect(master)

    const duck = ctx.createGain()
    duck.gain.value = 1
    duck.connect(bodyEq)
    this.duckGain = duck

    // 柔和木厅立体声自然混响
    const reverb = ctx.createConvolver()
    const rate = ctx.sampleRate
    const length = Math.floor(rate * 2.0)
    const impulse = ctx.createBuffer(2, length, rate)
    for (let ch = 0; ch < 2; ch++) {
      const data = impulse.getChannelData(ch)
      let lp = 0
      for (let i = 0; i < length; i++) {
        const decay = Math.pow(1 - i / length, 3.0)
        lp = lp * 0.76 + (Math.random() * 2 - 1) * 0.24
        data[i] = lp * decay * 0.34
      }
    }
    reverb.buffer = impulse
    const reverbGain = ctx.createGain()
    reverbGain.gain.value = 0.42
    reverb.connect(reverbGain)
    reverbGain.connect(duck)
    this.reverbNode = reverb

    return ctx
  }

  private getStringBuffer(midi: number): AudioBuffer {
    const ctx = this.ensureContext()
    let buf = this.stringCache.get(midi)
    if (!buf) {
      buf = synthesizePluckedStringBuffer(ctx, midiToFreq(midi), 2.1)
      this.stringCache.set(midi, buf)
    }
    return buf
  }

  onBeat(cb: BeatCallback): () => void {
    this.beatCallbacks.add(cb)
    return () => this.beatCallbacks.delete(cb)
  }

  setVolume(v: number) {
    this.volume = Math.max(0, Math.min(1, v))
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setTargetAtTime(this.muted ? 0 : this.volume, this.ctx.currentTime, 0.06)
    }
  }

  setMuted(m: boolean) {
    this.muted = m
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setTargetAtTime(this.muted ? 0 : this.volume, this.ctx.currentTime, 0.06)
    }
  }

  setDucking(ducked: boolean) {
    if (!this.duckGain || !this.ctx) return
    this.duckGain.gain.setTargetAtTime(ducked ? 0.36 : 1.0, this.ctx.currentTime, 0.18)
  }

  start(songId: SongId, bpm: number) {
    this.stop()
    this.songId = songId
    this.bpm = bpm
    const ctx = this.ensureContext()
    this.running = true
    const startAt = ctx.currentTime + 0.1
    this.nextBeatTime = startAt
    this.nextMelodyTime = startAt
    this.beatIndex = 0
    this.melodyIndex = 0

    this.schedulerTimer = window.setInterval(() => this.schedule(), 25)
  }

  pause() {
    this.running = false
    if (this.schedulerTimer !== null) {
      clearInterval(this.schedulerTimer)
      this.schedulerTimer = null
    }
    this.clearBeatTimers()
  }

  resume() {
    if (this.running) return
    const ctx = this.ensureContext()
    this.running = true
    const now = ctx.currentTime + 0.08
    this.nextBeatTime = now
    this.nextMelodyTime = now
    this.schedulerTimer = window.setInterval(() => this.schedule(), 25)
  }

  stop() {
    this.pause()
    this.beatIndex = 0
    this.melodyIndex = 0
  }

  /**
   * 动作成功时的真实古筝五声刮奏琶音
   */
  playSuccessChime() {
    const ctx = this.ensureContext()
    if (!this.duckGain) return
    const notes = [60, 64, 67, 72, 76, 79]
    const now = ctx.currentTime + 0.02
    notes.forEach((midi, i) => {
      this.playPluck(midi, now + i * 0.055, 0.28, (i - 2.5) * 0.14)
    })
  }

  private schedule() {
    if (!this.running || !this.ctx) return
    const lookahead = 0.16
    const secPerBeat = 60 / this.bpm
    const score = SCORES[this.songId]

    // 1. 和声古筝琶音伴奏 + 视觉节拍驱动
    while (this.nextBeatTime < this.ctx.currentTime + lookahead) {
      const idx = this.beatIndex
      const isDownbeat = idx % 4 === 0
      const t = this.nextBeatTime

      if (isDownbeat) {
        const barIdx = Math.floor(idx / 4) % score.chords.length
        const chord = score.chords[barIdx]
        // 温暖分解和弦拨奏（类似古筝左手温和伴奏）
        chord.forEach((m, cIdx) => {
          this.playPluck(m, t + cIdx * 0.055, cIdx === 0 ? 0.2 : 0.14, -0.25 + cIdx * 0.16)
        })
      } else if (idx % 2 === 0) {
        // 第三拍补一个轻柔低音托底
        const barIdx = Math.floor(idx / 4) % score.chords.length
        const chord = score.chords[barIdx]
        this.playPluck(chord[1], t, 0.12, -0.15)
      }

      const delayMs = Math.max(0, (t - this.ctx.currentTime) * 1000)
      const timerId = window.setTimeout(() => {
        if (!this.running) return
        this.beatCallbacks.forEach((cb) => cb(idx, isDownbeat))
      }, delayMs)
      this.scheduledTimers.push(timerId)

      this.nextBeatTime += secPerBeat
      this.beatIndex += 1
    }

    // 2. 主旋律拨弦轨（带自然演奏强弱与微时差）
    while (this.nextMelodyTime < this.ctx.currentTime + lookahead) {
      const note = score.melody[this.melodyIndex % score.melody.length]
      const durSec = note.beats * secPerBeat
      if (note.midi > 0) {
        const humanize = (Math.random() - 0.5) * 0.015
        const vel = (note.vel ?? 0.9) * (0.94 + Math.random() * 0.12)
        this.playPluck(
          note.midi,
          Math.max(this.ctx.currentTime + 0.01, this.nextMelodyTime + humanize),
          0.34 * vel,
          0.12,
        )
      }
      this.nextMelodyTime += durSec
      this.melodyIndex = (this.melodyIndex + 1) % score.melody.length
    }
  }

  private playPluck(midi: number, time: number, gainValue: number, pan = 0) {
    if (!this.ctx || !this.duckGain) return
    const src = this.ctx.createBufferSource()
    src.buffer = this.getStringBuffer(midi)

    const gain = this.ctx.createGain()
    gain.gain.setValueAtTime(gainValue, time)

    if (typeof this.ctx.createStereoPanner === 'function') {
      const panner = this.ctx.createStereoPanner()
      panner.pan.setValueAtTime(pan, time)
      src.connect(gain)
      gain.connect(panner)
      panner.connect(this.duckGain)
      if (this.reverbNode) panner.connect(this.reverbNode)
    } else {
      src.connect(gain)
      gain.connect(this.duckGain)
      if (this.reverbNode) gain.connect(this.reverbNode)
    }

    src.start(time)
  }

  private clearBeatTimers() {
    this.scheduledTimers.forEach((id) => clearTimeout(id))
    this.scheduledTimers = []
  }

  dispose() {
    this.stop()
    this.stringCache.clear()
    if (this.ctx) {
      void this.ctx.close()
      this.ctx = null
    }
  }
}
