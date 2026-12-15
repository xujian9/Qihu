import { expect, it } from 'vitest'
import { describePerception, type PerceptionEvent, type TurnPerception } from './perception'

const text: PerceptionEvent = {
  event_id: 'test-event',
  modality: 'text',
  source: 'user_text',
  occurred_at: '2026-12-11T00:00:00Z',
  valid_until: '2026-12-11T00:00:01Z',
  authorization: 'current_turn',
  provenance: 'user_expression',
  status: 'received',
  risk: 'not_flagged',
  confidence: null,
  evidence_ref: null,
}
const context: TurnPerception = {
  modality: 'text', delivery: 'rule', perception_version: 1, perception_events: [text],
}

it('shows ordinary input in the family view and preserves older responses', () => {
  expect(describePerception({ modality: 'text', delivery: 'rule' }, true).entries).toEqual([])
  expect(describePerception(context).entries).toEqual([])
  expect(describePerception(context, true).entries[0].source).toBe('文字输入')
})

it('keeps speech confirmation and simulated vision visibly distinct', () => {
  const response = describePerception({
    ...context,
    perception_events: [
      { ...text, modality: 'speech', source: 'browser', status: 'pending_confirmation', risk: 'clarification' },
      { ...text, modality: 'vision', source: 'image_file', status: 'test_provider' },
    ],
  })
  expect(response.entries.map(entry => entry.status)).toEqual(['请先核对文字', '测试输出'])
  expect(response.risk).toBe('请查看确认或协助提示')
})

it('shows only tasks linked to this reply and omits unavailable source events', () => {
  const response = describePerception({
    ...context,
    perception_events: [text, { ...text, event_id: 'hidden', status: 'withheld' }],
    reply: { id: 'reply', status: 'ok', delivery: 'rule', task_ids: ['plan-task'] },
    tasks: [{
      id: 'plan-task', intent: 'plan', status: 'direct_answer',
      request_event_ids: [text.event_id], observation_event_ids: ['some-other-turn', 'hidden'],
      comparison_event_ids: [], evidence_ids: [], plan_item_ids: ['shared-plan'],
    }, {
      id: 'internal-task', intent: 'memory', status: 'direct_answer',
      request_event_ids: [], observation_event_ids: [], comparison_event_ids: [],
      evidence_ids: ['internal-evidence'], plan_item_ids: [],
    }],
  })
  expect(response.tasks).toEqual([{
    id: 'plan-task', label: '照护安排', status: '已提供结果', requestedBy: '文字输入',
    observedVia: '', comparedVia: '', evidenceCount: 0, planCount: 1,
  }])
})
