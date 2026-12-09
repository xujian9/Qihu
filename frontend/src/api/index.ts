import axios from 'axios'
import type { Dialect } from '../mocks/dialect'
import type { Account, Command, Conversation, RetrievalHit, Role, Workspace } from '../types'
import { applyCareCommand } from './care'
import { demoAccounts, RequestError } from './errors'
import { transport } from './transport'
import { medicalKnowledge } from './medicalKnowledge'

const storageKey = 'qihu-p0-workspace-v2'
export const mockMode = (import.meta.env.VITE_API_MODE || (import.meta.env.MODE === 'p1' ? 'api' : 'mock')) === 'mock'
const pause = () => new Promise<void>((resolve) => setTimeout(resolve, 240))
const researchCommands = new Set(['document.add', 'document.review', 'document.remove', 'run.create', 'run.queue', 'dataset.add'])
const researchByAccount = new Map<string, Workspace>()

let mockRuntimePromise: Promise<{
  seed: typeof import('../mocks/seed').seed
  dialectPreview: typeof import('../mocks/dialect').dialectPreview
  migrateProfessionalWorkspace: typeof import('../mocks/knowledge').migrateProfessionalWorkspace
  respond: typeof import('../mocks/service').respond
  retrieve: typeof import('../mocks/service').retrieve
  runCommand: typeof import('../mocks/service').runCommand
}> | undefined

function loadMockRuntime() {
  if (!mockRuntimePromise) {
    mockRuntimePromise = Promise.all([
      import('../mocks/seed'),
      import('../mocks/dialect'),
      import('../mocks/knowledge'),
      import('../mocks/service'),
    ]).then(([seedMod, dialectMod, knowledgeMod, serviceMod]) => ({
      seed: seedMod.seed,
      dialectPreview: dialectMod.dialectPreview,
      migrateProfessionalWorkspace: knowledgeMod.migrateProfessionalWorkspace,
      respond: serviceMod.respond,
      retrieve: serviceMod.retrieve,
      runCommand: serviceMod.runCommand,
    }))
  }
  return mockRuntimePromise
}

async function research(account: Account) {
  const key = account.id ?? account.role
  if (!researchByAccount.has(key)) {
    const { seed } = await loadMockRuntime()
    researchByAccount.set(key, seed())
  }
  return researchByAccount.get(key)!
}

async function attachResearch(workspace: Workspace, account: Account): Promise<Workspace> {
  if (account.role === 'elder') return workspace
  const { agents, traces, datasets, models, runs } = await research(account)
  return { ...workspace, agents, traces, datasets, models, runs }
}

async function read(): Promise<Workspace> {
  const value = localStorage.getItem(storageKey)
  if (value) return JSON.parse(value) as Workspace
  const { seed, migrateProfessionalWorkspace } = await loadMockRuntime()
  const previous = localStorage.getItem('qihu-p0-workspace-v1')
  return previous ? migrateProfessionalWorkspace(JSON.parse(previous) as Workspace) : seed()
}

function write(data: Workspace) {
  try { localStorage.setItem(storageKey, JSON.stringify(data)) }
  catch { throw new RequestError(507, '本机存储空间不足。请先移除不需要的演示文件。') }
  return data
}

function ensure(data: Workspace, role: Role) {
  if (!data.users.find((user) => user.id === role)?.enabled) throw new RequestError(403, '此演示账号已停用。')
}

export function errorMessage(error: unknown) {
  if (axios.isAxiosError<{ message?: string; error?: { message?: string } }>(error)) {
    return error.response?.data?.error?.message || error.response?.data?.message ||
      (error.code === 'ECONNABORTED' ? '等待时间较长，请稍后重试。' :
        error.response ? '照护服务暂时无法完成请求，请稍后重试。' : '无法连接照护服务，请检查网络。')
  }
  return error instanceof Error ? error.message : '操作失败，请重试。'
}

export const api = {
  async me() { return (await transport.get<Account>('/auth/me')).data },
  async switchDemoRole(role: Exclude<Role, 'admin'>) {
    return (await transport.post<Account>('/auth/demo-switch', { role })).data
  },
  async register(name: string, role: 'family' | 'elder', username: string, password: string) {
    return (await transport.post<Account>('/auth/register', { name, role, username, password })).data
  },
  async logout() { if (!mockMode) await transport.post('/auth/logout') },
  async login(role: Role, username: string, password: string) {
    if (!mockMode) return (await transport.post<Account>('/auth/login', { role, username, password })).data
    await pause()
    ensure(await read(), role)
    return demoAccounts[role]
  },
  async workspace(account: Account): Promise<Workspace> {
    if (!mockMode) {
      const data = (await transport.get<Workspace>('/workspace', { params: { elder_id: account.elderId || undefined } })).data
      return attachResearch(data, account)
    }
    await pause()
    const data = await read()
    ensure(data, account.role)
    return data
  },
  async change(account: Account, command: Command, snapshot: Workspace): Promise<Workspace> {
    if (!mockMode) {
      if (researchCommands.has(command.type)) {
        const { runCommand } = await loadMockRuntime()
        researchByAccount.set(account.id ?? account.role, runCommand(await research(account), account, command))
        return attachResearch(snapshot, account)
      }
      await applyCareCommand(account, command, snapshot)
      return this.workspace(account)
    }
    await pause()
    const { runCommand } = await loadMockRuntime()
    return write(runCommand(await read(), account, command))
  },
  async chat(question: string, account: Account): Promise<{ conversation: Conversation; workspace: Workspace }> {
    if (!mockMode) throw new RequestError(409, '请使用文字陪伴入口。')
    await pause()
    const workspace = await read()
    ensure(workspace, account.role)
    const { respond } = await loadMockRuntime()
    const conversation = respond(workspace, question)
    workspace.chats.unshift(conversation)
    const agent = conversation.topic === '家庭记忆' ? 'cognition' : conversation.topic === '今日安排' ? 'care' : 'companion'
    workspace.traces.unshift({ id: conversation.id, title: conversation.topic, time: conversation.time, steps: agent === 'companion' ? ['coordinator', 'companion'] : ['coordinator', agent, 'companion'], sample: true, source: { kind: 'conversation', id: conversation.id } })
    return { conversation, workspace: write(workspace) }
  },
  async search(query: string, account: Account): Promise<RetrievalHit[]> {
    if (!mockMode) {
      return (await medicalKnowledge.retrieve(query)).items.map((item, order) => ({
        id: item.id, documentId: item.document_id, name: item.title, text: item.text, order: order + 1, matches: 0,
      }))
    }
    await pause()
    const data = await read()
    ensure(data, account.role)
    if (account.role === 'elder') throw new RequestError(403, '老人端不可查询原始知识库。')
    const { retrieve } = await loadMockRuntime()
    return retrieve(data, query)
  },
  async previewDialect(sampleId: string, hint: Dialect | '', account: Account) {
    if (account.role === 'elder') throw new RequestError(403, '请从工作台查看方言样例。')
    await pause()
    if (mockMode) ensure(await read(), account.role)
    const { dialectPreview } = await loadMockRuntime()
    const result = dialectPreview(sampleId, hint)
    if (!result) throw new RequestError(404, '找不到所选方言样例。')
    return result
  },
}
