export interface SpeakOptions {
  audioKey?: string
  rate?: number
  pitch?: number
  onStart?: () => void
  onEnd?: () => void
}

let activeAudio: HTMLAudioElement | null = null
let rainAudioCtx: AudioContext | null = null
let rainGainNode: GainNode | null = null
let rainSourceNode: AudioBufferSourceNode | null = null

/** Soft synthesized Jiangnan rain ambience via Web Audio API (zero external audio files needed) */
export function setRainAmbience(enabled: boolean): void {
  if (typeof window === 'undefined') return
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
    if (!AudioCtx) return

    if (enabled) {
      if (!rainAudioCtx) {
        rainAudioCtx = new AudioCtx()
      }
      if (rainAudioCtx.state === 'suspended') {
        void rainAudioCtx.resume()
      }
      if (!rainSourceNode) {
        const bufferSize = rainAudioCtx.sampleRate * 3
        const buffer = rainAudioCtx.createBuffer(1, bufferSize, rainAudioCtx.sampleRate)
        const data = buffer.getChannelData(0)
        // Pink-ish filtered noise for gentle rain pattering
        let b0 = 0
        let b1 = 0
        let b2 = 0
        for (let i = 0; i < bufferSize; i++) {
          const white = Math.random() * 2 - 1
          b0 = 0.997 * b0 + white * 0.029
          b1 = 0.985 * b1 + white * 0.032
          b2 = 0.95 * b2 + white * 0.048
          data[i] = (b0 + b1 + b2 + white * 0.015) * 0.35
        }
        const source = rainAudioCtx.createBufferSource()
        source.buffer = buffer
        source.loop = true

        const filter = rainAudioCtx.createBiquadFilter()
        filter.type = 'bandpass'
        filter.frequency.value = 950
        filter.Q.value = 0.55

        const gain = rainAudioCtx.createGain()
        gain.gain.setValueAtTime(0.001, rainAudioCtx.currentTime)
        gain.gain.linearRampToValueAtTime(0.11, rainAudioCtx.currentTime + 1.0)

        source.connect(filter)
        filter.connect(gain)
        gain.connect(rainAudioCtx.destination)
        source.start()

        rainSourceNode = source
        rainGainNode = gain
      } else if (rainGainNode) {
        rainGainNode.gain.cancelScheduledValues(rainAudioCtx.currentTime)
        rainGainNode.gain.linearRampToValueAtTime(0.11, rainAudioCtx.currentTime + 0.8)
      }
    } else if (rainGainNode && rainAudioCtx) {
      rainGainNode.gain.cancelScheduledValues(rainAudioCtx.currentTime)
      rainGainNode.gain.linearRampToValueAtTime(0.0001, rainAudioCtx.currentTime + 0.6)
      window.setTimeout(() => {
        if (rainSourceNode) {
          try {
            rainSourceNode.stop()
          } catch {
            // ignore
          }
          rainSourceNode.disconnect()
          rainSourceNode = null
        }
      }, 650)
    }
  } catch {
    // Ignore autoplay restriction if user hasn't interacted yet
  }
}
let fallbackTimer: number | null = null
let audioCtx: AudioContext | null = null

function getAudioContext(): AudioContext | null {
  if (typeof window === 'undefined') return null
  if (!audioCtx) {
    const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (Ctx) audioCtx = new Ctx()
  }
  if (audioCtx && audioCtx.state === 'suspended') {
    void audioCtx.resume()
  }
  return audioCtx
}

/** Soft warm pentatonic wooden/guzheng-like chime for tactile feedback */
export function playWarmChime(kind: 'select' | 'success' | 'notify'): void {
  const ctx = getAudioContext()
  if (!ctx) return

  const notes =
    kind === 'select'
      ? [523.25, 659.25] // C5 -> E5 soft touch
      : kind === 'success'
        ? [523.25, 659.25, 783.99, 1046.5] // Warm major pentatonic celebration
        : [587.33, 783.99, 880.0] // D5 -> G5 -> A5 gentle doorbell

  const now = ctx.currentTime
  notes.forEach((freq, idx) => {
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'sine'
    osc.frequency.setValueAtTime(freq, now + idx * 0.095)

    gain.gain.setValueAtTime(0.0001, now + idx * 0.095)
    gain.gain.exponentialRampToValueAtTime(0.085, now + idx * 0.095 + 0.025)
    gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.095 + 0.55)

    osc.connect(gain)
    gain.connect(ctx.destination)
    osc.start(now + idx * 0.095)
    osc.stop(now + idx * 0.095 + 0.58)
  })
}

export function stopSpeaking(): void {
  if (activeAudio) {
    activeAudio.pause()
    activeAudio.currentTime = 0
    activeAudio = null
  }
  if (fallbackTimer !== null) {
    globalThis.clearTimeout(fallbackTimer)
    fallbackTimer = null
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    window.speechSynthesis.cancel()
  }
}

function pickBestChineseVoice(): SpeechSynthesisVoice | null {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) return null
  const voices = window.speechSynthesis.getVoices()
  const zhVoices = voices.filter((v) => v.lang.toLowerCase().startsWith('zh'))
  if (!zhVoices.length) return null

  const priority = ['natural', 'neural', 'xiaoxiao', 'yunxi', 'xiaoyi', 'google']
  for (const kw of priority) {
    const found = zhVoices.find((v) => v.name.toLowerCase().includes(kw))
    if (found) return found
  }
  return zhVoices.find((v) => v.lang.toLowerCase().startsWith('zh-cn')) ?? zhVoices[0]
}

function fallbackBrowserSpeak(text: string, options: SpeakOptions): void {
  const { rate = 0.88, pitch = 1.02, onStart, onEnd } = options
  if (typeof window === 'undefined') {
    onStart?.()
    onEnd?.()
    return
  }
  if (!('speechSynthesis' in window)) {
    onStart?.()
    fallbackTimer = globalThis.setTimeout(() => {
      fallbackTimer = null
      onEnd?.()
    }, Math.min(6000, Math.max(2200, text.length * 140))) as unknown as number
    return
  }

  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = 'zh-CN'
  utterance.rate = rate
  utterance.pitch = pitch
  const voice = pickBestChineseVoice()
  if (voice) utterance.voice = voice

  let finished = false
  const done = () => {
    if (finished) return
    finished = true
    if (fallbackTimer !== null) {
      globalThis.clearTimeout(fallbackTimer)
      fallbackTimer = null
    }
    onEnd?.()
  }

  utterance.onstart = () => onStart?.()
  utterance.onend = done
  utterance.onerror = done
  onStart?.()
  window.speechSynthesis.speak(utterance)
  fallbackTimer = globalThis.setTimeout(done, Math.min(12000, Math.max(3500, text.length * 220))) as unknown as number
}

/**
 * Plays pre-rendered Microsoft Neural Chinese audio clips when `audioKey` is provided,
 * giving each family member a warm, natural, distinct human voice, with seamless fallback
 * to Natural Web Speech Synthesis.
 */
export function speakChinese(text: string, options: SpeakOptions = {}): void {
  stopSpeaking()
  const { audioKey, onStart, onEnd } = options

  if (audioKey && typeof window !== 'undefined') {
    const audio = new Audio(`/audio/${audioKey}.mp3`)
    activeAudio = audio
    let finished = false
    const done = () => {
      if (finished) return
      finished = true
      if (activeAudio === audio) activeAudio = null
      onEnd?.()
    }
    audio.onplay = () => onStart?.()
    audio.onended = done
    audio.onerror = () => {
      if (activeAudio === audio) activeAudio = null
      fallbackBrowserSpeak(text, options)
    }
    onStart?.()
    audio.play().catch(() => {
      if (activeAudio === audio) activeAudio = null
      fallbackBrowserSpeak(text, options)
    })
    return
  }

  fallbackBrowserSpeak(text, options)
}
