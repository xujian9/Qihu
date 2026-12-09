import { effectScope } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useVoiceInput } from './voiceInput'

class Recognition {
  static current: Recognition
  onstart?: () => void
  onspeechend?: () => void
  onresult?: (event: { results: { 0: { transcript: string }; isFinal: boolean }[] }) => void
  onend?: () => void
  stop = vi.fn()
  abort = vi.fn()

  constructor() {
    Recognition.current = this
  }

  start() {
    this.onstart?.()
  }

  result(entries: [string, boolean][]) {
    this.onresult?.({ results: entries.map(([transcript, isFinal]) => ({ 0: { transcript }, isFinal })) })
  }
}

afterEach(() => vi.unstubAllGlobals())

describe('浏览器转写事件', () => {
  it('临时结果可修订，重复最终结果不会覆盖已确认片段或再次提交', () => {
    vi.stubGlobal('window', { isSecureContext: true, SpeechRecognition: Recognition })
    vi.stubGlobal('navigator', {})
    const scope = effectScope()
    const events = { partialTranscript: vi.fn(), finalTranscript: vi.fn(), error: vi.fn(), speechEnded: vi.fn() }
    const asr = scope.run(() => useVoiceInput(vi.fn(), events))!
    try {
      asr.start(11)
      const engine = Recognition.current
      const end = engine.onend
      engine.result([['我想', false]])
      engine.result([['我想', false]])
      engine.result([['我想', true], ['去', false]])
      engine.result([['我想', true]])
      engine.result([['我想', true], ['听京剧', true]])
      engine.onspeechend?.()
      end?.()
      end?.()
      expect(events.partialTranscript.mock.calls).toEqual([
        [11, '我想'], [11, '我想 去'], [11, '我想'], [11, '我想 听京剧'],
      ])
      expect(events.finalTranscript.mock.calls).toEqual([[11, '我想 听京剧']])
      expect(engine.stop).toHaveBeenCalledTimes(1)
      expect(asr.capturing.value).toBe(false)
    } finally {
      scope.stop()
    }
  })
})
