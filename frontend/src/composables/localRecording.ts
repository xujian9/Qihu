import { onBeforeUnmount, ref } from 'vue'

export function useLocalRecording() {
  const state = ref<'idle' | 'requesting' | 'recording' | 'ready'>('idle')
  const url = ref('')
  const problem = ref('')
  const supported = typeof navigator.mediaDevices?.getUserMedia === 'function' && typeof MediaRecorder !== 'undefined'
  let stream: MediaStream | undefined
  let recorder: MediaRecorder | undefined
  let limit: ReturnType<typeof setTimeout> | undefined
  let disposed = false

  function release() {
    clearTimeout(limit)
    stream?.getTracks().forEach((track) => track.stop())
    stream = undefined
    recorder = undefined
  }

  function clear() {
    if (url.value) URL.revokeObjectURL(url.value)
    url.value = ''
    state.value = 'idle'
    problem.value = ''
  }

  function stop() {
    if (recorder?.state === 'recording') recorder.stop()
  }

  async function start() {
    if (!supported || state.value === 'requesting' || state.value === 'recording') return
    clear()
    state.value = 'requesting'
    try {
      const input = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (disposed) {
        input.getTracks().forEach((track) => track.stop())
        return
      }
      stream = input
      const capture = new MediaRecorder(input)
      recorder = capture
      const parts: Blob[] = []
      capture.ondataavailable = (event) => { if (event.data.size) parts.push(event.data) }
      capture.onstop = () => {
        release()
        if (disposed) return
        if (!parts.length) {
          state.value = 'idle'
          problem.value = '录音没有可播放的内容，请重试。'
          return
        }
        url.value = URL.createObjectURL(new Blob(parts, { type: capture.mimeType }))
        state.value = 'ready'
      }
      capture.onerror = () => {
        capture.onstop = null
        release()
        state.value = 'idle'
        problem.value = '录音中断。仍可使用预置样例。'
      }
      capture.start()
      state.value = 'recording'
      limit = setTimeout(stop, 30_000)
    } catch {
      release()
      state.value = 'idle'
      if (!disposed) problem.value = '无法打开麦克风。请检查设备或浏览器权限，也可选择预置样例。'
    }
  }

  onBeforeUnmount(() => {
    disposed = true
    stop()
    release()
    clear()
  })

  return { state, url, problem, supported, start, stop, clear }
}
