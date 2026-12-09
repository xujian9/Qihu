import { memoryCategory, memoryConflicts, normalizeMemoryText } from '../domain/memory'
import { isProfessionalSource, professionalCategories } from '../domain/knowledge'
import { dayKey, RequestError } from '../api/errors'
import { extractFamilyMemories } from './memoryExtraction'
import type { Account, Command, Conversation, Memory, MemoryChange, Role, Workspace } from '../types'

export { dayKey, RequestError }

const id = () => crypto.randomUUID()
export const clock = () => new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date())
const date = () => new Intl.DateTimeFormat('zh-CN', { month: 'numeric', day: 'numeric' }).format(new Date())
const labels: Record<Command['type'], string> = {
  profile: '保存老人档案', 'reminder.add': '新增生活提醒', 'reminder.toggle': '更新提醒完成状态', 'reminder.remove': '移除提醒',
  'alert.ack': '提交人工确认', 'sensor.toggle': '调整模拟采集授权', 'sensor.sample': '注入模拟事件',
  'memory.add': '新增家庭记忆', 'memory.capture': '提交家庭记忆对话', 'memory.edit': '更正家庭记忆', 'memory.review': '更新记忆审核状态', 'memory.remove': '删除家庭记忆',
  'document.add': '登记专业知识文档', 'document.review': '审核专业知识文档', 'document.remove': '移除专业知识文档',
  'consent.request': '记录声音授权申请', 'consent.revoke': '撤销声音授权',
  'recording.add': '添加亲属录音', 'recording.remove': '移除亲属录音', preferences: '保存设置',
  'run.create': '保存训练配置', 'run.queue': '标记配置待执行', 'dataset.add': '添加演示数据集', 'user.toggle': '更新账号状态',
}
const elderActions = new Set<Command['type']>(['reminder.toggle'])
const research = new Set<Command['type']>(['document.add', 'document.review', 'document.remove', 'run.create', 'run.queue', 'dataset.add', 'user.toggle'])

export function canRun(role: Role, command: Command) {
  if (role === 'elder') return elderActions.has(command.type)
  if (role === 'family') return !research.has(command.type) && (command.type !== 'preferences' || command.value.maintenance === undefined)
  return true
}
const clean = (value: string) => {
  if (!value.trim()) throw new RequestError(400, '请填写必填信息。')
  return value.trim()
}
function entry<T extends { id: string }>(items: T[], key: string) {
  const item = items.find((record) => record.id === key)
  if (!item) throw new RequestError(404, '未找到该记录。')
  return item
}
const without = <T extends { id: string }>(items: T[], key: string) => items.filter((item) => item.id !== key)

function recordMemoryChange(item: Memory, actor: string, action: MemoryChange['action']) {
  item.history = [{ at: new Date().toISOString(), actor, action }, ...(item.history || [])]
}

function addMemory(data: Workspace, user: Account, value: Pick<Memory, 'title' | 'content' | 'category'>, messageId?: string) {
  const item: Memory = { category: memoryCategory(value.category), title: clean(value.title), content: clean(value.content), id: id(), author: user.name, status: '待核实', messageId }
  recordMemoryChange(item, user.name, '新增')
  data.memories.unshift(item)
}

export function runCommand(data: Workspace, user: Account, command: Command) {
  if (!data.users.find((item) => item.id === user.role)?.enabled || !canRun(user.role, command)) throw new RequestError(403, '当前身份无操作权限。')
  switch (command.type) {
    case 'profile':
      if (command.contacts.some((person) => person.phone.trim() && !/^[+\d ()-]{5,25}$/.test(person.phone.trim()))) throw new RequestError(400, '请输入有效的联系电话。')
      data.person = { ...command.person, name: clean(command.person.name) }
      data.contacts = command.contacts
      break
    case 'reminder.add':
      if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(command.value.time)) throw new RequestError(400, '请输入有效时间。')
      data.reminders.push({ ...command.value, id: id(), done: false, title: clean(command.value.title) })
      break
    case 'reminder.toggle': {
      const reminder = entry(data.reminders, command.id)
      reminder.done = !reminder.done
      break
    }
    case 'reminder.remove':
      entry(data.reminders, command.id)
      data.reminders = without(data.reminders, command.id)
      break
    case 'alert.ack':
      Object.assign(entry(data.alerts, command.id), { status: '已确认', resolution: clean(command.resolution), confirmedAt: date() + ' ' + clock() })
      break
    case 'sensor.toggle': {
      const sensor = entry(data.sensors, command.id)
      sensor.enabled = !sensor.enabled
      break
    }
    case 'sensor.sample': {
      if (!data.sensors.some((item) => item.channel === command.channel && item.enabled)) throw new RequestError(400, '请先启用该通道的演示授权。')
      const eventId = id()
      const time = clock()
      data.sensorEvents.unshift({ id: eventId, title: command.channel + '事件演示', time, channel: command.channel, note: '由本机模拟器生成，已转入人工确认队列。', level: command.level || '关注' })
      data.alerts.unshift({ id: id(), title: command.channel + '事件待核实', detail: '模拟输入已进入人工确认队列。', time, status: '待确认', level: command.level || '关注' })
      data.traces.unshift({ id: id(), title: '模拟风险分派', time, steps: ['coordinator', 'safety'], sample: true, source: { kind: 'sensor', id: eventId } })
      break
    }
    case 'memory.add':
      addMemory(data, user, command.value)
      break
    case 'memory.capture': {
      const text = clean(command.text)
      if (text.length > 500) throw new RequestError(400, '请把消息缩短到 500 字以内。')
      const messageId = id()
      let added = 0
      const candidates = extractFamilyMemories(text)
      for (const candidate of candidates) {
        const duplicate = data.memories.some((item) => item.status !== '已撤回' && memoryCategory(item.category) === candidate.category
          && normalizeMemoryText(item.title) === normalizeMemoryText(candidate.title) && normalizeMemoryText(item.content) === normalizeMemoryText(candidate.content))
        if (!duplicate) { addMemory(data, user, candidate, messageId); added++ }
      }
      const reply = added ? `已整理 ${added} 条待确认记忆。请核对内容后再确认。`
        : candidates.length ? '这些内容已经有记录。可以在记忆列表里查看状态。' : '这句话没有提取到记忆。可以试着告诉我一件具体的家庭事实或日常习惯。'
      data.familyMemoryMessages = [{ id: messageId, text, author: user.name, time: clock(), reply }, ...(data.familyMemoryMessages || [])]
      break
    }
    case 'memory.edit': {
      const target = entry(data.memories, command.value.id)
      const { title, content, category } = command.value
      Object.assign(target, { category: memoryCategory(category), title: clean(title), content: clean(content), author: user.name, status: '待核实' })
      recordMemoryChange(target, user.name, '更正')
      break
    }
    case 'memory.review': {
      const target = entry(data.memories, command.id)
      if (command.status === '已核实' && memoryConflicts({ ...target, status: '待核实' }, data.memories).some((item) => item.status === '已核实')) {
        throw new RequestError(409, '与一条已核实记忆的内容不同，请先更正或撤回冲突条目。')
      }
      if (target.status !== command.status) recordMemoryChange(target, user.name, command.status)
      target.status = command.status
      break
    }
    case 'memory.remove': {
      const target = entry(data.memories, command.id)
      if (target.messageId) data.familyMemoryMessages = data.familyMemoryMessages?.filter((message) => message.id !== target.messageId)
      data.memories = without(data.memories, command.id)
      break
    }
    case 'document.add': {
      if (!command.professionalOnly || !professionalCategories.includes(command.category) || !isProfessionalSource(command.source)) throw new RequestError(400, '请提供专业资料分类、来源及有效的 HTTPS 链接。')
      const text = clean(command.text)
      if (text.length > 100_000) throw new RequestError(400, '文档超过本机演示上限。')
      const chunks = text.split(/\n\s*\n/).map((paragraph) => paragraph.trim()).filter(Boolean)
      data.documents.unshift({ id: id(), name: clean(command.name), category: command.category, source: { name: clean(command.source.name), url: clean(command.source.url) }, updated: dayKey(), chunks, review: '待审核' })
      break
    }
    case 'document.review': {
      const document = entry(data.documents, command.id)
      if (!['已通过', '已退回'].includes(command.status)) throw new RequestError(400, '请选择审核结果。')
      Object.assign(document, { review: command.status, reviewer: user.name, reviewNote: command.status === '已退回' ? clean(command.note) : command.note.trim(), updated: dayKey() })
      break
    }
    case 'document.remove':
      entry(data.documents, command.id)
      data.documents = without(data.documents, command.id)
      break
    case 'consent.request':
      if (!command.expires || command.expires <= dayKey()) throw new RequestError(400, '请选择未来的到期日期。')
      data.consents.unshift({ id: id(), speaker: clean(command.speaker), scope: clean(command.scope), expires: command.expires, status: '待授权' })
      break
    case 'consent.revoke':
      entry(data.consents, command.id).status = '已撤销'
      break
    case 'recording.add':
      if (!command.value.dataUrl.startsWith('data:audio/') || command.value.dataUrl.length > 1_400_000) throw new RequestError(400, '请添加不超过 1 MB 的音频。')
      data.recordings.unshift({ ...command.value, id: id(), title: clean(command.value.title) })
      break
    case 'recording.remove':
      entry(data.recordings, command.id)
      data.recordings = without(data.recordings, command.id)
      break
    case 'preferences':
      if (command.value.retainDays !== undefined && (!Number.isInteger(command.value.retainDays) || command.value.retainDays < 1 || command.value.retainDays > 365)) throw new RequestError(400, '保留期应为 1 至 365 天。')
      Object.assign(data.preferences, command.value)
      break
    case 'run.create': {
      const { model, dataset, rank, learningRate, epochs } = command.config
      entry(data.models, model)
      entry(data.datasets, dataset)
      if (!Number.isInteger(rank) || rank < 1 || rank > 256 || !(learningRate > 0 && learningRate <= 1) || !Number.isInteger(epochs) || epochs < 1 || epochs > 30) throw new RequestError(400, '请检查训练参数范围。')
      data.runs.unshift({ id: id(), time: date(), status: '配置已保存', config: { ...command.config, name: clean(command.config.name) } })
      break
    }
    case 'run.queue':
      entry(data.runs, command.id).status = '待执行'
      break
    case 'dataset.add':
      if (!Number.isInteger(command.count) || command.count < 1) throw new RequestError(400, '请填写正整数样本数。')
      data.datasets.push({ id: id(), name: clean(command.name), count: command.count, description: clean(command.description) })
      break
    case 'user.toggle': {
      const user = entry(data.users, command.id)
      if (user.id === 'admin') throw new RequestError(400, '管理员演示账号不可停用。')
      user.enabled = !user.enabled
      break
    }
  }
  data.audit.unshift({ id: id(), actor: user.name, action: labels[command.type], time: clock() })
  return data
}

export function respond(data: Workspace, question: string): Conversation {
  const text = clean(question)
  const base = { id: id(), question: text, time: clock(), day: dayKey() }
  const make = (topic: string, answer: string, source?: string) => ({ ...base, topic, answer, source })
  if (/救命|急救|摔倒|胸痛/.test(text)) return make('联系家人', '请尽快联系身边的人。需要紧急帮助时，请拨打当地急救电话。')
  if (/剂量|几片|开药|换药|停药/.test(text)) return make('人工核实', '如果您拿不准，请先向家人或医生核对。')
  if (/安排|提醒|日程|午饭|喝水/.test(text)) {
    const reminders = [...data.reminders].sort((a, b) => a.time.localeCompare(b.time))
    return make('今日安排', reminders.length ? '今天有这些安排：' + reminders.map((item) => item.time + ' ' + item.title).join('，') + '。' : '今天还没有家人设置的提醒。', '家属设置的日程')
  }
  const confirmed = data.memories.filter((item) => item.status === '已核实')
  const relative = text.match(/(女儿|儿子|孙女|孙子|丈夫|妻子|外孙女|外孙).*?(?:名字|叫)/)?.[1]
  const find = confirmed.find((item) => text.includes(item.title))
    || (relative ? confirmed.find((item) => item.title === relative + '的名字') : undefined)
    || confirmed.find((item) => /越剧|戏曲/.test(text) && /越剧|戏曲/.test(item.content))
    || confirmed.find((item) => /女儿|陈敏/.test(text) && /几点|何时|回来|什么时候/.test(text) && item.title.includes('来访'))
  if (find) return make('家庭记忆', find.content, find.author + '已核实')
  if (/联系|想女儿|想家|想儿子/.test(text)) return make('联系家人', '您想和家人聊聊吗？可以点「联系家人」，找到您想联系的人。')
  if (/谁|哪|几点|回来|什么时候/.test(text)) return make('家庭记忆', '这件事我还没有找到家人确认过的信息。您可以问问家人。')
  return make('日常陪伴', '我在听。您愿意再说一点吗？也可以问问我今天有什么安排。')
}

export function retrieve(data: Workspace, query: string) {
  const words = Array.from(new Set(clean(query).toLowerCase().split(/[？。，、！？,\s]+/).filter(Boolean)))
  return data.documents.filter((item) => item.review === '已通过' && professionalCategories.includes(item.category) && isProfessionalSource(item.source)).flatMap((item) => item.chunks.map((text, index) => ({
    id: item.id + '-' + index, documentId: item.id, name: item.name, text, order: index + 1,
    matches: words.filter((word) => text.toLowerCase().includes(word)).length,
  }))).filter((item) => item.matches > 0).sort((a, b) => b.matches - a.matches).slice(0, 5)
}

export function consentAvailable(data: Workspace, key: string, now = new Date()) {
  return data.consents.some((item) => item.id === key && item.status === '已授权' && item.expires >= dayKey(now))
}
