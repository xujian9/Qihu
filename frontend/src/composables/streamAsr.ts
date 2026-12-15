import { onScopeDispose, ref } from 'vue'
import type { AsrEvents } from './voiceInput'
import captureUrl from './pcmCapture.worklet.js?url'

interface CaptureRun {
  socket: WebSocket
  stream?: MediaStream
  context?: AudioContext
  node?: AudioWorkletNode
  timer?: ReturnType<typeof setTimeout>
  flushTimer?: ReturnType<typeof setTimeout>
  permission?: PermissionStatus
  unwatchPermission?: () => void
}

export function supportsStreamAsr() {
  return typeof navigator.mediaDevices?.getUserMedia === 'function' && typeof AudioWorkletNode === 'function'
}

export function useStreamAsr(events: AsrEvents, endpoint: () => string) {
  const capturing = ref(false)
  const canStop = ref(false)
  const receivingAudio = ref(false)
  let current: CaptureRun | undefined

  function releaseAudio() {
    const run = current
    if (run?.node) { run.node.port.close(); run.node.disconnect() }
    run?.unwatchPermission?.()
    for (const track of run?.stream?.getTracks() || []) {
      track.onended = null
      track.stop()
    }
    if (run?.context) void run.context.close().catch(() => {})
    if (run) {
      run.node = undefined
      run.stream = undefined
      run.context = undefined
      run.permission = undefined
      run.unwatchPermission = undefined
    }
    capturing.value = canStop.value = false
    receivingAudio.value = false
  }
  function cancel() {
    if (!current) return
    releaseAudio()
    clearTimeout(current.timer)
    clearTimeout(current.flushTimer)
    current.socket.close()
    current = undefined
  }
  let roundId = 0
  function finishCapture(run: CaptureRun) {
    if (current !== run || !run.flushTimer) return
    clearTimeout(run.flushTimer)
    run.flushTimer = undefined
    releaseAudio()
    if (run.socket.readyState === WebSocket.OPEN) run.socket.send('end')
  }
  function stop() {
    const run = current
    if (!run?.node || !capturing.value || run.flushTimer) return
    canStop.value = false
    events.speechEnded(roundId, performance.now())
    run.flushTimer = setTimeout(() => finishCapture(run), 200)
    run.node.port.postMessage('finish')
  }

  async function watchMicrophonePermission(run: CaptureRun, revoke: () => void) {
    let permission: PermissionStatus | undefined
    try {
      permission = await navigator.permissions?.query({ name: 'microphone' as PermissionName })
    } catch {
      // Some browsers only expose permission failure through the audio track.
      return
    }
    if (!permission || current !== run || !run.stream) return
    const status = permission
    run.permission = status
    let previous = status.state
    const changed = () => {
      const state = status.state
      if (state === 'denied' || (previous === 'granted' && state !== 'granted')) revoke()
      previous = state
    }
    status.addEventListener('change', changed)
    run.unwatchPermission = () => status.removeEventListener('change', changed)
    changed()
  }

  function start(round: number) {
    if (current) return
    roundId = round
    const url = new URL(endpoint(), location.href)
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
    const socket = new WebSocket(url)
    const run: CaptureRun = { socket }
    current = run
    const fail = (code: string, message: string) => {
      if (current !== run) return
      cancel()
      events.error(round, message, code)
    }
    const revoke = () => fail('microphone-revoked', '麦克风权限已撤销。您可以重新允许后重试，或改用文字。')
    run.timer = setTimeout(() => fail('stream-timeout', '等待转写超时，请重试或改用文字。'), 32_000)
    socket.onclose = () => fail('stream-closed', '语音连接已中断。您可以重试或改用文字。')
    socket.onerror = () => fail('stream-offline', '暂时连不上语音服务，可以改用文字。')
    socket.onmessage = async (event) => {
      if (current !== run || typeof event.data !== 'string') return
      try {
        const message = JSON.parse(event.data)
        if (message.type === 'ready') {
          if (run.context) return
          const context = new AudioContext({ sampleRate: 16000 })
          run.context = context
          if (context.sampleRate !== 16000) throw new Error('录音设备采样率不匹配')
          await context.audioWorklet.addModule(captureUrl)
          if (current !== run) return
          const stream = await navigator.mediaDevices.getUserMedia({ audio: {
            channelCount: 1, echoCancellation: true, noiseSuppression: false, autoGainControl: false,
          }, video: false })
          if (current !== run) { stream.getTracks().forEach((track) => track.stop()); return }
          run.stream = stream
          const source = context.createMediaStreamSource(stream)
          const node = new AudioWorkletNode(context, 'qihu-pcm')
          run.node = node
          let lastAudible = -Infinity
          node.port.onmessage = ({ data }) => {
            if (current !== run) return
            if (data === 'finished') return finishCapture(run)
            if (!(data instanceof ArrayBuffer)) return
            const now = performance.now()
            const pcm = new Int16Array(data)
            let energy = 0
            for (const sample of pcm) energy += sample * sample
            if (energy > pcm.length * 220 ** 2) lastAudible = now
            receivingAudio.value = now - lastAudible < 350
            if (socket.bufferedAmount > 64000) fail('stream-backpressure', '语音连接跟不上，请重试。')
            else if (socket.readyState === WebSocket.OPEN) socket.send(data)
          }
          for (const track of stream.getAudioTracks()) {
            track.onended = () => {
              if (run.permission?.state === 'denied') revoke()
              else fail('mic-ended', '麦克风收音已中断。请检查连接或权限，确认后再试。')
            }
          }
          void watchMicrophonePermission(run, revoke)
          await context.resume()
          if (current !== run) return
          source.connect(node)
          node.connect(context.destination)
          capturing.value = canStop.value = true
        } else if (message.type === 'partial') events.partialTranscript(round, String(message.text || ''))
        else if (message.type === 'final') {
          cancel()
          const dialect = message.needs_confirmation && typeof message.normalized === 'string'
            ? { normalized: message.normalized, normalizer: String(message.normalizer || ''),
                safetyNotice: typeof message.safety_notice === 'string' ? message.safety_notice : undefined,
                safetyLevel: typeof message.safety_level === 'string' ? message.safety_level : undefined,
                needsClarification: message.needs_clarification === true,
                capture: message.capture }
            : undefined
          events.finalTranscript(round, String(message.text || ''), dialect,
            typeof message.photo_receipt === 'string' ? message.photo_receipt : undefined)
        }
      } catch (reason) {
        const denied = reason instanceof DOMException && reason.name === 'NotAllowedError'
        const device = reason instanceof DOMException && ['NotFoundError', 'NotReadableError', 'AbortError'].includes(reason.name)
        if (denied) fail('microphone-denied', '未获麦克风权限，可以改用文字。')
        else if (device) fail('microphone-unavailable', '麦克风没连上或正在被占用。连接好后可再次点开始。')
        else fail('stream-failed', '语音服务暂不可用，可以改用文字。')
      }
    }
  }
  onScopeDispose(cancel)
  return { get supported() { return supportsStreamAsr() },
    capturing, receivingAudio, canStop, start, stop, cancel }
}
