import { nextTick, ref } from 'vue'
import { describe, expect, it } from 'vitest'
import { useList } from './list'

describe('列表交互', () => {
  it('支持筛选、排序、分页并在过滤后重置页码', async () => {
    const source = ref([{ title: '活动提醒', state: '待确认', order: 3 }, { title: '温水提醒', state: '已确认', order: 1 }, { title: '午饭提醒', state: '待确认', order: 2 }])
    const list = useList(source, { haystack: (item) => item.title, filter: (item) => item.state, sort: (item) => item.order, size: 1 })
    expect(list.rows.value[0].title).toBe('温水提醒')
    list.page.value = 2
    expect(list.rows.value[0].title).toBe('午饭提醒')
    list.filter.value = '待确认'
    list.descending.value = true
    await nextTick()
    expect(list.page.value).toBe(1)
    expect(list.rows.value[0].title).toBe('活动提醒')
    list.query.value = '未命中'
    await nextTick()
    expect(list.count.value).toBe(0)
    expect(list.pages.value).toBe(1)
  })
})
