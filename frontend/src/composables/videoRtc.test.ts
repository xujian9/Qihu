import { expect, it } from 'vitest'
import { videoCaptionAt } from './videoRtc'

it('uses media time for subtitles and clears interrupted or expired frames', () => {
  const cue = { text: '虚构会话回复', start_ms: 1600, end_ms: 3400 }
  expect(videoCaptionAt(cue, 1.599)).toBe('')
  expect(videoCaptionAt(cue, 1.6)).toBe(cue.text)
  expect(videoCaptionAt(cue, 3.4)).toBe('')
  expect(videoCaptionAt(undefined, 2)).toBe('')
})
