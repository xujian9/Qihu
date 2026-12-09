export const dialectSamples = [
  { id: 'mandarin-01', dialect: '普通话', title: '看看今日安排', transcript: '今天有什么安排？', mandarin: '今天有什么安排？', intent: '查询提醒', sampleConfidence: 98 },
  { id: 'cantonese-01', dialect: '粤语', title: '想喝水', transcript: '我想饮啖水。', mandarin: '我想喝口水。', intent: '饮水提醒', sampleConfidence: 94 },
  { id: 'cantonese-02', dialect: '粤语', title: '想和女儿通话', transcript: '我想同个女倾下偈。', mandarin: '我想和女儿聊一会儿。', intent: '联系家人', sampleConfidence: 89 },
  { id: 'sichuan-01', dialect: '四川话', title: '询问日常安排', transcript: '今天有啥子安排？', mandarin: '今天有什么安排？', intent: '查询提醒', sampleConfidence: 92 },
  { id: 'sichuan-02', dialect: '四川话', title: '想歇一会儿', transcript: '我想歇哈儿。', mandarin: '我想休息一会儿。', intent: '日常陪伴', sampleConfidence: 87 },
] as const

export type DialectSample = typeof dialectSamples[number]
export type Dialect = DialectSample['dialect']

export function dialectPreview(sampleId: string, hint: Dialect | '') {
  const sample = dialectSamples.find((item) => item.id === sampleId)
  if (!sample) return null
  return { sample, hint, hintMatches: hint ? sample.dialect === hint : null, mode: 'fixture' as const }
}
