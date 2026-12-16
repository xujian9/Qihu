import { defineStore } from 'pinia'
import type { ImageTurn } from '../api/experience'
import type { TextTurn } from '../api/personalMemory'
import type { Account } from '../types'

export interface ChatMessage {
  id: string
  question: string
  dialectOriginal?: string
  answer: string
  turn?: TextTurn
  imageTurn?: ImageTurn
  imageUrl?: string
  imageName?: string
  topic?: string
}

let nextMessageSeq = 0
export function createMessageId(): string {
  nextMessageSeq += 1
  return `msg-${Date.now().toString(36)}-${nextMessageSeq}`
}

function sessionKey(account: Account) {
  return account.role === 'elder' && account.id && account.elderId
    ? 'qihu-elder-chat:' + account.id + ':' + account.elderId : ''
}

export const useElderChat = defineStore('elder-chat', {
  state: () => ({
    epoch: -1, key: '', conversation: '', restored: false, messages: [] as ChatMessage[],
  }),
  actions: {
    bind(account: Account, epoch: number) {
      const key = sessionKey(account)
      if (this.key === key && this.epoch === epoch) return
      this.$reset()
      this.key = key
      this.epoch = epoch
      if (key) {
        try { this.conversation = sessionStorage.getItem(key) || '' }
        catch { /* Chat still works in memory when browser storage is unavailable. */ }
      }
      this.restored = Boolean(this.conversation)
    },
    append(message: Omit<ChatMessage, 'id'> & { id?: string }): ChatMessage {
      const entry: ChatMessage = { ...message, id: message.id || createMessageId() }
      this.messages.push(entry)
      return entry
    },
    setConversation(id: string) {
      this.conversation = id
      if (!this.key) return
      try {
        if (id) sessionStorage.setItem(this.key, id)
        else sessionStorage.removeItem(this.key)
      } catch { /* The live conversation remains usable. */ }
    },
    clear() {
      this.setConversation('')
      this.$reset()
    },
  },
})
