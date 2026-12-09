import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useElderChat } from './elderChat'

describe('useElderChat', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('assigns unique stable message ids that survive middle-item filtering', () => {
    const chat = useElderChat()
    const first = chat.append({ question: '今天天气如何', answer: '晴天' })
    const second = chat.append({ question: '孙子什么时候回来', answer: '周六' })
    const third = chat.append({ question: '晚上吃什么', answer: '清淡些' })

    expect(new Set([first.id, second.id, third.id]).size).toBe(3)

    // Simulate memory invalidation removing the middle personal message.
    chat.messages = chat.messages.filter((entry) => entry.id !== second.id)
    expect(chat.messages.map((entry) => entry.id)).toEqual([first.id, third.id])
  })
})
