import { afterEach, expect, it, vi } from 'vitest'
import { connectManagedVideo } from './managedVideoRtc'

const sdk = vi.hoisted(() => {
  const handlers = new Map<string, (event: { userId?: string; mediaType?: number; state?: number }) => Promise<void>>()
  const engine = {
    on: vi.fn((name, listener) => handlers.set(name, listener)),
    joinRoom: vi.fn().mockResolvedValue(undefined),
    subscribeStream: vi.fn().mockResolvedValue(undefined),
    setRemoteVideoPlayer: vi.fn(),
    setPlaybackVolume: vi.fn(),
    resumeAllSubscribedStream: vi.fn().mockResolvedValue(undefined),
    leaveRoom: vi.fn().mockResolvedValue(undefined),
  }
  return { handlers, engine, destroy: vi.fn() }
})

vi.mock('@volcengine/rtc', () => ({
  default: {
    createEngine: () => sdk.engine, destroyEngine: sdk.destroy,
    events: { onUserPublishStream: 'publish', onUserUnpublishStream: 'unpublish', onAutoplayFailed: 'autoplay',
      onConnectionStateChanged: 'state', onTokenSubscribePrivilegeDidExpired: 'expired' },
  },
  StreamIndex: { STREAM_INDEX_MAIN: 0 }, MediaType: { AUDIO: 1, VIDEO: 2, AUDIO_AND_VIDEO: 3 },
  ConnectionState: { CONNECTION_STATE_LOST: 6 },
}))

afterEach(() => vi.useRealTimers())

it('joins receive-only, waits for a decoded frame, and mutes and leaves on abort', async () => {
  vi.useFakeTimers()
  const player = { readyState: 0, videoWidth: 0, currentTime: 0 }
  const target = { querySelector: () => player } as unknown as HTMLElement
  const events = { ready: vi.fn(), failed: vi.fn(), autoplay: vi.fn() }
  const abort = new AbortController()
  const rtc = await connectManagedVideo(target, {
    provider: 'volcengine', app_id: 'app', channel_id: 'room', token: 'fixture', user_id: 'viewer',
  }, abort.signal, events)
  expect(sdk.engine.joinRoom).toHaveBeenCalledWith('fixture', 'room', { userId: 'viewer' }, {
    isAutoPublish: false, isAutoSubscribeAudio: false, isAutoSubscribeVideo: false,
  })
  await sdk.handlers.get('publish')!({ userId: 'avatar', mediaType: 2 })
  expect(sdk.engine.subscribeStream).toHaveBeenCalledWith('avatar', 2)
  vi.advanceTimersByTime(200)
  expect(events.ready).not.toHaveBeenCalled()
  player.readyState = 2
  player.videoWidth = 640
  vi.advanceTimersByTime(200)
  expect(events.ready).not.toHaveBeenCalled()
  await Promise.all([
    sdk.handlers.get('publish')!({ userId: 'avatar', mediaType: 1 }),
    sdk.handlers.get('publish')!({ userId: 'avatar', mediaType: 3 }),
    sdk.handlers.get('publish')!({ userId: 'another-user', mediaType: 3 }),
  ])
  expect(sdk.engine.subscribeStream.mock.calls).toEqual([['avatar', 2], ['avatar', 1]])
  vi.advanceTimersByTime(200)
  expect(events.ready).toHaveBeenCalledOnce()
  rtc.mute(false)
  expect(sdk.engine.setPlaybackVolume).toHaveBeenLastCalledWith('avatar', 0, 100)
  rtc.mute(true)
  expect(sdk.engine.setPlaybackVolume).toHaveBeenLastCalledWith('avatar', 0, 0)
  abort.abort()
  await vi.advanceTimersByTimeAsync(0)
  expect(sdk.engine.leaveRoom).toHaveBeenCalledOnce()
  expect(sdk.destroy).toHaveBeenCalledOnce()
})

it('keeps the sound action on autoplay rejection and closes only once on lost RTC', async () => {
  vi.clearAllMocks()
  const target = { querySelector: () => null } as unknown as HTMLElement
  const events = { ready: vi.fn(), failed: vi.fn(), autoplay: vi.fn() }
  const abort = new AbortController()
  const rtc = await connectManagedVideo(target, {
    provider: 'volcengine', app_id: 'app', channel_id: 'room', token: 'fixture', user_id: 'viewer',
  }, abort.signal, events)
  sdk.engine.resumeAllSubscribedStream.mockRejectedValueOnce(new Error('Autoplay blocked'))
  expect(await rtc.resume()).toBe(false)
  expect(events.autoplay).toHaveBeenCalledOnce()
  expect(await rtc.resume()).toBe(true)
  await sdk.handlers.get('state')!({ state: 6 })
  abort.abort()
  await vi.waitFor(() => expect(sdk.destroy).toHaveBeenCalledOnce())
  expect(events.failed).toHaveBeenCalledOnce()
  expect(sdk.engine.leaveRoom).toHaveBeenCalledOnce()
})

it('destroys the receiver when room departure hangs', async () => {
  vi.clearAllMocks()
  vi.useFakeTimers()
  let finishLeave: () => void = () => {}
  sdk.engine.leaveRoom.mockReturnValueOnce(new Promise<void>((resolve) => { finishLeave = resolve }))
  const abort = new AbortController()
  const target = { querySelector: () => null } as unknown as HTMLElement
  await connectManagedVideo(target, {
    provider: 'volcengine', app_id: 'app', channel_id: 'room', token: 'fixture', user_id: 'viewer',
  }, abort.signal, { ready: vi.fn(), failed: vi.fn(), autoplay: vi.fn() })
  abort.abort()
  await vi.advanceTimersByTimeAsync(3000)
  expect(sdk.destroy).toHaveBeenCalledOnce()
  finishLeave()
  await vi.advanceTimersByTimeAsync(0)
  expect(sdk.destroy).toHaveBeenCalledOnce()
})
