import { onScopeDispose, ref } from 'vue'
import type { PlaybackEvents } from './speech'
import { useVoiceInput, type AsrEvents, type AsrProvider, type DialectTranscript } from './voiceInput'

export type VoiceState = 'IDLE' | 'LISTENING' | 'TRANSCRIBING' | 'CONFIRMING' | 'THINKING' | 'SPEAKING' | 'INTERRUPTED' | 'ERROR'
export function mustEditTranscript(detail: DialectTranscript | undefined, text: string) {
  return Boolean(detail?.needsClarification && detail.safetyLevel !== 'needs_clinician' && text.trim() === detail.normalized.trim())
}
type VoiceMetrics = {
  captureToFinalMs?: number
  speechEndToFinalMs?: number
  finalToReplyMs?: number
  replyToPlaybackStartMs?: number
  roundMs?: number
  interruptToCancelCommandMs?: number
}
type Capture = AsrProvider & { capturing: Readonly<{ value: boolean }>; canStop: Readonly<{ value: boolean }> }
type VoiceReply = { text: string; key: string; deliveredInVideo?: boolean }
interface Options {
  request(text: string, signal: AbortSignal, original?: string): Promise<VoiceReply>
  confirmAll?: boolean
  play(reply: VoiceReply, events: PlaybackEvents): void
  stopPlayback(): void
  keepDraft(text: string, original?: string, requiresEdit?: boolean): void
  errorMessage(reason: unknown): string
  report?(event: 'completed' | 'cancelled' | 'error', values: VoiceMetrics, errorCode?: string, transcript?: string,
    capture?: DialectTranscript['capture']): void
  language?(): string
  playbackStartTimeoutMs?: number
}

export function useRealtimeVoice(
  options: Options,
  createAsr: (events: AsrEvents) => Capture = (events) => useVoiceInput(() => {}, events, options.language),
) {
  const active = ref(false)
  const state = ref<VoiceState>('IDLE')
  const partial = ref('')
  const final = ref('')
  const dialect = ref<DialectTranscript>()
  const review = ref('')
  const error = ref('')
  const errorCode = ref('')
  const online = ref(typeof navigator === 'undefined' || navigator.onLine !== false)
  const metrics = ref<VoiceMetrics>({})
  const playbackStarted = ref(false)
  let round = 0
  let request: AbortController | undefined
  let timeout: ReturnType<typeof setTimeout> | undefined
  let started = 0
  let speechEndedAt: number | undefined
  let reported = false

  function report(event: 'completed' | 'cancelled' | 'error', code?: string) {
    if (reported) return
    reported = true
    if (dialect.value?.capture) options.report?.(event, { ...metrics.value }, code, final.value || undefined, dialect.value.capture)
    else options.report?.(event, { ...metrics.value }, code, final.value || undefined)
  }

  const elapsed = (from: number) => Math.max(0, Math.round(performance.now() - from))
  const measuring = () => state.value === 'LISTENING' || state.value === 'TRANSCRIBING'
  const current = (id: number) => active.value && round === id

  function release() {
    round++
    clearTimeout(timeout)
    request?.abort()
    request = undefined
    asr.cancel()
    playbackStarted.value = false
    options.stopPlayback()
  }

  function fail(message: string, code: string, keep = true) {
    if (keep) keepPendingDraft()
    release()
    partial.value = ''
    error.value = message
    errorCode.value = code
    metrics.value.roundMs = elapsed(started)
    state.value = 'ERROR'
    report('error', code)
  }

  function stop(preservePending = false) {
    if (preservePending) keepPendingDraft()
    if (active.value && !reported) { metrics.value.roundMs = elapsed(started); report('cancelled') }
    active.value = false
    release()
    state.value = 'IDLE'
    errorCode.value = error.value = partial.value = final.value = ''
    dialect.value = undefined
    review.value = ''
  }

  function keepPendingDraft() {
    if (review.value && (state.value === 'CONFIRMING' || state.value === 'THINKING')) {
      if (mustEditTranscript(dialect.value, review.value)) options.keepDraft(review.value, final.value, true)
      else options.keepDraft(review.value, final.value)
      return
    }
    const draft = state.value === 'THINKING' ? final.value : partial.value
    if (draft) options.keepDraft(draft)
  }

  function interrupt() {
    if (state.value !== 'SPEAKING') return
    const pressed = performance.now()
    release()
    metrics.value.interruptToCancelCommandMs = elapsed(pressed)
    metrics.value.roundMs = elapsed(started)
    state.value = 'INTERRUPTED'
    report('cancelled')
  }

  const asr = createAsr({
    partialTranscript(id, text) { if (current(id) && measuring()) partial.value = text },
    finalTranscript(id, text, detail) { if (current(id)) receiveFinal(text.trim(), detail) },
    error(id, message, code) { if (current(id) && measuring()) fail(message, code) },
    speechEnded(id, at) {
      if (!current(id) || !measuring()) return
      speechEndedAt ??= at
      state.value = 'TRANSCRIBING'
    },
  })

  function receiveFinal(text: string, detail?: DialectTranscript) {
    if (!active.value || !measuring()) return
    if (!text) {
      dialect.value = detail
      const quality = detail?.capture?.quality
      return fail(quality === 'quiet' ? '没听到足够清楚的声音，请检查麦克风再试。' :
        quality === 'short' ? '录到的声音太短了。说完这一句后再点「说完了」。' :
        '本次没有转成文字，可以再说一次或改用打字。', 'empty-transcript')
    }
    if (text.length > 300) {
      options.keepDraft(text.slice(0, 300))
      return fail('这句话有点长。已保留前 300 字，请检查后再发送。', 'transcript-too-long', false)
    }
    final.value = text
    metrics.value.captureToFinalMs = elapsed(started)
    partial.value = ''
    if (speechEndedAt !== undefined) metrics.value.speechEndToFinalMs = elapsed(speechEndedAt)
    asr.cancel()
    if (detail || options.confirmAll) {
      dialect.value = detail
      review.value = detail?.normalized ?? text
      state.value = 'CONFIRMING'
      return
    }
    void sendFinal(text)
  }

  function confirm() {
    const text = review.value.trim()
    if (state.value === 'CONFIRMING' && text && text.length <= 300 && !mustEditTranscript(dialect.value, text)) {
      void sendFinal(text, final.value)
    }
  }

  async function sendFinal(text: string, original?: string) {
    const id = round
    const finished = performance.now()
    state.value = 'THINKING'
    const controller = new AbortController()
    request = controller
    timeout = setTimeout(() => {
      if (current(id) && state.value === 'THINKING') fail('等回复的时间有点长。文字已保留，您可以打字重试。', 'reply-timeout')
    }, 30_000)
    try {
      const reply = await (original ? options.request(text, controller.signal, original) : options.request(text, controller.signal))
      if (!current(id) || controller.signal.aborted) return
      const replied = performance.now()
      metrics.value.finalToReplyMs = elapsed(finished)
      clearTimeout(timeout)
      request = undefined
      if (reply.deliveredInVideo) {
        metrics.value.roundMs = elapsed(started)
        state.value = 'IDLE'
        report('completed')
        return
      }
      if (!reply.text) {
        fail('回复已显示。您可以阅读文字，或继续说话。', 'reply-not-readable', false)
        return
      }
      state.value = 'SPEAKING'
      timeout = setTimeout(() => {
        if (current(id)) fail('朗读等待时间太长。您可以阅读文字或再试一次。', 'playback-start-timeout')
      }, options.playbackStartTimeoutMs ?? 10_000)
      options.play(reply, {
        onStart() {
          if (!current(id) || state.value !== 'SPEAKING' || playbackStarted.value) return
          playbackStarted.value = true
          metrics.value.replyToPlaybackStartMs = elapsed(replied)
          clearTimeout(timeout)
          timeout = setTimeout(() => {
            if (current(id)) fail('已停止超时的朗读。回复还在屏幕上。', 'playback-timeout')
          }, 120_000)
        },
        onEnd() {
          if (!current(id) || state.value !== 'SPEAKING') return
          clearTimeout(timeout)
          playbackStarted.value = false
          metrics.value.roundMs = elapsed(started)
          state.value = 'IDLE'
          report('completed')
        },
        onError(message, code) { if (current(id) && state.value === 'SPEAKING') fail(message, code) },
      })
    } catch (reason) {
      if (current(id) && !controller.signal.aborted) fail(options.errorMessage(reason), 'reply-failed')
    }
  }

  function start() {
    if (!asr.supported || measuring() || state.value === 'THINKING' || state.value === 'CONFIRMING') return
    if (state.value === 'SPEAKING') interrupt()
    else options.stopPlayback()
    reported = false
    active.value = true
    metrics.value = {}
    started = performance.now()
    speechEndedAt = undefined
    dialect.value = undefined
    review.value = ''
    partial.value = final.value = error.value = errorCode.value = ''
    if (!online.value || (typeof navigator !== 'undefined' && navigator.onLine === false)) {
      return fail('网络已断开，请恢复连接后再试，也可以切回文字。', 'offline')
    }
    round++
    state.value = 'LISTENING'
    asr.start(round)
  }

  function networkLost() {
    online.value = false
    if (active.value) fail('网络已断开。您可以先编辑文字，恢复连接后再发送。', 'offline')
  }

  function networkRestored() {
    online.value = true
    if (active.value && errorCode.value === 'offline') {
      error.value = '网络已恢复。您可以继续说话，或切回文字检查草稿。'
    }
  }

  onScopeDispose(() => stop())
  return { active, state, partial, final, dialect, review, confirm, error, errorCode, metrics, online, get supported() { return asr.supported },
    capturing: asr.capturing, canStop: asr.canStop, playbackStarted, start, stop, stopListening: asr.stop,
    interrupt, networkLost, networkRestored }
}
