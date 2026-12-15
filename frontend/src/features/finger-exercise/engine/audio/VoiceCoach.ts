/**
 * 柔和适老化语音陪伴播报器
 * - 优先挑选微软/Edge/Chrome 内置神经自然人声（Xiaoxiao Online Natural / Xiaoyi Natural 等）
 * - 自然语速 0.94（避免过慢拉伸导致机械失真）
 * - 播报期间自动触发背景音乐闪避（Audio Ducking）
 */
export class VoiceCoach {
  private enabled = true
  private onDuckChange?: (ducked: boolean) => void
  private preferredVoice: SpeechSynthesisVoice | null = null

  constructor(onDuckChange?: (ducked: boolean) => void) {
    this.onDuckChange = onDuckChange
    this.loadVoices()
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.addEventListener('voiceschanged', () => this.loadVoices())
    }
  }

  setEnabled(enabled: boolean) {
    this.enabled = enabled
    if (!enabled) this.stop()
  }

  private loadVoices() {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return
    const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith('zh'))
    if (voices.length === 0) return

    // 按自然度打分：神经在线女声 > 微软 Xiaoxiao/Xiaoyi > 苹果 Tingting > 其他中文
    const score = (v: SpeechSynthesisVoice) => {
      const name = v.name.toLowerCase()
      let s = 0
      if (name.includes('natural') || name.includes('online')) s += 50
      if (name.includes('xiaoxiao') || name.includes('xiaoyi')) s += 40
      if (name.includes('tingting') || name.includes('meijia')) s += 28
      if (name.includes('yaoyao') || name.includes('yunxi')) s += 16
      if (name.includes('huihui') || name.includes('kangkang')) s -= 20 // 避开早期机械拼接音色
      if (v.lang.toLowerCase() === 'zh-cn') s += 8
      return s
    }

    this.preferredVoice = [...voices].sort((a, b) => score(b) - score(a))[0] ?? null
  }

  speak(text: string, interrupt = true) {
    if (!this.enabled || typeof window === 'undefined' || !('speechSynthesis' in window)) return
    const synth = window.speechSynthesis
    if (interrupt) synth.cancel()

    const utter = new SpeechSynthesisUtterance(text)
    utter.lang = 'zh-CN'
    utter.rate = 0.94
    utter.pitch = 1.0
    utter.volume = 0.92
    if (this.preferredVoice) {
      utter.voice = this.preferredVoice
    }

    utter.onstart = () => this.onDuckChange?.(true)
    utter.onend = () => this.onDuckChange?.(false)
    utter.onerror = () => this.onDuckChange?.(false)

    synth.speak(utter)
  }

  stop() {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }
    this.onDuckChange?.(false)
  }
}
