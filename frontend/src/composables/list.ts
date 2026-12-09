import { computed, ref, type Ref, watch } from 'vue'

export interface ListOptions<T> {
  haystack: (row: T) => string
  filter?: (row: T) => string
  sort?: (row: T) => string | number
  size?: number
}

export function useList<T>(source: Ref<T[]>, options: ListOptions<T>) {
  const query = ref('')
  const filter = ref('')
  const descending = ref(false)
  const page = ref(1)
  const size = options.size || 5
  const filtered = computed(() => {
    const key = query.value.trim().toLowerCase()
    const list = source.value.filter((row) => (!key || options.haystack(row).toLowerCase().includes(key)) && (!filter.value || options.filter?.(row) === filter.value))
    return options.sort ? list.sort((a, b) => {
      const x = options.sort!(a)
      const y = options.sort!(b)
      return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'zh-CN')) * (descending.value ? -1 : 1)
    }) : list
  })
  const count = computed(() => filtered.value.length)
  const pages = computed(() => Math.max(1, Math.ceil(count.value / size)))
  const rows = computed(() => filtered.value.slice((page.value - 1) * size, page.value * size))
  watch([query, filter, descending], () => { page.value = 1 })
  watch(pages, (total) => { if (page.value > total) page.value = total })
  return { query, filter, descending, page, pages, rows, count }
}
