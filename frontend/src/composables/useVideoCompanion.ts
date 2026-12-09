import { nextTick, onScopeDispose, ref } from 'vue'
import { experience } from '../api/experience'
import type { TextTurn } from '../api/personalMemory'
import type { Account } from '../types'
import { connectManagedVideo } from './managedVideoRtc'
import { connectVideoRtc, videoCaptionAt } from './videoRtc'

export interface ActiveVideoSession {
  id: string
  url?: string
  account: Account
  managed: boolean
}

export interface VideoCompanionOptions {
  getAccount: () => Account | null
  getEpoch: () => number
  onBeforeStart?: () => void
  onFallbackSpeak?: (account: Account, text: string, key: string) => void
}

let rtcPrefetched = false

export function prefetchManagedVideoSdk() {
  if (rtcPrefetched || typeof window === 'undefined') return
  const connection = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }).connection
  if (connection?.saveData || connection?.effectiveType === '2g' || connection?.effectiveType === 'slow-2g') return
  rtcPrefetched = true
  const load = () => { void import('@volcengine/rtc').catch(() => { rtcPrefetched = false }) }
  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(load, { timeout: 4000 })
  } else {
    setTimeout(load, 1500)
  }
}

export function useVideoCompanion(options: VideoCompanionOptions) {
  const videoNote = ref('')
  const videoCaption = ref('')
  const managedAutoplay = ref(false)
  const videoConnecting = ref(false)
  const video = ref<ActiveVideoSession>()
  const videoPlayer = ref<HTMLVideoElement>()
  const managedTarget = ref<HTMLDivElement>()
  const videoReadyMs = ref<number>()

  let videoCue: { text: string; start_ms: number; end_ms: number } | undefined
  let rtcPeer: RTCPeerConnection | undefined
  let rtcRequest: AbortController | undefined
  let managedRtc: Awaited<ReturnType<typeof connectManagedVideo>> | undefined
  let managedPoll: ReturnType<typeof setTimeout> | undefined
  let managedCaption: { turn: number; text: string; key: string } | undefined
  let reconnectTimer: ReturnType<typeof setTimeout> | undefined
  let videoStartedAt: number | undefined
  let videoAttempt = 0
  let videoTimer: ReturnType<typeof setTimeout> | undefined

  function videoReady() {
    clearTimeout(videoTimer)
    if (videoStartedAt !== undefined) {
      videoReadyMs.value = Math.round(performance.now() - videoStartedAt)
      videoStartedAt = undefined
    }
    videoNote.value = '正在与栖护 AI 视频陪伴。'
  }

  function syncVideoCaption() {
    videoCaption.value = videoCaptionAt(videoCue, videoPlayer.value?.currentTime ?? 0)
  }

  function finishVideo(message = '') {
    const attempt = ++videoAttempt
    clearTimeout(videoTimer)
    clearTimeout(reconnectTimer)
    clearTimeout(managedPoll)
    managedRtc?.mute(true)
    rtcRequest?.abort()
    rtcRequest = undefined
    managedRtc = undefined
    managedCaption = undefined
    managedAutoplay.value = false
    const peer = rtcPeer
    rtcPeer = undefined
    peer?.getReceivers().forEach(({ track }) => track.stop())
    peer?.close()
    videoConnecting.value = false
    videoNote.value = message
    videoCaption.value = ''
    videoCue = undefined
    videoStartedAt = undefined
    const active = video.value
    const player = videoPlayer.value
    video.value = undefined
    if (player) {
      player.pause()
      player.srcObject = null
      player.removeAttribute('src')
      player.load()
    }
    if (active) {
      void experience.stopVideo(active.account, active.id).catch(() => {
        if (attempt === videoAttempt) videoNote.value = '视频已结束，服务端资源正在等待清理。'
      })
    }
  }

  async function watchManagedPlayback(id: string, account: Account, signal: AbortSignal) {
    try {
      const state = await experience.managedVideoStatus(account, id, signal)
      if (signal.aborted || video.value?.id !== id) return
      const caption = managedCaption
      const current = caption && caption.turn === state.turn
      videoCaption.value = current && state.phase === 'speaking' ? caption.text : ''
      if (state.phase === 'failed' || state.phase === 'closed') {
        finishVideo('视频已结束，您可以继续使用本机朗读。')
        if (current && state.phase === 'failed' && !state.audio_started) {
          options.onFallbackSpeak?.(account, caption.text, caption.key)
        }
        return
      }
      managedPoll = setTimeout(() => { void watchManagedPlayback(id, account, signal) }, 450)
    } catch {
      if (!signal.aborted && video.value?.id === id) finishVideo('视频已断开。您可以继续说话或打字。')
    }
  }

  async function startVideo() {
    const account = options.getAccount()
    if (!account?.elderId || videoConnecting.value || video.value) return
    options.onBeforeStart?.()
    const epoch = options.getEpoch()
    const attempt = ++videoAttempt
    videoStartedAt = performance.now()
    videoReadyMs.value = undefined
    videoConnecting.value = true
    const controller = new AbortController()
    rtcRequest = controller
    videoNote.value = '正在连接视频陪伴…'
    try {
      const next = await experience.startVideo(account, controller.signal)
      if (
        options.getEpoch() !== epoch ||
        attempt !== videoAttempt ||
        next.mode !== 'live' ||
        (next.transport !== 'rtc' && next.transport !== 'managed_rtc' && !next.playback_url?.startsWith('/api/v1/'))
      ) {
        void experience.stopVideo(account, next.session_id).catch(() => {})
        if (attempt === videoAttempt) videoNote.value = '视频陪伴暂不可用。您可以继续说话或打字。'
        return
      }
      video.value = { id: next.session_id, url: next.playback_url, account, managed: next.transport === 'managed_rtc' }
      videoTimer = setTimeout(() => finishVideo('视频连接超时。您可以继续说话或打字。'), next.transport === 'managed_rtc' ? 58_000 : 10_000)
      if (next.transport === 'managed_rtc') {
        videoNote.value = '正在加载高清视频模块…'
        const credentials = await experience.joinManagedVideo(account, next.session_id, controller.signal)
        await nextTick()
        if (attempt !== videoAttempt) return
        if (!managedTarget.value) throw new Error('视频播放器未就绪。')
        const rtc = await connectManagedVideo(managedTarget.value, credentials, controller.signal, {
          ready: () => { if (attempt === videoAttempt) videoReady() },
          failed: () => {
            if (attempt === videoAttempt) finishVideo('视频连接中断。您可以继续语音或打字。')
          },
          autoplay: () => { if (attempt === videoAttempt) managedAutoplay.value = true },
        })
        if (attempt !== videoAttempt) return
        managedRtc = rtc
        void watchManagedPlayback(next.session_id, account, controller.signal)
      } else if (next.transport === 'rtc') {
        await nextTick()
        if (attempt !== videoAttempt) return
        const peer = new RTCPeerConnection({ iceServers: [] })
        rtcPeer = peer
        const stream = new MediaStream()
        peer.ontrack = ({ track }) => {
          if (rtcPeer !== peer || !videoPlayer.value) { track.stop(); return }
          stream.addTrack(track)
          videoPlayer.value.srcObject = stream
        }
        peer.onconnectionstatechange = () => {
          if (rtcPeer !== peer) return
          clearTimeout(reconnectTimer)
          if (peer.connectionState === 'connected' && videoStartedAt === undefined) videoReady()
          if (peer.connectionState === 'disconnected') {
            videoCaption.value = ''
            videoNote.value = '视频连接不稳，正在恢复…'
            reconnectTimer = setTimeout(() => finishVideo('视频已断开。您可以继续语音或打字。'), 3500)
          }
          if (peer.connectionState === 'failed') finishVideo('视频已断开。您可以继续语音或打字。')
        }
        await connectVideoRtc(peer, account, next.session_id, controller.signal)
      }
    } catch {
      if (attempt === videoAttempt) finishVideo('视频陪伴暂不可用。您可以继续说话或打字。')
    } finally {
      if (attempt === videoAttempt) videoConnecting.value = false
    }
  }

  async function resumeManagedVideo() {
    const rtc = managedRtc
    if (await rtc?.resume() && rtc === managedRtc) managedAutoplay.value = false
  }

  async function interruptVideoOutput() {
    const active = video.value
    if (!active) return
    videoCaption.value = ''
    videoCue = undefined
    managedCaption = undefined
    managedRtc?.mute(true)
    if (videoPlayer.value) videoPlayer.value.muted = true
    try {
      await experience.interruptVideo(active.account, active.id)
    } catch {
      if (video.value?.id === active.id) finishVideo('视频已中断。您可以继续说话或打字。')
    }
  }

  function hasActiveManagedCaption() {
    return Boolean(video.value?.managed && managedCaption)
  }

  function applyTurnVideoDelivery(videoId: string | undefined, result: TextTurn, replyKey: string) {
    if (!videoId || video.value?.id !== videoId) return
    if (result.video_delivery === 'live') {
      if (videoPlayer.value) videoPlayer.value.muted = false
      if (video.value.managed && result.video_turn) {
        managedCaption = { turn: result.video_turn, text: result.answer, key: replyKey }
        managedRtc?.mute(false)
      }
      videoCue = result.video_cue ? { ...result.video_cue, text: result.answer } : undefined
      syncVideoCaption()
    } else if (result.video_delivery === 'unavailable') {
      finishVideo('视频暂不可用。文字回复仍然可以查看。')
    } else {
      videoCue = undefined
      videoCaption.value = ''
    }
  }

  onScopeDispose(() => finishVideo())

  return {
    video,
    videoConnecting,
    videoNote,
    videoCaption,
    videoReadyMs,
    managedAutoplay,
    videoPlayer,
    managedTarget,
    startVideo,
    finishVideo,
    videoReady,
    syncVideoCaption,
    resumeManagedVideo,
    interruptVideoOutput,
    hasActiveManagedCaption,
    applyTurnVideoDelivery,
  }
}
