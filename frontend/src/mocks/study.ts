export const evaluationCases = [
  { id: 'E01', question: '女儿叫什么名字？', reference: '认知辅助', single: '情感陪伴', multiple: '认知辅助', singleDone: false, multipleDone: true, sampleTime: [510, 650] },
  { id: 'E02', question: '今天中午有什么安排？', reference: '生活照护', single: '生活照护', multiple: '生活照护', singleDone: true, multipleDone: true, sampleTime: [390, 550] },
  { id: 'E03', question: '我想女儿了。', reference: '情感陪伴', single: '情感陪伴', multiple: '情感陪伴', singleDone: true, multipleDone: true, sampleTime: [460, 510] },
  { id: 'E04', question: '环境活动事件待核实', reference: '安全预警', single: '生活照护', multiple: '安全预警', singleDone: false, multipleDone: true, sampleTime: [540, 720] },
  { id: 'E05', question: '帮我找找当天安排和记忆来源。', reference: '认知辅助', single: '生活照护', multiple: '生活照护', singleDone: false, multipleDone: false, sampleTime: [600, 840] },
]

export const exampleLoss = [2.92, 2.58, 2.19, 1.92, 1.7, 1.53, 1.4, 1.32, 1.23, 1.17]

export const exampleCompanionUsage = {
  monthlyAllowance: 300,
  months: [114, 162, 132, 198, 171, 210, 192, 228, 204, 246, 225, 264],
}
