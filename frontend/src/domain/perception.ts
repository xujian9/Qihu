export interface PerceptionEvent {
  event_id: string
  modality: 'text' | 'speech' | 'vision'
  source: 'user_text' | 'browser' | 'server' | 'unspecified' | 'family_photo' | 'image_file'
  occurred_at: string
  valid_until: string
  authorization: 'current_turn'
  provenance: 'user_expression' | 'asr_text' | 'model_inference' | 'test_provider' | 'no_inference'
  status: keyof typeof statusLabels
  risk: keyof typeof riskLabels
  confidence: number | null
  evidence_ref: 'context.asr' | 'context.vision' | null
}

export interface TurnPerception {
  modality: string
  delivery: string
  perception_version?: 1
  perception_events?: PerceptionEvent[]
  fusion?: { status: 'not_processed' | 'not_comparable' | 'consistent' | 'conflict'; event_ids: string[] }
  tasks?: DeliveredTask[]
  reply?: { id: string; status: string; delivery: string; task_ids: string[] }
}

export interface DeliveredTask {
  id: string
  intent: keyof typeof taskLabels
  status: keyof typeof taskStatusLabels
  request_event_ids: string[]
  observation_event_ids: string[]
  comparison_event_ids: string[]
  evidence_ids: string[]
  plan_item_ids: string[]
}

const taskLabels = {
  safety: '安全核对', companion: '陪伴回复', memory: '个人记忆', professional: '专业资料',
  plan: '照护安排', clarification: '补充信息',
} as const

const taskStatusLabels = {
  safety_refused: '已提示安全事项', direct_answer: '已提供结果', reference_only: '提供参考资料',
  insufficient_evidence: '没有可用依据', confirmation_required: '等待确认', needs_clarification: '需要核对',
  fallback: '已提供备用回复', test_output: '测试输出',
} as const

const sourceLabels: Record<PerceptionEvent['source'], string> = {
  user_text: '文字输入', browser: '浏览器转写', server: '语音转写', unspecified: '语音转写',
  family_photo: '家庭相册照片', image_file: '本次选中的照片',
}

const statusLabels = {
  received: '已收到', reported_confirmed: '已提交核对结果', pending_confirmation: '请先核对文字',
  legacy_submission: '旧版语音提交', observed: '画面由 AI 解读，细节可能有误',
  uncertain: '画面细节暂无法确认', unavailable: '暂时无法看图', unsupported: '无法从照片回答此问题',
  test_provider: '测试输出', not_processed: '本轮未分析照片', withheld: '已隐藏敏感内容',
  safety_rejected: '画面解释未通过安全检查',
} as const

const riskLabels = {
  rule_escalated: '已显示真人求助提示', clarification: '请查看确认或协助提示',
  privacy_blocked: '已停止处理敏感内容', not_flagged: '',
} as const

export function describePerception(context?: TurnPerception, showText = false) {
  const events = context?.perception_version === 1 ? context.perception_events ?? [] : []
  const entries = events.filter(({ modality, risk }) => showText || modality !== 'text' || risk !== 'not_flagged')
  const byId = new Map(events.filter(event => event.status !== 'withheld')
    .map(event => [event.event_id, sourceLabels[event.source]]))
  const deliveredIds = new Set(context?.reply?.task_ids)
  const sources = (ids: string[]) => [...new Set(ids.map(id => byId.get(id)).filter(Boolean))].join('、')
  const tasks = (context?.tasks ?? []).filter(task => deliveredIds.has(task.id) &&
    (showText || entries.length || task.intent !== 'companion')).map(task => ({
    id: task.id,
    label: taskLabels[task.intent],
    status: taskStatusLabels[task.status],
    requestedBy: sources(task.request_event_ids),
    observedVia: sources(task.observation_event_ids),
    comparedVia: sources(task.comparison_event_ids),
    evidenceCount: task.evidence_ids.length,
    planCount: task.plan_item_ids.length,
  }))
  return {
    entries: entries.map(event => ({
      id: event.event_id,
      source: sourceLabels[event.source],
      status: statusLabels[event.status],
    })),
    tasks,
    risk: riskLabels[events[0]?.risk ?? 'not_flagged'],
  }
}
