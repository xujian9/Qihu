import { defineStore } from 'pinia'
import { api, errorMessage, mockMode } from '../api'
import { care, type ElderSummary } from '../api/care'
import { unauthorized } from '../api/transport'
import { demoAccounts as accounts } from '../api/errors'
import type { Account, Command, Role, Workspace } from '../types'
import { useFeedback } from './feedback'
import { useElderChat } from './elderChat'

const key = 'qihu-p0-account'
function current(): Account | null {
  if (!mockMode) return null
  const saved = sessionStorage.getItem(key)
  if (saved === 'signed-out') return null
  if (saved) {
    try {
      const account = JSON.parse(saved) as Account
      return mockMode && !account.elderId ? { ...account, elderId: accounts[account.role]?.elderId } : account
    }
    catch { return null }
  }
  return mockMode ? accounts.family : null
}

export const useSession = defineStore('session', {
  state: () => ({ account: current(), data: null as Workspace | null, elders: [] as ElderSummary[], restored: mockMode, loading: false, saving: false, pendingReload: false, error: '', epoch: 0, memoryVersion: 0, memoryOnline: true, knowledgeSearches: 0, lastKnowledgeMatches: 0 }),
  actions: {
    async login(role: Role, username = '', password = '') {
      const account = await api.login(role, username, password)
      this.reset(account)
      if (mockMode) sessionStorage.setItem(key, JSON.stringify(account))
      else await this.refreshElders()
    },
    async switchDemoRole(role: Exclude<Role, 'admin'>) {
      this.reset(await api.switchDemoRole(role))
      await this.refreshElders().catch((error) => { this.error = errorMessage(error) })
    },
    reset(account: Account | null) {
      useElderChat().clear()
      this.epoch++
      this.memoryOnline = true
      this.account = account
      this.data = null
      this.elders = []
      this.loading = false
      this.saving = false
      this.pendingReload = false
      this.error = ''
      this.knowledgeSearches = 0
      this.lastKnowledgeMatches = 0
      useFeedback().clear()
    },
    async restore() {
      if (this.restored) return
      this.restored = true
      try { this.account = await api.me(); await this.refreshElders() }
      catch (error) { if (!unauthorized(error)) this.error = errorMessage(error) }
    },
    async refreshElders() {
      if (mockMode || !this.account || this.account.role === 'admin') return
      const epoch = this.epoch
      const elders = await care.elders()
      if (epoch === this.epoch) this.elders = elders
    },
    selectElder(elderId: string) {
      if (!this.account || !this.elders.some((item) => item.id === elderId)) return
      const current = this.elders
      this.reset({ ...this.account, elderId })
      this.elders = current
    },
    async logout() {
      try { await api.logout() } catch (error) { if (!unauthorized(error)) throw error }
      this.reset(null)
      if (mockMode) sessionStorage.setItem(key, 'signed-out')
    },
    recordKnowledgeSearch(matches: number, epoch: number) {
      if (epoch !== this.epoch) return
      this.knowledgeSearches++
      this.lastKnowledgeMatches = matches
    },
    invalidateMemoryView(online: boolean) {
      this.memoryOnline = online
      this.memoryVersion++
      if (this.data) {
        this.data.memories = []
        this.data.familyMemoryMessages = []
        this.data.chats = this.data.chats.filter((entry) => entry.topic !== '家庭记忆')
      }
      const chat = useElderChat()
      chat.messages = chat.messages.filter((entry) => !entry.turn?.private_context && !entry.turn?.evidence.some((item) => item.kind === 'personal'))
    },
    async load(background = false): Promise<string | null> {
      if (!this.account) return '请先登录。'
      if (this.saving || this.loading) {
        if (background) {
          this.pendingReload = true
          return null
        }
        return '已有操作在进行，请稍后再试。'
      }
      const epoch = this.epoch
      const memoryVersion = this.memoryVersion
      this.loading = true
      this.pendingReload = false
      if (!background) this.error = ''
      try {
        const data = await api.workspace(this.account)
        if (this.epoch === epoch && this.memoryVersion === memoryVersion && !this.saving) {
          if (!this.memoryOnline) { data.memories = []; data.familyMemoryMessages = []; data.chats = data.chats.filter((entry) => entry.topic !== '家庭记忆') }
          this.data = data
        }
        return null
      } catch (error) {
        if (!mockMode && unauthorized(error) && this.epoch === epoch) this.reset(null)
        const message = errorMessage(error)
        if (this.epoch === epoch && !background) this.error = message
        return message
      } finally {
        if (this.epoch === epoch) {
          this.loading = false
          const needsRefresh = this.pendingReload || (this.memoryOnline && this.memoryVersion !== memoryVersion)
          this.pendingReload = false
          if (needsRefresh && !this.saving) void this.load(true)
        }
      }
    },
    async change(command: Command, message = '已保存') {
      if (!this.account || !this.data || this.saving) return false
      const epoch = this.epoch
      const memoryVersion = this.memoryVersion
      this.saving = true
      try {
        const data = await api.change(this.account, command, this.data)
        if (this.epoch === epoch && this.memoryVersion === memoryVersion && this.memoryOnline) {
          this.data = data
          useFeedback().show({ kind: 'success', title: message })
        }
        return this.epoch === epoch
      } catch (error) {
        if (!mockMode && unauthorized(error) && this.epoch === epoch) this.reset(null)
        if (this.epoch === epoch) useFeedback().show({ kind: 'error', title: '操作未完成', detail: errorMessage(error) })
        return false
      } finally {
        if (this.epoch === epoch) {
          this.saving = false
          const needsRefresh = this.pendingReload || (this.memoryOnline && this.memoryVersion !== memoryVersion)
          this.pendingReload = false
          if (needsRefresh) void this.load(true)
        }
      }
    },
  },
})
