import type { Memory } from '../types'

type Candidate = Pick<Memory, 'title' | 'content' | 'category'>

export function extractFamilyMemories(text: string): Candidate[] {
  const candidates: Candidate[] = []
  for (const raw of text.match(/[^，,。！？?!；;\n]+[？?]?/g) || []) {
    const content = raw.trim().replace(/^(?:请)?帮我记(?:一下|住)[：:\s]*/, '')
    if (!content || /[？?]|(?:谁|叫什么|几点|何时|什么时候|是否|吗|能不能)|(?:可能|好像|不确定|听说)|(?:药物|剂量|治疗|处方)/.test(content)) continue

    const relative = content.match(/(?:^|[的我她他妈爸姨爷奶])((?:女儿|儿子|孙女|孙子|丈夫|妻子|外孙女|外孙))(?:(?:的)?名字)?(?:叫作?|是)([^\s]+)$/)
    if (relative) {
      candidates.push({ title: relative[1] + '的名字', category: '家庭成员', content })
      continue
    }
    if (/小时候|年轻时|曾经|以前|那一年|有一年|去过/.test(content)) {
      candidates.push({ title: content.slice(0, 25), category: '家庭故事', content })
      continue
    }
    const preference = content.match(/(?:不喜欢|喜欢|爱吃|爱喝|爱听)(.+)$/)
    if (preference) {
      candidates.push({ title: '偏好 · ' + preference[1].trim().slice(0, 40), category: '个人偏好', content })
      continue
    }
    const habit = content.match(/每天(?:早上|中午|下午|晚上)?|每周[一二三四五六日天]?|平时|通常|习惯/)
    if (habit) candidates.push({ title: habit[0] + ' · 生活习惯', category: '生活习惯', content })
  }
  return candidates.slice(0, 6)
}
