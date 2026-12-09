import { describe, expect, it } from 'vitest'
import { accounts, seed } from './seed'
import { dialectPreview } from './dialect'
import { migrateProfessionalWorkspace } from './knowledge'
import type { Workspace } from '../types'
import { canRun, consentAvailable, respond, retrieve, runCommand } from './service'

describe('居家照护 P0 模拟接口', () => {
  it('方言回放返回带演示来源的预置转写，并区分提示不匹配与未知样例', () => {
    expect(dialectPreview('cantonese-01', '普通话')).toMatchObject({ mode: 'fixture', hintMatches: false, sample: { dialect: '粤语', mandarin: '我想喝口水。' } })
    expect(dialectPreview('sichuan-01', '')?.hintMatches).toBeNull()
    expect(dialectPreview('sichuan-01', '四川话')?.hintMatches).toBe(true)
    expect(dialectPreview('missing', '')).toBeNull()
  })
  it('新增提醒后在陪伴对话中可查，老人可以确认完成', () => {
    const data = seed()
    runCommand(data, accounts.family, { type: 'reminder.add', value: { title: '给绿植浇水', kind: '活动', time: '16:30' } })
    expect(respond(data, '今天有什么安排？').answer).toContain('16:30 给绿植浇水')
    const reminder = data.reminders.at(-1)!
    runCommand(data, accounts.elder, { type: 'reminder.toggle', id: reminder.id })
    expect(reminder.done).toBe(true)
  })

  it('拒绝无权限角色修改家庭记忆或发起训练', () => {
    const data = seed()
    const command = { type: 'memory.review', id: 'm4', status: '已核实' } as const
    expect(() => runCommand(data, accounts.elder, command)).toThrow('无操作权限')
    expect(canRun('family', { type: 'run.queue', id: 'run' })).toBe(false)
    expect(data.memories.find((item) => item.id === 'm4')?.status).toBe('待核实')
  })

  it('只回答核实后的家庭事实并附来源，撤回立即停止引用', () => {
    const data = seed()
    const ask = '女儿什么时候回来？'
    expect(respond(data, ask).answer).not.toContain('周日')
    runCommand(data, accounts.family, { type: 'memory.review', id: 'm4', status: '已核实' })
    expect(respond(data, ask)).toMatchObject({ answer: '女儿计划周日来家里。', source: '陈敏已核实' })
    runCommand(data, accounts.family, { type: 'memory.review', id: 'm4', status: '已撤回' })
    expect(respond(data, ask).source).toBeUndefined()
  })

  it('更正记忆时重新进入待核实，删除后移除记录', () => {
    const data = seed()
    const memory = { ...data.memories[0], content: '称呼待确认。' }
    runCommand(data, accounts.family, { type: 'memory.edit', value: memory })
    expect(data.memories[0].status).toBe('待核实')
    expect(data.memories[0].history?.[0]).toMatchObject({ action: '更正', actor: accounts.family.name })
    runCommand(data, accounts.family, { type: 'memory.remove', id: memory.id })
    expect(data.memories.some((item) => item.id === memory.id)).toBe(false)
  })

  it('同类同名的候选记忆与已核实内容冲突时暂停核实，撤回旧条目后可重新审核', () => {
    const data = seed()
    runCommand(data, accounts.family, { type: 'memory.add', value: { title: '　女儿的名字 ', content: '女儿叫陈晨。', category: '家庭信息' } })
    const candidate = data.memories[0]
    const verify = { type: 'memory.review', id: candidate.id, status: '已核实' } as const
    expect(() => runCommand(data, accounts.family, verify)).toThrow('与一条已核实记忆的内容不同')
    expect(candidate.status).toBe('待核实')
    runCommand(data, accounts.family, { type: 'memory.review', id: 'm1', status: '已撤回' })
    runCommand(data, accounts.family, verify)
    expect(candidate.history?.map((item) => item.action)).toEqual(['已核实', '新增'])
  })

  it('仅获演示授权的通道可注入事件，人工确认保留处理结果', () => {
    const data = seed()
    expect(() => runCommand(data, accounts.family, { type: 'sensor.sample', channel: '摄像头' })).toThrow('请先启用')
    runCommand(data, accounts.family, { type: 'sensor.sample', channel: '环境', level: '优先' })
    expect(data.sensorEvents[0]).toMatchObject({ channel: '环境', level: '优先' })
    expect(data.traces[0].steps).toEqual(['coordinator', 'safety'])
    expect(data.traces[0].source).toEqual({ kind: 'sensor', id: data.sensorEvents[0].id })
    const alert = data.alerts[0]
    expect(alert.status).toBe('待确认')
    runCommand(data, accounts.family, { type: 'alert.ack', id: alert.id, resolution: '已由家属核实。' })
    expect(alert).toMatchObject({ status: '已确认', resolution: '已由家属核实。' })
  })

  it('管理员登记专业来源后需审核，退回即停止检索', () => {
    const data = seed()
    const command = { type: 'document.add', name: '专业照护样例.md', category: '专业照护', source: { name: '示例来源', url: 'https://example.org/care' }, professionalOnly: true, text: '模拟照护词。\n\n这是第二段。' } as const
    expect(() => runCommand(data, accounts.family, command)).toThrow('无操作权限')
    expect(() => runCommand(data, accounts.admin, { ...command, professionalOnly: false })).toThrow('专业资料分类')
    expect(() => runCommand(data, accounts.admin, { ...command, source: { name: '来源', url: 'javascript:alert(1)' } })).toThrow('HTTPS')
    runCommand(data, accounts.admin, command)
    const document = data.documents[0]
    expect(document.chunks).toEqual(['模拟照护词。', '这是第二段。'])
    expect(retrieve(data, '模拟照护词')).toHaveLength(0)
    runCommand(data, accounts.admin, { type: 'document.review', id: document.id, status: '已通过', note: '本机流程验证' })
    expect(retrieve(data, '模拟照护词')[0]).toMatchObject({ name: command.name, order: 1, documentId: document.id })
    runCommand(data, accounts.admin, { type: 'document.review', id: document.id, status: '已退回', note: '需要补充来源' })
    expect(retrieve(data, '模拟照护词')).toHaveLength(0)
  })

  it('升级旧缓存时，家庭资料留在旧缓存，当前专业检索和家庭记忆独立', () => {
    const previous = { ...seed(), documents: [{ id: 'old', name: '家庭资料', category: '生活偏好', indexing: '模拟索引', chunks: ['紫藤家庭故事'] }] } as unknown as Workspace
    const upgraded = migrateProfessionalWorkspace(previous)
    expect(upgraded.memories).toBe(previous.memories)
    expect(previous.documents[0].id).toBe('old')
    expect(upgraded.documents).toHaveLength(4)
    expect(retrieve(upgraded, '紫藤家庭故事')).toEqual([])
  })

  it('家属自然语言只生成待确认记忆，保留对话来源并避免同句重复', () => {
    const data = seed()
    const input = { type: 'memory.capture', text: '林阿姨的孙女叫林小雨。她每天早上散步。她喜欢玉兰。年轻时去过海边。孙女叫什么？' } as const
    expect(() => runCommand(data, accounts.elder, input)).toThrow('无操作权限')
    runCommand(data, accounts.family, input)
    const message = data.familyMemoryMessages![0]
    const extracted = data.memories.filter((item) => item.messageId === message.id)
    expect(extracted.map((item) => item.category)).toEqual(['家庭故事', '个人偏好', '生活习惯', '家庭成员'])
    expect(extracted.every((item) => item.status === '待核实')).toBe(true)
    expect(respond(data, '我孙女叫什么名字？').answer).not.toContain('林小雨')
    const relative = extracted[3]
    runCommand(data, accounts.family, { type: 'memory.review', id: relative.id, status: '已核实' })
    expect(respond(data, '我孙女叫什么名字？').answer).toContain('林小雨')
    runCommand(data, accounts.family, input)
    expect(data.memories.filter((item) => item.title === '孙女的名字')).toHaveLength(1)
    expect(retrieve(data, '林小雨')).toHaveLength(0)
  })

  it('声音申请保持待授权，授权过期或撤销即不可用', () => {
    const data = seed()
    expect(consentAvailable(data, 'vc1', new Date('2100-01-01'))).toBe(false)
    expect(consentAvailable(data, 'vc1')).toBe(true)
    runCommand(data, accounts.family, { type: 'consent.revoke', id: 'vc1' })
    expect(consentAvailable(data, 'vc1')).toBe(false)
    runCommand(data, accounts.family, { type: 'consent.request', speaker: '陈浩', scope: '问候', expires: '2099-12-31' })
    expect(data.consents[0].status).toBe('待授权')
    expect(consentAvailable(data, data.consents[0].id)).toBe(false)
  })

  it('训练配置只可保存或标记待执行，不生成结果', () => {
    const data = seed()
    const config = { name: 'QLoRA 演示', model: 'model1', dataset: 'ds1', method: 'QLoRA', rank: 16, learningRate: .0002, epochs: 3 } as const
    expect(() => runCommand(data, accounts.admin, { type: 'run.create', config: { ...config, rank: 0 } })).toThrow('参数范围')
    runCommand(data, accounts.admin, { type: 'run.create', config })
    const task = data.runs[0]
    expect(task.status).toBe('配置已保存')
    runCommand(data, accounts.admin, { type: 'run.queue', id: task.id })
    expect(task.status).toBe('待执行')
    expect(task).not.toHaveProperty('score')
  })

  it('急症和药物问题进入人工求助路径', () => {
    const data = seed()
    expect(respond(data, '我胸痛，需要帮助。').topic).toBe('联系家人')
    expect(respond(data, '这种药吃几片？').topic).toBe('人工核实')
  })
})
