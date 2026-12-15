import { ref } from 'vue'

export type CameraState = 'idle' | 'starting' | 'live'

export function useCameraCapture() {
  const supported = typeof navigator !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia)
  const state = ref<CameraState>('idle')
  const error = ref('')
  let stream: MediaStream | undefined
  let videoEl: HTMLVideoElement | null = null
  let openSeq = 0

  function stop() {
    openSeq++
    if (stream) {
      for (const track of stream.getTracks()) {
        track.onended = null
        track.stop()
      }
      stream = undefined
    }
    if (videoEl) {
      videoEl.srcObject = null
    }
    state.value = 'idle'
  }

  function attach(el: HTMLVideoElement | null) {
    videoEl = el
    if (videoEl && stream) {
      videoEl.srcObject = stream
      void videoEl.play().catch(() => {})
    }
  }

  async function start(): Promise<boolean> {
    if (!supported) {
      error.value = '当前浏览器不支持摄像头取景，可使用下方按钮选择本地照片。'
      return false
    }
    if (state.value === 'starting' || state.value === 'live') return true
    stop()
    const seq = ++openSeq
    state.value = 'starting'
    error.value = ''
    try {
      const next = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 960 } },
        audio: false,
      })
      if (seq !== openSeq) {
        for (const track of next.getTracks()) track.stop()
        return false
      }
      stream = next
      for (const track of next.getTracks()) {
        track.onended = () => {
          if (stream === next) {
            stop()
            error.value = '摄像头已断开或权限已取消，已停止取景。'
          }
        }
      }
      state.value = 'live'
      if (videoEl) {
        videoEl.srcObject = next
        await videoEl.play().catch(() => {})
      }
      return true
    } catch (reason) {
      if (seq === openSeq) {
        state.value = 'idle'
        const name = reason instanceof DOMException ? reason.name : ''
        if (name === 'NotAllowedError' || name === 'SecurityError') {
          error.value = '未获得摄像头权限，您可以改用选择照片，或在浏览器允许相机后重试。'
        } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
          error.value = '未检测到可用摄像头，请先连接相机或选择本地照片。'
        } else {
          error.value = '暂时无法打开摄像头，请改用选择照片。'
        }
      }
      return false
    }
  }

  async function capture(): Promise<File | null> {
    if (state.value !== 'live' || !videoEl) return null
    const width = videoEl.videoWidth || 640
    const height = videoEl.videoHeight || 480
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d')
    if (!ctx) {
      error.value = '当前浏览器无法截取画面，请改用选择照片。'
      return null
    }
    ctx.drawImage(videoEl, 0, 0, width, height)
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9))
    stop()
    if (!blob) {
      error.value = '拍照失败，请重试或改用选择照片。'
      return null
    }
    return new File([blob], `qihu-camera-${Date.now()}.jpg`, { type: 'image/jpeg' })
  }

  return { supported, state, error, attach, start, stop, capture }
}
