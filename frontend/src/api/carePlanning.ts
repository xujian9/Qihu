import type { Account } from '../types'
import { elderPath } from './care'
import { transport } from './transport'

export const activityLabels = {
  activity: '日常活动', water: '饮水', meal: '用餐', rest: '休息与睡眠', family: '和家人联系', cognitive: '认知活动',
} as const
export type Kind = keyof typeof activityLabels
export type PlanAction = 'confirm' | 'pause' | 'resume' | 'cancel'
export type TaskAction = 'start' | 'complete' | 'skip' | 'snooze' | 'fail' | 'retry' | 'reopen' | 'share' | 'unshare'
export type QuietHours = { start: string | null; end: string | null }
export type Schedule = { kind: Kind; start_day: string; at: string; repeat: 'once' | 'daily' | 'weekly'; reminder: boolean }
export type Plan = Schedule & { id: string; title: string; source: 'user' | 'suggestion'; revision: number;
  status: 'awaiting_confirmation' | 'active' | 'paused' | 'cancelled'; trace: { agent: string; action: string }[] }
export type TaskRecord = { plan_id: string; title: string; day: string; status: 'pending' | 'in_progress' | 'completed' | 'skipped' | 'paused' | 'cancelled' | 'failed';
  plan_revision: number; revision: number; shared: boolean }
export type TodayItem = TaskRecord & { at: string; kind: Kind; due: boolean; active: boolean; reminder: boolean; snooze_until?: string | null }
export type Change = { action: string; at: string }
export type Delivery = { state: string; reason: string | null; at: string }
export type CarePush = { public_key: string | null; enabled: boolean; other_device: boolean }
type Page<T> = { items: T[]; total: number; page: number; size: number }
const path = (account: Account) => `${elderPath(account)}/care-planning`

export function shanghaiDate(instant = new Date()) {
  const parts = new Intl.DateTimeFormat('en', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(instant)
  return ['year', 'month', 'day'].map((key) => parts.find((part) => part.type === key)?.value).join('-')
}

export const planning = {
  async plans(account: Account, page = 1, signal?: AbortSignal) {
    return (await transport.get<Page<Plan> & { can_edit: boolean }>(`${path(account)}/plans`, { params: { page }, signal })).data
  },
  async today(account: Account, signal?: AbortSignal) {
    return (await transport.get<{ day: string; items: TodayItem[]; suggestions: Plan[] }>(`${path(account)}/today`, { signal })).data
  },
  async history(account: Account, page = 1, signal?: AbortSignal) {
    return (await transport.get<Page<TaskRecord>>(`${path(account)}/history`, { params: { page }, signal })).data
  },
  async changes(account: Account, id: string, page = 1, signal?: AbortSignal) {
    return (await transport.get<Page<Change>>(`${path(account)}/plans/${id}/changes`, { params: { page }, signal })).data
  },
  async delivery(account: Account, id: string, signal?: AbortSignal) {
    return (await transport.get<Delivery | null>(`${path(account)}/plans/${id}/delivery`, { signal })).data
  },
  async push(account: Account, device: string) {
    return (await transport.get<CarePush>(`${path(account)}/push/${device}`)).data
  },
  async enablePush(account: Account, device: string, value: { endpoint: string; p256dh: string; auth: string }) {
    await transport.put(`${path(account)}/push/${device}`, value)
  },
  async disablePush(account: Account, device: string) {
    await transport.delete(`${path(account)}/push/${device}`)
  },
  async create(account: Account, value: Schedule & { request_key: string; source: Plan['source']; title?: string }) {
    return (await transport.post<Plan>(`${path(account)}/plans`, value)).data
  },
  async edit(account: Account, plan: Plan, value: Schedule & { title: string }) {
    return (await transport.patch<Plan>(`${path(account)}/plans/${plan.id}`, { ...value, revision: plan.revision })).data
  },
  async transition(account: Account, plan: Plan, action: PlanAction) {
    return (await transport.post<Plan>(`${path(account)}/plans/${plan.id}/transition`, { revision: plan.revision, action })).data
  },
  async act(account: Account, task: TaskRecord, action: TaskAction, request_key: string) {
    const { plan_revision, revision } = task
    return (await transport.post<TodayItem>(`${path(account)}/plans/${task.plan_id}/days/${task.day}`,
      { action, request_key, plan_revision, revision })).data
  },
  async quietHours(account: Account, signal?: AbortSignal) {
    return (await transport.get<QuietHours>(`${path(account)}/quiet-hours`, { signal })).data
  },
  async saveQuietHours(account: Account, value: QuietHours) {
    await transport.put(`${path(account)}/quiet-hours`, value)
  },
}

export const taskLabels: Record<TaskRecord['status'], string> = {
  pending: '待完成', in_progress: '进行中', completed: '已完成', skipped: '已跳过', paused: '已暂停', cancelled: '已取消', failed: '未完成，可重试',
}
