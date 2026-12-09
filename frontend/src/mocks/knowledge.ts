import type { DocumentEntry, Workspace } from '../types'
import { isProfessionalSource, professionalCategories } from '../domain/knowledge'

export function professionalSeed(): DocumentEntry[] {
  return [
    { id: 'pro-dementia', name: '认知障碍与痴呆概览', category: '认知障碍', updated: '2026-11-22', review: '已通过', reviewer: '演示审核', source: { name: '世界卫生组织（WHO）', url: 'https://www.who.int/en/news-room/fact-sheets/detail/dementia' }, chunks: ['主题摘要：认知障碍与痴呆的基本概念，常见表现对日常功能的影响，以及照护者支持。'] },
    { id: 'pro-alzheimer', name: '阿尔茨海默病概览', category: '阿尔茨海默病', updated: '2026-11-22', review: '已通过', reviewer: '演示审核', source: { name: '美国国家老龄研究所（NIA）', url: 'https://www.nia.nih.gov/health/alzheimers-and-dementia/alzheimers-disease-fact-sheet' }, chunks: ['主题摘要：阿尔茨海默病的常见变化，相关研究与面向患者家庭的照护资源。'] },
    { id: 'pro-communication', name: '认知障碍照护中的沟通', category: '专业照护', updated: '2026-11-22', review: '已通过', reviewer: '演示审核', source: { name: '美国国家老龄研究所（NIA）', url: 'https://www.nia.nih.gov/health/alzheimers-changes-behavior-and-communication/communicating-someone-who-has-alzheimers' }, chunks: ['主题摘要：照护沟通中常见的交流困难，例如找词、理解信息与维持注意力。', '主题摘要：面向照护者的沟通示例，包括放慢交流节奏、为回应留出时间和留意环境干扰。'] },
    { id: 'pro-memory', name: '记忆变化的医学科普资料', category: '医学科普', updated: '2026-11-22', review: '待审核', source: { name: '美国国家老龄研究所（NIA）', url: 'https://order.nia.nih.gov/sites/default/files/2024-08/understanding-memory-loss.pdf' }, chunks: ['主题摘要：记忆变化的科普概览和可与医疗专业人员讨论的问题。'] },
  ]
}

export function migrateProfessionalWorkspace(previous: Workspace): Workspace {
  const documents = previous.documents.filter((item) => professionalCategories.includes(item.category) && isProfessionalSource(item.source)
    && ['待审核', '已通过', '已退回'].includes(item.review))
  return { ...previous, documents: documents.length ? documents : professionalSeed() }
}
