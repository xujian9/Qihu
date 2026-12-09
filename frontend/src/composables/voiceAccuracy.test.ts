import { expect, it } from 'vitest'
import { characterErrorRate } from './voiceAccuracy'

it('按归一化后的字计算替换、删除和插入，不计标点与空白', () => {
  expect(characterErrorRate('我今天，很开心。', '我今天很开心')).toEqual({ errors: 0, referenceLength: 6, rate: 0 })
  expect(characterErrorRate('Ａ公园', 'a花园呀')).toEqual({ errors: 2, referenceLength: 3, rate: 2 / 3 })
  expect(characterErrorRate('去公园', '')).toEqual({ errors: 3, referenceLength: 3, rate: 1 })
  expect(characterErrorRate('。', '园')).toBeUndefined()
})
