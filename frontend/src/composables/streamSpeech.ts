import { onScopeDispose, ref } from 'vue'
import { elderPath } from '../api/care'
import type { Account } from '../types'
import type { PlaybackEvents, SpeechOptions } from './speech'

interface AudioFrame { type: 'audio'; seq: number; wav: string; engine?: string; voice_profile?: string }

export function useStreamSpeech() {
  let controller: AbortController | undefined
  let player: HTMLAudioElement | undefined
  let release: (() => void) | undefined
  const lastEngine = ref('')
  const paused = ref(false)

  function stop() {
    controller?.abort()
    controller = undefined
    paused.value = false
    player?.pause()
    release?.()
  }

  function pause() {
    if (player && !player.paused) {
      player.pause()
      paused.value = true
    }
  }

  function resume() {
    if (player && player.paused) {
      paused.value = false
      void player.play().catch(() => {})
    }
  }

  function playFrame(message: AudioFrame, events: PlaybackEvents, signal: AbortSignal, slow = false) {
    const bytes = Uint8Array.from(atob(message.wav), (char) => char.charCodeAt(0))
    const url = URL.createObjectURL(new Blob([bytes], { type: 'audio/wav' }))
    const audio = new Audio(url)
    audio.playbackRate = slow ? 0.85 : 1.0
    if ('preservesPitch' in audio) (audio as HTMLAudioElement & { preservesPitch?: boolean }).preservesPitch = true
    player = audio
    return new Promise<void>((resolve, reject) => {
      let settled = false
      const done = (error?: Error) => {
        if (settled) return
        settled = true
        audio.onplaying = audio.onended = audio.onerror = null
        audio.pause()
        audio.removeAttribute('src')
        URL.revokeObjectURL(url)
        if (player === audio) { player = undefined; release = undefined }
        if (error) reject(error)
        else resolve()
      }
      release = () => done(new DOMException('已停止', 'AbortError'))
      audio.onplaying = () => { paused.value = false; if (!signal.aborted) events.onStart() }
      audio.onended = () => { paused.value = false; done() }
      audio.onerror = () => done(new Error('本段朗读不可用'))
      void audio.play().catch(done)
    })
  }

  async function play(account: Account, text: string, events: PlaybackEvents, options: SpeechOptions, fallback: () => void) {
    stop()
    const current = new AbortController()
    controller = current
    let started = false
    let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
    try {
      const root = import.meta.env.VITE_API_BASE_URL || '/api/v1'
      const payload: Record<string, unknown> = { text, language: options.language, slow: options.slow }
      if (options.voiceProfile) payload.voice_profile = options.voiceProfile
      const response = await fetch(root + elderPath(account) + '/companion-media/speech-stream', {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload), signal: current.signal,
      })
      if (!response.ok || !response.body) throw new Error('服务端朗读不可用')
      reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let next = 0
      while (!current.signal.aborted) {
        const chunk = await reader.read()
        if (chunk.done) throw new Error('朗读连接已中断')
        buffer += decoder.decode(chunk.value, { stream: true })
        if (buffer.length > 4_100_000) throw new Error('音频分段过大')
        let boundary = buffer.indexOf('\n')
        while (boundary >= 0) {
          current.signal.throwIfAborted()
          const message = JSON.parse(buffer.slice(0, boundary))
          buffer = buffer.slice(boundary + 1)
          if (message.type === 'end' && next) { events.onEnd(); return }
          if (message.type !== 'audio') throw new Error('服务端朗读不可用')
          if (message.seq !== next++) throw new Error('音频分段顺序异常')
          if (typeof message.engine === 'string') lastEngine.value = message.engine
          await playFrame(message, { ...events, onStart() { started = true; events.onStart() } }, current.signal, Boolean(options.slow))
          boundary = buffer.indexOf('\n')
        }
      }
    } catch (reason) {
      if (!current.signal.aborted) {
        if (reason instanceof DOMException && reason.name === 'NotAllowedError') {
          events.onError('浏览器阻止了自动播放。请点“听这条回复”手动播放。', 'autoplay-blocked')
        } else if (!started) fallback()
        else events.onError('朗读中断，您可以阅读屏幕上的回复。', 'stream-interrupted')
      }
    } finally {
      if (reader) void reader.cancel().catch(() => {})
      if (controller === current) controller = undefined
    }
  }

  onScopeDispose(stop)
  return { play, stop, pause, resume, paused, lastEngine }
}
