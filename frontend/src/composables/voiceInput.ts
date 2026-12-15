import { computed, onScopeDispose, ref } from 'vue'

interface RecognitionResult {
  readonly isFinal: boolean
  readonly 0: { transcript: string }
}

interface Recognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  onstart: (() => void) | null
  onaudiostart: (() => void) | null
  onaudioend: (() => void) | null
  onsoundstart: (() => void) | null
  onspeechstart: (() => void) | null
  onspeechend: (() => void) | null
  onnomatch: (() => void) | null
  onresult: ((event: { results: ArrayLike<RecognitionResult> }) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start(): void
  stop(): void
  abort(): void
}

const failures = {
  'not-allowed': '麦克风没有获得允许。可以检查浏览器权限，或直接打字。',
  'service-not-allowed': '浏览器的语音识别服务不可用。请用键盘输入。',
  'audio-capture': '浏览器无法采集麦克风声音。请检查设备或切换麦克风。',
  'network': '语音识别暂时连不上。可以重试，或直接打字。',
  'no-input': '没有检测到麦克风声音。请检查是否静音或选错设备。',
  'no-result': '本次没有转成文字。可以再说一次，或直接打字。',
  'language-not-supported': '当前浏览器无法识别普通话。请用键盘输入。',
  'aborted': '语音输入已中断。可以重试，或直接打字。',
}

type Failure = keyof typeof failures

export interface AsrEvents {
  partialTranscript(round: number, text: string): void
  finalTranscript(round: number, text: string, dialect?: DialectTranscript, photoReceipt?: string): void
  error(round: number, message: string, code: string): void
  speechEnded(round: number, at: number): void
}

export type DialectTranscript = { normalized: string; normalizer: string; safetyNotice?: string; needsClarification?: boolean;
  safetyLevel?: string;
  capture?: { duration_ms: number; peak: number; rms: number; clipped_fraction: number; quality: string } }

export interface AsrProvider {
  readonly supported: boolean
  start(round: number): void
  stop(): void
  cancel(): void
}

function signal() {
  return { audio: false, sound: false, speech: false, result: false }
}

export function useVoiceInput(onTranscript: (text: string) => void, realtime?: AsrEvents, language = () => 'zh-CN') {
  const browser = window as Window & {
    SpeechRecognition?: new () => Recognition
    webkitSpeechRecognition?: new () => Recognition
  }
  const Engine = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
  const supported = Boolean(window.isSecureContext && Engine)
  const state = ref<'idle' | 'requesting' | 'recording' | 'processing'>('idle')
  const busy = computed(() => state.value !== 'idle')
  const notice = ref('')
  const outcome = ref('尚未录音')
  const code = ref(!window.isSecureContext ? 'insecure-context' : !Engine ? 'unsupported' : '')
  const events = ref(signal())
  const permission = ref<PermissionState | 'unknown'>('unknown')
  const capturing = ref(false)
  let active: Recognition | undefined
  let activeRound = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  let permissionCheck = 0
  let permissionStatus: PermissionStatus | undefined

  function permissionChanged() {
    if (!permissionStatus) return
    const previous = permission.value
    permission.value = permissionStatus.state
    if (active && (permission.value === 'denied' || (previous === 'granted' && permission.value !== 'granted'))) fail('not-allowed')
  }

  function releasePermission() {
    permissionCheck++
    permissionStatus?.removeEventListener('change', permissionChanged)
    permissionStatus = undefined
  }

  async function checkPermission() {
    const check = ++permissionCheck
    let status: PermissionStatus | undefined
    try {
      status = await navigator.permissions?.query({ name: 'microphone' as PermissionName })
    } catch { /* this browser cannot query microphone permission */ }
    if (check !== permissionCheck) return
    if (active && status) {
      permissionStatus?.removeEventListener('change', permissionChanged)
      permissionStatus = status
      status.addEventListener('change', permissionChanged)
      permissionChanged()
    } else permission.value = status?.state ?? 'unknown'
  }

  function finish(message = '', abort = false, diagnostic = '', result = '已结束') {
    const recognition = active
    active = undefined
    releasePermission()
    capturing.value = false
    clearTimeout(timer)
    state.value = 'idle'
    notice.value = message
    code.value = diagnostic
    outcome.value = result
    if (recognition) {
      recognition.onstart = recognition.onaudiostart = recognition.onaudioend = recognition.onsoundstart
        = recognition.onspeechstart = recognition.onspeechend
        = recognition.onnomatch = recognition.onresult = recognition.onerror = recognition.onend = null
      if (abort) {
        try { recognition.abort() } catch { /* browser session has already ended */ }
      }
    }
  }

  function fail(reason: Failure, diagnostic: string = reason, abort = true) {
    reportError(failures[reason], diagnostic, abort)
  }

  function reportError(message: string, diagnostic: string, abort = true) {
    const round = activeRound
    finish(message, abort, diagnostic, '识别失败')
    realtime?.error(round, message, diagnostic)
  }

  function noTranscript(diagnostic: string, abort = false) {
    const { audio, sound, speech, result } = events.value
    fail(diagnostic !== 'nomatch' && !sound && !speech && !result && (audio || diagnostic === 'no-speech')
      ? 'no-input' : 'no-result', diagnostic, abort)
  }

  function stop() {
    if (!active || state.value !== 'recording') return
    clearTimeout(timer)
    state.value = 'processing'
    outcome.value = '正在转写'
    notice.value = '正在转成文字，请稍等。'
    realtime?.speechEnded(activeRound, performance.now())
    timer = setTimeout(() => reportError('转写等待时间太长。可以重试，或直接打字。', 'result-timeout'), 12_000)
    try { active.stop() } catch { reportError('无法完成转写。请用键盘输入。', 'stop-failed') }
  }

  function start(round = 0) {
    if (!Engine || !supported || active) return
    events.value = signal()
    code.value = ''
    let recognition: Recognition | undefined
    activeRound = round
    try {
      recognition = new Engine()
      active = recognition
      state.value = 'requesting'
      outcome.value = '正在打开麦克风'
      notice.value = '正在打开麦克风。如有提示，请选择允许。'
      recognition.lang = language()
      recognition.continuous = !realtime
      recognition.interimResults = Boolean(realtime)
      const confirmed = new Map<number, string>()
      let displayed = ''
      let noMatch = false
      recognition.onstart = () => {
        if (active !== recognition || state.value !== 'requesting') return
        clearTimeout(timer)
        state.value = 'recording'
        outcome.value = '正在录音'
        notice.value = realtime ? '正在录音，说完后会自动转写。' : '正在录音。说完后点“停止并转写”。'
        timer = setTimeout(stop, 30_000)
      }
      recognition.onaudiostart = () => {
        if (active !== recognition) return
        events.value.audio = true
        capturing.value = true
      }
      recognition.onaudioend = () => {
        if (active !== recognition) return
        capturing.value = false
        if (!realtime) return
        realtime.speechEnded(round, performance.now())
        // The capture may stop before a remote speech-end event arrives.
        if (state.value === 'recording' || state.value === 'requesting') {
          clearTimeout(timer)
          state.value = 'processing'
          timer = setTimeout(() => reportError('转写等待时间太长。可以重试，或直接打字。', 'result-timeout'), 12_000)
        }
      }
      recognition.onsoundstart = () => { if (active === recognition) events.value.sound = true }
      recognition.onspeechstart = () => { if (active === recognition) events.value.speech = true }
      recognition.onspeechend = () => {
        if (active !== recognition || !realtime) return
        if (state.value === 'recording') stop()
        else realtime.speechEnded(round, performance.now())
      }
      recognition.onnomatch = () => { if (active === recognition) noMatch = true }
      recognition.onresult = ({ results }) => {
        if (active !== recognition) return
        events.value.result = true
        const interim: string[] = []
        Array.from(results).forEach((result, index) => {
          const text = result[0]?.transcript.trim()
          if (!text || confirmed.has(index)) return
          if (result.isFinal) confirmed.set(index, text)
          else interim.push(text)
        })
        const text = [...confirmed.values(), ...interim].join(' ')
        if (text !== displayed) {
          displayed = text
          realtime?.partialTranscript(round, text)
        }
      }
      recognition.onerror = ({ error }) => {
        if (active !== recognition) return
        if (error === 'no-speech') noTranscript(error, true)
        else {
          const known = Object.hasOwn(failures, error)
          fail(known ? error as Failure : 'service-not-allowed', known ? error : 'unknown-error')
        }
        if (error === 'not-allowed' || error === 'service-not-allowed') void checkPermission()
      }
      recognition.onend = () => {
        if (active !== recognition) return
        const final = [...confirmed.values()].join(' ')
        if (!/[\p{L}\p{N}]/u.test(final)) {
          noTranscript(noMatch ? 'nomatch' : events.value.result ? 'empty-result' : 'no-final-result')
          return
        }
        finish('', false, '', realtime ? '转写完成' : '转写完成，等待确认')
        if (realtime) realtime.finalTranscript(round, final)
        else onTranscript(final)
      }
      timer = setTimeout(() => reportError('麦克风没有打开。可以重试，或直接打字。', 'start-timeout'), 20_000)
      void checkPermission()
      recognition.start()
    } catch (error) {
      const denied = error instanceof DOMException && (error.name === 'NotAllowedError' || error.name === 'SecurityError')
      fail(denied ? 'not-allowed' : 'service-not-allowed', denied ? 'not-allowed' : 'start-failed')
    }
  }

  const cancel = (message = '') => {
    if (active) finish(message, true, 'cancelled', '已取消')
    else notice.value = message
  }
  onScopeDispose(() => cancel())
  const canStop = computed(() => state.value === 'recording')
  return { supported, state, busy, capturing, canStop, notice, outcome, code, events, permission, checkPermission, start, stop, cancel }
}
