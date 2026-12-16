import { onBeforeUnmount, onMounted, ref } from 'vue'
import type { Preferences } from '../types'

export interface PlaybackEvents {
  onStart(): void
  onEnd(): void
  onError(message: string, code: string): void
}

export interface SpeechOptions { language?: string; slow?: boolean; voiceProfile?: 'qihu_family' | 'warm_female' | 'calm_male' }

export function useSpeech() {
  const reading = ref<string | null>(null)
  const paused = ref(false)
  const speechError = ref('')
  let active: SpeechSynthesisUtterance | null = null
  function stop() {
    active = null
    reading.value = null
    paused.value = false
    try { window.speechSynthesis?.cancel() } catch { /* Native playback may already be unavailable. */ }
  }
  function speak(text: string, id: string, preference: Preferences['voice'], events?: PlaybackEvents, options?: SpeechOptions) {
    speechError.value = ''
    const fail = (message: string, code: string) => {
      speechError.value = message
      events?.onError(message, code)
    }
    if (!window.speechSynthesis || typeof window.SpeechSynthesisUtterance !== 'function') {
      fail('当前浏览器无法播放。您仍可阅读屏幕文字。', 'playback-unsupported')
      return
    }
    const player = window.speechSynthesis
    if (reading.value === id) {
      if (paused.value) player.resume()
      else player.pause()
      paused.value = !paused.value
      return
    }
    stop()
    let voice: SpeechSynthesisUtterance
    let voices: SpeechSynthesisVoice[]
    const language = options?.language || 'zh-CN'
    try {
      voice = new SpeechSynthesisUtterance(text)
      const installed = player.getVoices().filter((item) => item.localService)
      voices = installed.filter((item) => item.lang.toLowerCase() === language.toLowerCase())
      if (!voices.length && language === 'zh-CN') voices = installed.filter((item) => item.lang.toLowerCase().startsWith('zh'))
    } catch {
      fail('这条回复暂时无法朗读，您仍可阅读文字。', 'playback-failed')
      return
    }
    if (!voices.length) {
      fail('当前设备没有可用的所选语言声音。您仍可阅读文字。', 'local-voice-unavailable')
      return
    }
    voice.lang = language
    const selected = voices.find((item) => (preference === '温和女声' ? /female|huihui|xiaoxiao/i : /\bmale\b|kangkang|yunxi/i).test(item.name))
    voice.voice = selected || voices[0]
    voice.rate = options?.slow ? .75 : preference === '温和女声' ? .9 : .83
    voice.pitch = preference === '温和女声' ? 1 : .9
    voice.onstart = () => { if (active === voice) events?.onStart() }
    voice.onend = () => {
      if (active !== voice) return
      active = null
      reading.value = null
      paused.value = false
      events?.onEnd()
    }
    voice.onerror = ({ error }) => {
      if (active !== voice) return
      active = null
      reading.value = null
      paused.value = false
      fail('这条回复暂时无法朗读，您仍可阅读文字。', error || 'playback-failed')
    }
    active = voice
    reading.value = id
    try { player.speak(voice) } catch {
      stop()
      fail('这条回复暂时无法朗读，您仍可阅读文字。', 'playback-failed')
    }
  }
  onMounted(() => { window.speechSynthesis?.getVoices() })
  onBeforeUnmount(stop)
  return { reading, paused, speechError, speak, stop }
}
