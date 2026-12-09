import { defineStore } from 'pinia'

interface Notice {
  kind: 'pending' | 'success' | 'error'
  title: string
  detail?: string
  retry?: () => void
}

const timers = new Map<number, ReturnType<typeof setTimeout>>()
let nextId = 0

export const useFeedback = defineStore('feedback', {
  state: () => ({ notices: [] as (Notice & { id: number })[] }),
  actions: {
    show(notice: Notice, id = ++nextId) {
      const index = this.notices.findIndex((item) => item.id === id)
      const value = { ...notice, id }
      if (index >= 0) this.notices[index] = value
      else this.notices.unshift(value)
      if (this.notices.length > 3) this.dismiss(this.notices[3].id)
      clearTimeout(timers.get(id))
      timers.delete(id)
      if (notice.kind === 'success') timers.set(id, setTimeout(() => this.dismiss(id), 4800))
      return id
    },
    dismiss(id: number) {
      clearTimeout(timers.get(id))
      timers.delete(id)
      this.notices = this.notices.filter((item) => item.id !== id)
    },
    clear() {
      this.notices.forEach(({ id }) => clearTimeout(timers.get(id)))
      timers.clear()
      this.notices = []
    },
  },
})
