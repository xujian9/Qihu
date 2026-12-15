import type { Account, Command, Person, Workspace } from '../types'
import { RequestError } from './errors'
import { transport } from './transport'

export interface ElderSummary { id: string; display_name: string }
export const elderPath = (account: Account) => {
  if (!account.elderId) throw new RequestError(409, '请先创建或绑定老人档案。')
  return `/elders/${encodeURIComponent(account.elderId)}`
}

export const care = {
  async elders() { return (await transport.get<{ items: ElderSummary[] }>('/elders', { params: { size: 100 } })).data.items },
  async createElder(name: string) { return (await transport.post<ElderSummary>('/elders', { display_name: name })).data },
  async redeem(token: string) { return (await transport.post<Account>('/family/invitations/redeem', { token })).data },
  async invite(account: Account, contactId: string, permission: 'self' | 'viewer' | 'manager') {
    return (await transport.post<{ token: string }>(`${elderPath(account)}/family/${contactId}/invite`, { permission })).data.token
  },
  async addContact(account: Account, contact: { name: string; relation: string; phone?: string }) {
    return (await transport.post<{ id: string }>(`${elderPath(account)}/family`, contact)).data.id
  },
  async recordEvent(account: Account, data: { title: string; detail: string; category: string; severity: string; activity_minutes: number }) {
    await transport.post(`${elderPath(account)}/care-events`, data)
  },
}

function profile(value: Person) {
  return { display_name: value.name, age: value.age || null, home: value.home, preferences: value.preferences, care_plan: value.plan }
}

export async function applyCareCommand(account: Account, command: Command, snapshot: Workspace) {
  if (command.type === 'user.toggle') {
    const target = snapshot.users.find(({ id }) => id === command.id)
    if (!target) throw new RequestError(404, '找不到指定账号。')
    await transport.patch(`/admin/users/${encodeURIComponent(target.id)}`, { enabled: !target.enabled })
    return
  }
  const path = elderPath(account)
  switch (command.type) {
    case 'profile': {
      const known = new Set(snapshot.contacts.map((item) => item.id))
      const contacts = command.contacts.map(({ id, name, relation, phone }) => ({ id: known.has(id) ? id : null, name, relation, phone }))
      await transport.put(`${path}/profile`, { ...profile(command.person), contacts })
      return
    }
    case 'reminder.add':
      await transport.post(`${path}/reminders`, { title: command.value.title, kind: command.value.kind, scheduled_time: command.value.time })
      return
    case 'reminder.toggle': {
      const item = snapshot.reminders.find(({ id }) => id === command.id)
      if (!item) throw new RequestError(404, '找不到提醒，请刷新。')
      await transport.put(`${path}/reminders/${item.id}/completion`, { done: !item.done })
      return
    }
    case 'reminder.remove':
      await transport.delete(`${path}/reminders/${command.id}`)
      return
    case 'alert.ack':
      await transport.post(`${path}/alerts/${command.id}/acknowledge`, { resolution: command.resolution })
      return
    case 'memory.add':
      await transport.post(`${path}/memory-candidates`, command.value)
      return
    case 'memory.edit': {
      const { id, title, content, category, status } = command.value
      await transport.patch(`${path}/${status === '待核实' ? 'memory-candidates' : 'memory-facts'}/${id}`, { title, content, category })
      return
    }
    case 'memory.review':
      await transport.post(`${path}/${command.status === '已核实' ? 'memory-candidates' : 'memory-facts'}/${command.id}/${command.status === '已核实' ? 'confirm' : 'revoke'}`)
      return
    case 'memory.remove': {
      const item = snapshot.memories.find(({ id }) => id === command.id)
      await transport.delete(`${path}/${item?.status === '待核实' ? 'memory-candidates' : 'memory-facts'}/${command.id}`)
      return
    }
    case 'preferences':
      await transport.patch(`${path}/preferences`, command.value)
      return
    case 'consent.request':
      await transport.post(`${path}/voice-consents`, { speaker: command.speaker, scope: command.scope, expires: command.expires, relation_id: command.relationId })
      return
    case 'consent.revoke':
      await transport.post(`${path}/voice-consents/${command.id}/revoke`)
      return
    case 'sensor.toggle': {
      const item = snapshot.sensors.find(({ id }) => id === command.id)
      if (!item) throw new RequestError(404, '找不到设备档案。')
      await transport.patch(`${path}/devices/${item.id}`, { name: item.name, kind: item.channel, enabled: !item.enabled })
      return
    }
    default:
      throw new RequestError(501, '该功能在 P1 尚未接入。')
  }
}
