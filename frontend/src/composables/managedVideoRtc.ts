export interface ManagedRtcCredentials {
  provider: 'volcengine'
  app_id: string
  channel_id: string
  user_id: string
  token: string
}

export async function connectManagedVideo(
  target: HTMLElement, data: ManagedRtcCredentials, signal: AbortSignal,
  events: { ready(): void; failed(): void; autoplay(): void },
) {
  const { default: RTC, ConnectionState, MediaType, StreamIndex } = await import('@volcengine/rtc')
  signal.throwIfAborted()
  const engine = RTC.createEngine(data.app_id)
  let remote = ''
  let subscribing = 0
  let subscribed = 0
  let muted = true
  let closed = false
  let disposed = false
  let ready = false
  let lastFrame = -1
  let advanced = performance.now()
  const setVolume = () => {
    if (remote && (subscribed & MediaType.AUDIO)) {
      engine.setPlaybackVolume(remote, StreamIndex.STREAM_INDEX_MAIN, muted ? 0 : 100)
    }
  }
  const close = () => {
    if (closed) return
    closed = true
    muted = true
    try { setVolume() } catch { /* The SDK may already have removed the stream. */ }
    clearInterval(watch)
    signal.removeEventListener('abort', close)
    const dispose = () => {
      if (disposed) return
      disposed = true
      clearTimeout(deadline)
      RTC.destroyEngine(engine)
    }
    const deadline = setTimeout(dispose, 3000)
    void Promise.resolve().then(() => engine.leaveRoom()).catch(() => {}).finally(dispose)
  }
  const fail = () => {
    if (closed) return
    close()
    events.failed()
  }
  const watch = setInterval(() => {
    const player = target.querySelector('video')
    if (player && player.videoWidth && player.readyState >= 2 && player.currentTime !== lastFrame) {
      lastFrame = player.currentTime
      advanced = performance.now()
    } else if (ready && performance.now() - advanced > 12_000) fail()
    if (!ready && subscribed === MediaType.AUDIO_AND_VIDEO && lastFrame >= 0) {
      ready = true
      events.ready()
    }
  }, 200)
  signal.addEventListener('abort', close, { once: true })
  engine.on(RTC.events.onUserPublishStream, async ({ userId, mediaType }) => {
    if (closed || (remote && remote !== userId)) return
    const missing = mediaType & ~(subscribing | subscribed)
    if (!missing) return
    remote = userId
    subscribing |= missing
    try {
      await engine.subscribeStream(userId, missing)
      if (closed) return
      subscribed |= missing
      setVolume()
      if (missing & MediaType.VIDEO) {
        engine.setRemoteVideoPlayer(StreamIndex.STREAM_INDEX_MAIN, { userId, renderDom: target })
      }
    } catch { fail() }
    finally { subscribing &= ~missing }
  })
  engine.on(RTC.events.onAutoplayFailed, () => { if (!closed) events.autoplay() })
  engine.on(RTC.events.onUserUnpublishStream, ({ userId }) => { if (userId === remote) fail() })
  engine.on(RTC.events.onConnectionStateChanged, ({ state }) => {
    if (state === ConnectionState.CONNECTION_STATE_LOST) fail()
  })
  engine.on(RTC.events.onTokenSubscribePrivilegeDidExpired, fail)
  try {
    await engine.joinRoom(data.token, data.channel_id, { userId: data.user_id }, {
      isAutoPublish: false, isAutoSubscribeAudio: false, isAutoSubscribeVideo: false,
    })
    signal.throwIfAborted()
  } catch (error) {
    close()
    throw error
  }
  return {
    mute(value: boolean) {
      muted = value
      if (!closed) try { setVolume() } catch { fail() }
    },
    async resume() {
      if (closed) return false
      try {
        await engine.resumeAllSubscribedStream(MediaType.AUDIO_AND_VIDEO)
        return !closed
      } catch {
        if (!closed) events.autoplay()
        return false
      }
    },
  }
}
