import type { Account, MemoryCategory } from '../types'
import { notifyPhotoInvalidation } from '../domain/photoInvalidation'
import { elderPath } from './care'
import { transport } from './transport'
import type { EmotionCue } from './experience'
import type { TurnPerception } from '../domain/perception'
import type { SessionTracePage } from '../domain/sessionTrace'

export interface PersonalRecord {
  id: string
  title: string
  category: MemoryCategory
  content: string
  status: 'pending' | 'confirmed' | 'revoked'
  source_kind: string
  source_excerpt?: string
  source_at?: string
  confirmed_at?: string
  updated_at?: string
}

export interface TurnEvidence {
  id: string
  kind: 'personal' | 'professional'
  title: string
  text?: string
  confirmed_at?: string
  source_url?: string
  locator?: string
  file?: string
  page?: number | null
}

export interface TextTurn {
  context?: TurnPerception & { asr?: SpeechOrigin; plan?: { status: string } }
  status: string
  mode: 'system' | 'personal' | 'personal_llm' | 'professional' | 'professional_llm' | 'mixed' | 'mixed_llm' | 'llm'
  model?: string
  model_source?: 'local' | 'cloud'
  model_attempt_source?: 'local' | 'cloud'
  model_tokens_per_second?: number
  model_status?: 'not_executed' | 'executed' | 'failed'
  generated?: boolean
  private_context?: boolean
  citation_status?: 'verified'
  citation_ids?: string[]
  cited_claims?: { text: string; evidence_id: string }[]
  professional_explanations?: {
    text: string | null
    original_text: string
    evidence_id: string
    review_version: string | null
    review_status: 'reviewed' | 'pending_review'
    source_url?: string | null
    locator?: string | null
    subquestion_ids?: string[]
  }[]
  subquestions?: { id: string; intent: string; agent: string; status: string; retrieval: string; evidence_ids: string[] }[]
  model_usage?: { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number }
  agent_trace?: { version: string; steps: { agent: 'safety' | 'memory' | 'care' | 'companion' | 'care_plan'; tool: string; status: string; elapsed_ms: number; evidence_count: number }[] }
  model_error?: string
  emotion_cue?: EmotionCue
  answer: string
  video_delivery?: 'live' | 'screen_only' | 'test_provider' | 'unavailable'
  video_turn?: number
  video_cue?: { start_ms: number; end_ms: number }
  candidate: PersonalRecord | null
  evidence: TurnEvidence[]
}

export interface SpeechOrigin {
  original: string
  language: 'zh-CN' | 'zh-HK' | 'en-US'
  confirmed: boolean
  source: 'browser' | 'server' | 'unspecified'
}

export const localTest = import.meta.env.VITE_LOCAL_TEST === '1'

type MemoryFields = Pick<PersonalRecord, 'title' | 'category' | 'content'>
interface Relative { id: string; name: string; relation: string; permission: string; linked: boolean }
interface ConversationPage {
  items: { id: string; created_at: string }[]
  page: number
  size: number
  total: number
}

export const personal = {
  async conversations(account: Account, page: number, signal: AbortSignal) {
    return (await transport.get<ConversationPage>(elderPath(account) + '/conversations', {
      params: { page, size: 10 }, signal,
    })).data
  },
  async sessionTraces(account: Account, conversation: string, cursor: string | undefined, signal: AbortSignal) {
    return (await transport.get<SessionTracePage>(
      elderPath(account) + '/conversations/' + encodeURIComponent(conversation) + '/traces',
      { params: { cursor, size: 10 }, signal },
    )).data
  },
  async modelStatus(account: Account) {
    const path = elderPath(account) + '/conversations/model-status'
    return (await transport.get<{ enabled: boolean; grounded_enabled: boolean; local_default?: boolean; cloud_available?: boolean }>(path)).data
  },
  async open(account: Account, signal?: AbortSignal) {
    return (await transport.post<{ id: string }>(elderPath(account) + '/conversations', undefined, { signal })).data.id
  },
  async turn(account: Account, session: string, text: string, proposeMemory = false, allowModel = false, previousQuestion = '', topic: 'professional' | 'companion' = 'companion', signal?: AbortSignal, videoSessionId?: string, dialectOriginal?: string, speech?: SpeechOrigin, clientTurnId?: string) {
    return (await transport.post<TextTurn>(elderPath(account) + '/conversations/' + session + '/turns', {
      text, propose_memory: proposeMemory, allow_model: allowModel, previous_question: previousQuestion, topic,
      video_session_id: videoSessionId, dialect_original: dialectOriginal, speech, client_turn_id: clientTurnId,
    }, { timeout: 30000, signal })).data
  },
  async cancelTurn(account: Account, session: string, clientTurnId: string) {
    await transport.post(elderPath(account) + '/conversations/' + session + '/turns/' + clientTurnId + '/cancel',
      undefined, { timeout: 2000 })
  },
  async list(account: Account, kind: 'memory-facts' | 'memory-candidates', page = 1) {
    return (await transport.get<{ items: PersonalRecord[]; total: number }>(elderPath(account) + '/' + kind, {
      params: { page, size: 20 },
    })).data
  },
  async search(account: Account, query: string) {
    return (await transport.post<PersonalRecord[]>(elderPath(account) + '/memory-search', { query })).data
  },
  async confirm(account: Account, id: string) {
    await transport.post(elderPath(account) + '/memory-candidates/' + id + '/confirm')
  },
  async remove(account: Account, record: PersonalRecord) {
    await transport.delete(elderPath(account) + '/' + (record.status === 'pending' ? 'memory-candidates/' : 'memory-facts/') + record.id)
    if (record.status !== 'pending') notifyPhotoInvalidation()
  },
  async revoke(account: Account, id: string) {
    await transport.post(elderPath(account) + '/memory-facts/' + id + '/revoke')
    notifyPhotoInvalidation()
  },
  async edit(account: Account, record: PersonalRecord, fields: MemoryFields) {
    await transport.patch(elderPath(account) + '/' + (record.status === 'pending' ? 'memory-candidates/' : 'memory-facts/') + record.id, fields)
    if (record.status !== 'pending') notifyPhotoInvalidation()
  },
  async relatives(account: Account) {
    return (await transport.get<{ items: Relative[] }>(elderPath(account) + '/family', { params: { size: 100 } })).data.items
      .filter((item) => item.linked && ['owner', 'manager', 'viewer'].includes(item.permission))
  },
  async shares(account: Account, id: string) {
    return (await transport.get<{ relation_ids: string[]; model_relation_ids: string[] }>(elderPath(account) + '/memory-facts/' + id + '/shares')).data
  },
  async share(account: Account, id: string, relation: string, enabled: boolean, allowModel = false) {
    const path = elderPath(account) + '/memory-facts/' + id + '/shares'
    if (enabled) await transport.post(path, { relation_id: relation, allow_model: allowModel })
    else await transport.delete(path + '/' + relation)
    notifyPhotoInvalidation()
  },
  async sync(account: Account) {
    await transport.post(elderPath(account) + '/memory-index/sync')
  },
}

export function memoryDate(value: string) {
  return new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })
    .format(new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : value + 'Z'))
}
