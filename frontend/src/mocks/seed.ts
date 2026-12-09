import { demoAccounts } from '../api/errors'
import type { MemoryChange, Role, Workspace } from '../types'
import { professionalSeed } from './knowledge'

export const accounts = demoAccounts

export function seed(): Workspace {
  const recent = (day: number) => {
    const date = new Date()
    date.setDate(date.getDate() - day)
    return (date.getMonth() + 1) + '/' + date.getDate()
  }
  const memoryHistory = (day: number, actor: string, action: MemoryChange['action']): MemoryChange[] => {
    const at = new Date()
    at.setDate(at.getDate() - day)
    return [{ at: at.toISOString(), actor, action }]
  }
  return {
    person: { name: '林阿姨', age: 72, home: '居家照护', preferences: '喜欢听越剧、午后晒太阳，习惯用温水杯。', plan: '上午饮水，中午按家人确认的安排用餐，下午在家散步。每周六与女儿通电话。' },
    contacts: [{ id: 'c1', name: '陈敏', relation: '女儿', phone: '' }, { id: 'c2', name: '陈浩', relation: '儿子', phone: '' }],
    reminders: [
      { id: 'r1', title: '喝一杯温水', time: '08:30', kind: '饮水', done: true },
      { id: 'r2', title: '吃午饭', time: '12:00', kind: '用餐', done: true },
      { id: 'r3', title: '在家活动一会儿', time: '14:30', kind: '活动', done: false },
      { id: 'r4', title: '和女儿通电话', time: '18:00', kind: '日程', done: false },
    ],
    alerts: [
      { id: 'a1', time: '11:42', title: '午间活动待核实', detail: '根据环境事件样例，较长时间未检测到活动。请先向家人核实。', level: '关注', status: '待确认' },
      { id: 'a2', time: '09:05', title: '客厅传感器短时离线', detail: '模拟设备心跳断开后恢复。', level: '信息', status: '已确认', resolution: '已查看模拟恢复记录。' },
      { id: 'a3', time: '昨日 18:10', title: '晚间提醒未确认', detail: '模拟提醒在设定时段内未被标记完成。', level: '关注', status: '已确认', resolution: '家属已核对。' },
    ],
    sensors: [
      { id: 's1', channel: '语音', name: '陪伴麦克风', enabled: false, description: '主动开启后使用。当前没有接入录音设备。' },
      { id: 's2', channel: '摄像头', name: '客厅摄像头', enabled: false, description: '当前没有视频源。支持演示权限开关。' },
      { id: 's3', channel: '环境', name: '客厅活动传感器', enabled: true, description: '可注入模拟环境事件。当前未连接物理传感器。' },
    ],
    sensorEvents: [
      { id: 'se1', title: '环境活动待核对', time: '11:42', channel: '环境', note: '转入人工核实队列。', level: '关注' },
      { id: 'se2', title: '设备心跳恢复', time: '09:12', channel: '环境', note: '短时离线后恢复。', level: '信息' },
      { id: 'se3', title: '语音意图识别样例', time: '08:40', channel: '语音', note: '识别为查询今日安排。', level: '信息' },
      { id: 'se4', title: '环境事件核查', time: '昨日', channel: '环境', note: '主控将模拟活动事件交给安全预警 Agent。', level: '关注' },
    ],
    memories: [
      { id: 'm1', title: '女儿的名字', content: '您的女儿叫陈敏。', author: '陈敏', category: '家庭信息', status: '已核实', history: memoryHistory(4, '陈敏', '已核实') },
      { id: 'm2', title: '喜欢的戏曲', content: '您喜欢听越剧，特别是《梁山伯与祝英台》。', author: '陈敏', category: '个人偏好', status: '已核实', history: memoryHistory(3, '陈敏', '已核实') },
      { id: 'm3', title: '周六的电话', content: '周六傍晚通常会和女儿通电话。', author: '陈浩', category: '家庭信息', status: '已核实', history: memoryHistory(2, '陈浩', '已核实') },
      { id: 'm4', title: '女儿来访', content: '女儿计划周日来家里。', author: '陈敏', category: '家庭信息', status: '待核实', history: memoryHistory(1, '陈敏', '新增') },
      { id: 'm5', title: '午后日常习惯', content: '您常在午后到窗边坐一会儿。', author: '陈敏', category: '生活习惯', status: '已核实', history: memoryHistory(3, '陈敏', '已核实') },
      { id: 'm6', title: '和家人逛花市', content: '以前过年时，您和家人一起去街口逛花市。', author: '陈浩', category: '家庭故事', status: '已核实', history: memoryHistory(2, '陈浩', '已核实') },
    ],
    documents: professionalSeed(),
    chats: [
      { id: 'ch1', time: '10:26', topic: '家庭记忆', question: '我女儿叫什么名字？', answer: '您的女儿叫陈敏。', source: '陈敏已核实' },
      { id: 'ch2', time: '08:40', topic: '今日安排', question: '今天有什么安排？', answer: '今天有饮水、午饭和家中活动的安排。', source: '家属设置的日程' },
      { id: 'ch3', time: '昨日', topic: '日常陪伴', question: '我想听一段越剧。', answer: '您喜欢听越剧。可以请家人帮您找一段熟悉的唱腔。', source: '陈敏已核实' },
    ],
    agents: [
      { id: 'coordinator', name: '主控 Agent', role: '识别意图、分派任务', tool: '意图路由' },
      { id: 'companion', name: '情感陪伴', role: '日常对话与陪伴', tool: '陪伴回复' },
      { id: 'cognition', name: '认知辅助', role: '查询已核实的事实', tool: '检索家庭记忆' },
      { id: 'care', name: '生活照护', role: '查询日程和提醒', tool: '读取家属日程' },
      { id: 'safety', name: '安全预警', role: '标记事件供人工核实', tool: '生成确认任务' },
    ],
    traces: [
      { id: 't1', time: '10:26', title: '询问家庭成员', steps: ['coordinator', 'cognition', 'companion'], sample: true, source: { kind: 'conversation', id: 'ch1' } },
      { id: 't2', time: '08:40', title: '查询今日安排', steps: ['coordinator', 'care', 'companion'], sample: true, source: { kind: 'conversation', id: 'ch2' } },
      { id: 't3', time: '昨日', title: '核查环境事件', steps: ['coordinator', 'safety'], sample: true, source: { kind: 'sensor', id: 'se4' } },
    ],
    datasets: [
      { id: 'ds1', name: '居家陪伴合成样例', count: 120, description: '训练配置示例。仅示意数据集规模。' },
      { id: 'ds2', name: '照护路由合成样例', count: 50, description: '覆盖记忆、提醒和人工核实的目录样例。' },
    ],
    models: [
      { id: 'model1', name: 'Qwen 轻量指令模型', version: '基座候选', description: '用于陪伴对话训练配置预览。' },
      { id: 'model2', name: '照护意图路由', version: '待实现', description: '拟用于任务分类与多 Agent 路由实验。' },
    ],
    runs: [{
      id: 'run-example',
      time: recent(0),
      status: '配置已保存',
      config: { name: '居家陪伴 · LoRA 配置样例', model: 'model1', dataset: 'ds1', method: 'LoRA', rank: 16, learningRate: .0002, epochs: 3 },
    }],
    consents: [{ id: 'vc1', speaker: '陈敏', scope: '家庭问候 · 演示样例', expires: '2099-12-31', status: '已授权' }],
    recordings: [],
    preferences: { retainDays: 30, email: false, appNotice: true, voice: '温和女声', deletionRequested: false, maintenance: false },
    audit: [],
    users: Object.entries(accounts).map(([id, account]) => ({ id: id as Role, name: account.name, enabled: true })),
    trends: [29, 38, 34, 48, 41, 57, 51, 48, 63, 52, 68, 57, 76, 64].map((activity, index) => ({
      date: recent(13 - index), activity, companion: [8, 12, 10, 17, 14, 19, 16, 12, 15, 13, 22, 20, 27, 23][index],
    })),
  }
}
