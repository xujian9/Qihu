import type { KnowledgeSource, ProfessionalCategory } from '../types'

export const professionalCategories: readonly ProfessionalCategory[] = ['认知障碍', '阿尔茨海默病', '医学科普', '专业照护']

export function isProfessionalSource(source?: KnowledgeSource) {
  if (!source?.name?.trim()) return false
  try {
    const url = new URL(source.url)
    return url.protocol === 'https:' && !url.username && !url.password
  } catch { return false }
}
