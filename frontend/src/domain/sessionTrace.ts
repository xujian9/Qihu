export interface SessionTrace {
  id: string
  at: string
  modality: string
  status: string
  delivery: string
  authorization: 'current' | 'changed'
  errors: string[]
  events: { id: string; modality: string; status: string }[]
  tasks: { id: string; intent: string; status: string; event_ids: string[]; evidence_ids: string[] }[]
  steps: { agent: string; tool: string; status: string }[]
}

export interface SessionTracePage {
  items: SessionTrace[]
  next_cursor: string | null
}

const modalities: Record<string, string> = {
  text: '文字', speech: '语音', image_text: '文字与照片', image_speech: '语音与照片', vision: '照片',
}
const tasks: Record<string, string> = {
  safety: '安全核对', companion: '陪伴回复', memory: '个人记忆', professional: '专业资料',
  plan: '照护安排', clarification: '补充信息',
}
const statuses: Record<string, string> = {
  safety_refused: '已提示安全事项', direct_answer: '已提供结果', reference_only: '提供参考资料',
  insufficient_evidence: '没有可用依据', confirmation_required: '等待确认', needs_clarification: '需要核对',
  fallback: '已提供备用回复', test_output: '测试输出', restricted: '依据已不可见',
}
const errors: Record<string, string> = {
  timeout: '处理超时', unavailable: '服务暂不可用', failed: '任务执行失败',
  model_unavailable: '文字模型暂不可用', model_error: '文字模型未能回答',
  call_limit: '达到模型调用限制', token_budget: '达到模型额度限制', budget_unavailable: '模型额度暂不可用',
  safety_rejected: '结果未通过安全检查', citation_rejected: '结果未通过引用检查', invalid_output: '结果格式无效',
}

export function describeSessionTrace(trace: SessionTrace) {
  return {
    modality: modalities[trace.modality] ?? '本轮请求',
    authorizationChanged: trace.authorization === 'changed',
    tasks: trace.tasks.map(task => ({
      id: task.id,
      label: tasks[task.intent] ?? '处理任务',
      status: statuses[task.status] ?? '已处理',
      evidenceCount: task.evidence_ids.length,
    })),
    errors: trace.errors.map(error => errors[error] ?? '处理异常'),
  }
}
