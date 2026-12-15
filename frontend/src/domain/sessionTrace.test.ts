import { expect, it } from 'vitest'
import { describeSessionTrace, type SessionTrace } from './sessionTrace'

it('describes redaction and safe failure without copying internal identifiers or raw codes', () => {
  const item: SessionTrace = {
    id: 'request-id', at: '2026-12-11T00:00:00Z', modality: 'image_speech', delivery: 'fallback',
    status: 'insufficient', authorization: 'changed', errors: ['timeout', 'unknown-adapter-output'],
    events: [], steps: [],
    tasks: [{ id: 'task-id', intent: 'memory', status: 'restricted', evidence_ids: [], event_ids: ['opaque-event'] }],
  }
  expect(describeSessionTrace(item)).toEqual({
    modality: '语音与照片', authorizationChanged: true, errors: ['处理超时', '处理异常'],
    tasks: [{ id: 'task-id', label: '个人记忆', status: '依据已不可见', evidenceCount: 0 }],
  })
})
