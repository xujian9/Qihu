export type Role = 'family' | 'elder' | 'admin'
export type Severity = '关注' | '优先' | '信息'
export type Channel = '语音' | '摄像头' | '环境'
export type ReminderKind = '饮水' | '用餐' | '活动' | '日程'
export type KnowledgeState = '待核实' | '已核实' | '已撤回'
export type MemoryCategory = '家庭成员' | '生活习惯' | '个人偏好' | '家庭故事' | '家庭信息' | '个人事实' | '生活事件' | '兴趣爱好' | '跟进事项' | '纠错记录'
export type ProfessionalCategory = '认知障碍' | '阿尔茨海默病' | '医学科普' | '专业照护'
export type DocumentReview = '待审核' | '已通过' | '已退回'
export type SpeechDialect = '普通话' | '粤语' | '四川话'
export interface Account { id?: string; role: Role; name: string; elderId?: string | null; demoSwitch?: boolean }
export interface Person { name: string; age: number | null; home: string; preferences: string; plan: string }
export interface Contact { id: string; name: string; relation: string; phone: string; permission?: string }
export interface Reminder { id: string; title: string; time: string; kind: ReminderKind; done: boolean }
export interface CareEvent { id: string; title: string; detail: string; time: string; level: Severity; status: '待确认' | '已确认'; resolution?: string; confirmedAt?: string }
export interface Sensor { id: string; channel: Channel; name: string; enabled: boolean; description: string }
export interface SensorEvent { id: string; title: string; time: string; channel: Channel; note: string; level?: Severity }
export interface MemoryChange { at: string; actor: string; action: '新增' | '更正' | '已核实' | '已撤回' | '待核实' }
export interface Memory { id: string; title: string; content: string; author: string; category: MemoryCategory; status: KnowledgeState; history?: MemoryChange[]; messageId?: string; sourceKind?: string; sourceAt?: string; sourceExcerpt?: string }
export interface FamilyMemoryMessage { id: string; text: string; author: string; time: string; reply: string }
export interface KnowledgeSource { name: string; url: string }
export interface DocumentEntry { id: string; name: string; category: ProfessionalCategory; updated: string; chunks: string[]; source: KnowledgeSource; review: DocumentReview; reviewNote?: string; reviewer?: string }
export interface RetrievalHit { id: string; documentId?: string; name: string; text: string; order: number; matches: number }
export interface Conversation { id: string; question: string; answer: string; source?: string; time: string; day?: string; topic: string }
export interface Agent { id: string; name: string; role: string; tool: string }
export interface TraceSource { kind: 'sensor' | 'conversation'; id: string }
export interface Trace { id: string; title: string; steps: Agent['id'][]; time: string; sample: boolean; source?: TraceSource }
export interface RunConfig { name: string; model: string; dataset: string; method: 'LoRA' | 'QLoRA'; rank: number; learningRate: number; epochs: number }
export interface Run { id: string; config: RunConfig; time: string; status: '配置已保存' | '待执行' }
export interface Dataset { id: string; name: string; count: number; description: string }
export interface Model { id: string; name: string; version: string; description: string }
export interface VoiceConsent { id: string; speaker: string; scope: string; expires: string; status: '待授权' | '已授权' | '已撤销' | '已过期' }
export interface Recording { id: string; title: string; filename: string; dataUrl: string }
export interface Audit { id: string; time: string; actor: string; action: string }
export interface Preferences { retainDays: number; email: boolean; appNotice: boolean; voice: '温和女声' | '沉稳男声'; speechDialect?: SpeechDialect | ''; deletionRequested: boolean; maintenance: boolean }
export interface ActivityPoint { date: string; activity: number; companion: number }

export interface Workspace {
  person: Person
  contacts: Contact[]
  reminders: Reminder[]
  alerts: CareEvent[]
  sensors: Sensor[]
  sensorEvents: SensorEvent[]
  memories: Memory[]
  familyMemoryMessages?: FamilyMemoryMessage[]
  documents: DocumentEntry[]
  chats: Conversation[]
  agents: Agent[]
  traces: Trace[]
  datasets: Dataset[]
  models: Model[]
  runs: Run[]
  consents: VoiceConsent[]
  recordings: Recording[]
  preferences: Preferences
  audit: Audit[]
  users: { id: string; role?: Role; name: string; enabled: boolean }[]
  trends: ActivityPoint[]
  careRecords?: Pick<CareEvent, 'id' | 'title' | 'detail' | 'time' | 'level'>[]
  todayConversations?: number
}

export type Command =
  | { type: 'profile'; person: Person; contacts: Contact[] }
  | { type: 'reminder.add'; value: Omit<Reminder, 'id' | 'done'> }
  | { type: 'reminder.toggle' | 'reminder.remove' | 'document.remove' | 'memory.remove' | 'sensor.toggle' | 'consent.revoke' | 'recording.remove' | 'run.queue'; id: string }
  | { type: 'alert.ack'; id: string; resolution: string }
  | { type: 'sensor.sample'; channel: Channel; level?: Severity }
  | { type: 'memory.add'; value: Pick<Memory, 'title' | 'content' | 'category'> }
  | { type: 'memory.edit'; value: Memory }
  | { type: 'memory.review'; id: string; status: KnowledgeState }
  | { type: 'memory.capture'; text: string }
  | { type: 'document.add'; name: string; category: ProfessionalCategory; source: KnowledgeSource; text: string; professionalOnly: boolean }
  | { type: 'document.review'; id: string; status: DocumentReview; note: string }
  | { type: 'consent.request'; speaker: string; expires: string; scope: string; relationId?: string }
  | { type: 'recording.add'; value: Omit<Recording, 'id'> }
  | { type: 'preferences'; value: Partial<Preferences> }
  | { type: 'run.create'; config: RunConfig }
  | { type: 'dataset.add'; name: string; count: number; description: string }
  | { type: 'user.toggle'; id: string }
