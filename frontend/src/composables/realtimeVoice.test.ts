import { effectScope, ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useRealtimeVoice } from './realtimeVoice'
import type { PlaybackEvents } from './speech'
import type { AsrEvents } from './voiceInput'

const answer = { text: '实际对话接口的测试替身回复。', key: 'reply-0' }

function setup(slow = false, confirmAll = false) {
  const scope = effectScope()
  let events!: AsrEvents
  let playback!: PlaybackEvents
  let finish!: (reply: typeof answer) => void
  const request = vi.fn<Parameters<typeof useRealtimeVoice>[0]['request']>(() => slow
    ? new Promise<typeof answer>((resolve) => { finish = resolve }) : Promise.resolve(answer))
  const play = vi.fn((_reply: typeof answer, handlers: PlaybackEvents) => { playback = handlers })
  const keepDraft = vi.fn()
  const stopPlayback = vi.fn()
  const report = vi.fn()
  const asr = { supported: true, capturing: ref(false), canStop: ref(true), start: vi.fn(), stop: vi.fn(), cancel: vi.fn() }
  const voice = scope.run(() => useRealtimeVoice({ request, confirmAll, play, keepDraft, stopPlayback, report, errorMessage: String },
    (handlers) => { events = handlers; return asr }))!
  return { scope, voice, asr, request, play, stopPlayback, keepDraft, report,
    events: {
      partialTranscript: (text: string) => events.partialTranscript(asr.start.mock.lastCall![0], text),
      finalTranscript: (text: string) => events.finalTranscript(asr.start.mock.lastCall![0], text),
      error: (message: string, code: string) => events.error(asr.start.mock.lastCall![0], message, code),
      speechEnded: (at: number) => events.speechEnded(asr.start.mock.lastCall![0], at),
    }, rawEvents: events,
    reply: () => finish(answer), playback: () => playback }
}

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('实时语音会话', () => {
  it('疑似失真的粤语结果需更正后才提交，原始听写随请求保留', async () => {
    const app = setup()
    app.voice.start()
    const round = app.asr.start.mock.lastCall![0]
    app.rawEvents.finalTranscript(round, '我放 FOLLOW', { normalized: '我放 FOLLOW', normalizer: 'yue-care-v4', needsClarification: true })
    app.voice.confirm()
    expect(app.request).not.toHaveBeenCalled()
    app.voice.review.value = '请帮我联系家人'
    app.voice.confirm()
    expect(app.request).toHaveBeenCalledExactlyOnceWith('请帮我联系家人', expect.any(AbortSignal), '我放 FOLLOW')
    await Promise.resolve()
    app.scope.stop()
  })

  it('切回文字时保留更正要求，空白修改无法通过确认', () => {
    const app = setup()
    app.voice.start()
    app.rawEvents.finalTranscript(app.asr.start.mock.lastCall![0], '我放 FOLLOW', {
      normalized: '我放 FOLLOW', normalizer: 'yue-care-v4', needsClarification: true,
    })
    app.voice.review.value = ' 我放 FOLLOW '
    app.voice.confirm()
    app.voice.stop(true)
    expect(app.request).not.toHaveBeenCalled()
    expect(app.keepDraft).toHaveBeenCalledWith(' 我放 FOLLOW ', '我放 FOLLOW', true)
    app.scope.stop()
  })

  it('采集质量告警不阻止用户确认明确的急症转写', async () => {
    const app = setup()
    app.voice.start()
    app.rawEvents.finalTranscript(app.asr.start.mock.lastCall![0], '我唞唔到氣', {
      normalized: '我呼吸困难', normalizer: 'yue-care-v4', needsClarification: true, safetyLevel: 'needs_clinician',
    })
    expect(app.request).not.toHaveBeenCalled()
    app.voice.confirm()
    expect(app.request).toHaveBeenCalledExactlyOnceWith('我呼吸困难', expect.any(AbortSignal), '我唞唔到氣')
    await Promise.resolve()
    app.scope.stop()
  })

  it('粤语核对阶段断网时保留原话与修订稿，恢复后不自动发送', () => {
    const app = setup()
    app.voice.start()
    const round = app.asr.start.mock.lastCall![0]
    app.rawEvents.finalTranscript(round, '我想飲水', { normalized: '我想喝水', normalizer: 'yue-care-v1' })
    app.voice.review.value = '我想喝一杯水'
    app.voice.networkLost()
    app.voice.networkRestored()
    app.voice.stop(true)
    expect(app.keepDraft.mock.calls).toEqual([['我想喝一杯水', '我想飲水']])
    expect(app.request).not.toHaveBeenCalled()
    app.scope.stop()
  })

  it('普通话核对时切回文字保留修订稿与原始转写', () => {
    const app = setup(false, true)
    app.voice.start()
    app.events.finalTranscript('怎样说短去')
    app.voice.review.value = '怎样说短句？'
    app.voice.stop(true)
    expect(app.keepDraft).toHaveBeenCalledExactlyOnceWith('怎样说短句？', '怎样说短去')
    expect(app.request).not.toHaveBeenCalled()
    app.scope.stop()
  })

  it('普通话发送后断网会取消请求并保留修订稿', async () => {
    const app = setup(true, true)
    app.voice.start()
    app.events.finalTranscript('想听京细')
    app.voice.review.value = '想听京剧'
    app.voice.confirm()
    app.voice.networkLost()
    expect(app.request.mock.calls[0][1].aborted).toBe(true)
    expect(app.keepDraft).toHaveBeenCalledExactlyOnceWith('想听京剧', '想听京细')
    app.voice.networkRestored()
    app.reply()
    await Promise.resolve()
    expect(app.play).not.toHaveBeenCalled()
    expect(app.request).toHaveBeenCalledTimes(1)
    app.scope.stop()
  })

  it('粤语原话保持不变，只在老人确认修改后发送一次', async () => {
    const app = setup()
    app.voice.start()
    const round = app.asr.start.mock.lastCall![0]
    app.rawEvents.finalTranscript(round, '我想飲水', { normalized: '我想喝水', normalizer: 'yue-care-v1' })
    app.rawEvents.finalTranscript(round, '重复')
    expect(app.voice.state.value).toBe('CONFIRMING')
    expect(app.voice.final.value).toBe('我想飲水')
    expect(app.request).not.toHaveBeenCalled()
    app.voice.review.value = '我想喝温水'
    app.voice.confirm()
    app.voice.confirm()
    expect(app.request).toHaveBeenCalledExactlyOnceWith('我想喝温水', expect.any(AbortSignal), '我想飲水')
    await Promise.resolve()
    app.scope.stop()
  })

  it('导出的成功与取消指标按轮隔离，不记录语音正文', async () => {
    const app = setup()
    app.voice.start()
    app.events.finalTranscript('第一轮')
    await Promise.resolve()
    app.playback().onStart()
    app.voice.interrupt()
    expect(app.report).toHaveBeenLastCalledWith('cancelled', {
      captureToFinalMs: expect.any(Number),
      finalToReplyMs: expect.any(Number),
      replyToPlaybackStartMs: expect.any(Number),
      interruptToCancelCommandMs: expect.any(Number),
      roundMs: expect.any(Number),
    }, undefined, '第一轮')
    app.voice.start()
    app.events.finalTranscript('下一轮')
    await Promise.resolve()
    app.playback().onStart()
    app.playback().onEnd()
    expect(app.report).toHaveBeenLastCalledWith('completed', {
      captureToFinalMs: expect.any(Number),
      finalToReplyMs: expect.any(Number),
      replyToPlaybackStartMs: expect.any(Number),
      roundMs: expect.any(Number),
    }, undefined, '下一轮')
    expect(app.report).toHaveBeenCalledTimes(2)
    app.scope.stop()
  })
  it('已交付视频的回复不会再次触发独立朗读', async () => {
    const app = setup()
    app.request.mockResolvedValueOnce({ ...answer, deliveredInVideo: true })
    app.voice.start()
    app.events.finalTranscript('视频模式测试')
    await Promise.resolve()
    expect(app.play).not.toHaveBeenCalled()
    expect(app.voice.state.value).toBe('IDLE')
    expect(app.voice.metrics.value.roundMs).toEqual(expect.any(Number))
    app.voice.start()
    expect(app.voice.state.value).toBe('LISTENING')
    app.scope.stop()
  })

  it('单轮只发送最终转写，等待真实朗读事件以后才标记为朗读', async () => {
    const app = setup()
    app.voice.start()
    app.voice.start()
    expect(app.asr.start).toHaveBeenCalledTimes(1)
    expect(app.voice.state.value).toBe('LISTENING')
    app.events.partialTranscript('您')
    expect(app.voice.partial.value).toBe('您')
    expect(app.request).not.toHaveBeenCalled()
    app.voice.stopListening()
    expect(app.asr.stop).toHaveBeenCalledTimes(1)
    app.events.speechEnded(performance.now())
    expect(app.voice.state.value).toBe('TRANSCRIBING')
    app.events.finalTranscript('您认识我吗？')
    app.events.finalTranscript('重复回调')
    expect(app.request).toHaveBeenCalledTimes(1)
    expect(app.voice.state.value).toBe('THINKING')
    await Promise.resolve()
    expect(app.play).toHaveBeenCalledWith(answer, expect.anything())
    expect(app.voice.playbackStarted.value).toBe(false)
    app.playback().onStart()
    expect(app.voice.playbackStarted.value).toBe(true)
    expect(app.voice.metrics.value.replyToPlaybackStartMs).toEqual(expect.any(Number))
    app.playback().onEnd()
    expect(app.voice.state.value).toBe('IDLE')
    expect(app.voice.active.value).toBe(true)
    expect(app.asr.start).toHaveBeenCalledTimes(1)
    app.scope.stop()
  })

  it('区分空转写及服务报错，支持重试且不提交', () => {
    const app = setup()
    app.voice.start()
    app.events.finalTranscript(' ')
    expect(app.voice.error.value).toContain('没有转成文字')
    app.voice.start()
    app.events.error('麦克风权限已撤销', 'not-allowed')
    expect(app.voice.state.value).toBe('ERROR')
    expect(app.voice.error.value).toContain('权限')
    expect(app.request).not.toHaveBeenCalled()
    app.scope.stop()
  })

  it('切回文字或销毁时取消未完成请求，忽略迟到回复', async () => {
    const app = setup(true)
    app.voice.start()
    app.events.finalTranscript('测试草稿')
    const signal = app.request.mock.calls[0][1]
    app.voice.stop(true)
    expect(signal.aborted).toBe(true)
    expect(app.keepDraft).toHaveBeenCalledWith('测试草稿')
    app.reply()
    await Promise.resolve()
    expect(app.play).not.toHaveBeenCalled()
    app.scope.stop()
    expect(app.asr.cancel).toHaveBeenCalled()
  })

  it('主动开始下一轮时打断朗读，忽略已撤销的播放回调', async () => {
    const app = setup()
    app.voice.start()
    app.events.finalTranscript('第一轮')
    await Promise.resolve()
    app.playback().onStart()
    app.voice.interrupt()
    expect(app.voice.state.value).toBe('INTERRUPTED')
    expect(app.voice.metrics.value.interruptToCancelCommandMs).toEqual(expect.any(Number))
    expect(app.stopPlayback).toHaveBeenCalledTimes(2)
    app.voice.start()
    app.playback().onEnd()
    expect(app.voice.state.value).toBe('LISTENING')
    app.scope.stop()
  })

  it('掉线与对话超时各自停止请求并保留最终转写', () => {
    const app = setup(true)
    app.voice.start()
    app.events.finalTranscript('网络测试')
    app.voice.networkLost()
    expect(app.request.mock.calls[0][1].aborted).toBe(true)
    expect(app.voice.error.value).toContain('网络')
    app.voice.networkRestored()
    app.voice.start()
    app.events.finalTranscript('超时测试')
    vi.advanceTimersByTime(30_000)
    expect(app.request.mock.calls[1][1].aborted).toBe(true)
    expect(app.voice.error.value).toContain('时间')
    expect(app.keepDraft.mock.calls).toEqual([['网络测试'], ['超时测试']])
    app.scope.stop()
  })

  it('长转写需切回文字确认，朗读未启动时也可超时释放', async () => {
    const app = setup()
    app.voice.start()
    app.events.finalTranscript('字'.repeat(301))
    expect(app.keepDraft).toHaveBeenCalledWith('字'.repeat(300))
    expect(app.request).not.toHaveBeenCalled()
    app.voice.start()
    app.events.finalTranscript('朗读测试')
    await Promise.resolve()
    vi.advanceTimersByTime(10_000)
    expect(app.voice.state.value).toBe('ERROR')
    expect(app.voice.error.value).toContain('朗读')
    app.scope.stop()
  })

  it('旧转写与播放回调不会污染打断后开启的下一轮', async () => {
    const app = setup()
    app.voice.start()
    const firstRound = app.asr.start.mock.lastCall![0]
    app.events.finalTranscript('第一条')
    await Promise.resolve()
    const firstPlayback = app.playback()
    firstPlayback.onStart()
    app.voice.start()
    expect(app.stopPlayback.mock.invocationCallOrder.at(-1)!).toBeLessThan(app.asr.start.mock.invocationCallOrder.at(-1)!)
    app.rawEvents.partialTranscript(firstRound, '过期增量')
    app.rawEvents.finalTranscript(firstRound, '过期转写')
    app.rawEvents.error(firstRound, '迟到错误', 'network')
    firstPlayback.onEnd()
    expect(app.voice.state.value).toBe('LISTENING')
    expect(app.voice.partial.value).toBe('')
    app.events.finalTranscript('第二条')
    await Promise.resolve()
    firstPlayback.onError('旧朗读错误', 'interrupted')
    expect(app.voice.state.value).toBe('SPEAKING')
    app.playback().onError('当前设备没有可用的中文朗读声音。您仍可阅读文字。', 'local-voice-unavailable')
    expect(app.voice.state.value).toBe('ERROR')
    expect(app.voice.errorCode.value).toBe('local-voice-unavailable')
    expect(app.request.mock.calls.map(([text]) => text)).toEqual(['第一条', '第二条'])
    app.scope.stop()
  })

  it('转写未完成时掉线，保留草稿且不在重试时自动发送旧文字', () => {
    const app = setup()
    app.voice.start()
    const oldRound = app.asr.start.mock.lastCall![0]
    app.events.partialTranscript('还没说完')
    app.voice.networkLost()
    expect(app.keepDraft).toHaveBeenCalledWith('还没说完')
    expect(app.asr.cancel).toHaveBeenCalledTimes(1)
    app.voice.start()
    expect(app.asr.start).toHaveBeenCalledTimes(1)
    app.voice.networkRestored()
    expect(app.voice.error.value).toContain('已恢复')
    expect(app.asr.start).toHaveBeenCalledTimes(1)
    app.voice.start()
    app.rawEvents.finalTranscript(oldRound, '还没说完')
    expect(app.voice.state.value).toBe('LISTENING')
    expect(app.request).not.toHaveBeenCalled()
    app.scope.stop()
  })

  it('页面没有可朗读正文时，释放语音会话并允许重试', async () => {
    const app = setup()
    app.request.mockResolvedValueOnce({ key: 'reply-0', text: '' })
    app.voice.start()
    app.events.finalTranscript('测试')
    expect(app.asr.cancel).toHaveBeenCalled()
    await Promise.resolve()
    expect(app.voice.errorCode.value).toBe('reply-not-readable')
    expect(app.play).not.toHaveBeenCalled()
    app.voice.start()
    expect(app.voice.state.value).toBe('LISTENING')
    app.scope.stop()
  })
})
