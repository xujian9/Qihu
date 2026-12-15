import type { Memory, MemoryCategory } from '../types'

export const memoryCategories = [
  '家庭成员',
  '生活习惯',
  '个人偏好',
  '家庭故事',
  '个人事实',
  '生活事件',
  '兴趣爱好',
  '跟进事项',
  '纠错记录',
] as const

export function memoryCategory(category: MemoryCategory) {
  return category === '家庭信息' ? '家庭成员' : category
}

export function normalizeMemoryText(value: string) {
  return value.normalize('NFKC').trim().replace(/\s+/g, ' ').toLowerCase()
}

export function memoryConflicts(item: Memory, memories: readonly Memory[]) {
  if (item.status === '已撤回') return []
  const title = normalizeMemoryText(item.title)
  const content = normalizeMemoryText(item.content)
  return memories.filter((other) => other.id !== item.id && other.status !== '已撤回' && memoryCategory(other.category) === memoryCategory(item.category)
    && normalizeMemoryText(other.title) === title && normalizeMemoryText(other.content) !== content)
}
