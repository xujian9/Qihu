<script setup lang="ts">
import { computed, onScopeDispose, ref, watch } from 'vue'
import { errorMessage } from '../../api'
import { memoryDate, personal } from '../../api/personalMemory'
import { onMemoryInvalidation } from '../../composables/memoryEvents'
import { describeSessionTrace, type SessionTracePage } from '../../domain/sessionTrace'
import { useSession } from '../../stores/session'

const props = defineProps<{ conversationId?: string }>()
const session = useSession()
const view = ref<HTMLDetailsElement>()
const catalog = ref<Awaited<ReturnType<typeof personal.conversations>>>()
const selected = ref('')
const page = ref<SessionTracePage>()
const previous = ref<(string | undefined)[]>([])
const cursor = ref<string>()
const busy = ref(false)
const error = ref('')
const rows = computed(() => (page.value?.items ?? []).map(entry => ({
  id: entry.id, at: entry.at, ...describeSessionTrace(entry),
})))
const hasCurrent = computed(() => catalog.value?.items.some(item => item.id === props.conversationId))
let active: AbortController | undefined

function clear(clearCatalog = true) {
  active?.abort()
  active = undefined
  if (clearCatalog) {
    catalog.value = undefined
    selected.value = ''
  }
  page.value = undefined
  cursor.value = undefined
  previous.value = []
  busy.value = false
  error.value = ''
}

async function load({ listPage, desired = selected.value, next, trail = previous.value }: {
  listPage?: number
  desired?: string
  next?: string
  trail?: (string | undefined)[]
} = {}) {
  const account = session.account
  if (!account?.elderId || !view.value?.open) return
  if (!session.memoryOnline) {
    error.value = '当前权限暂无法核对，请连接后再试。'
    return
  }
  active?.abort()
  const request = new AbortController()
  const { epoch, memoryVersion } = session
  const isCurrent = () => active === request && view.value?.open && session.memoryOnline
    && session.epoch === epoch && session.memoryVersion === memoryVersion
  active = request
  busy.value = true
  error.value = ''
  page.value = undefined
  try {
    if (listPage !== undefined) {
      catalog.value = undefined
      selected.value = ''
      const result = await personal.conversations(account, listPage, request.signal)
      if (!isCurrent()) return
      catalog.value = result
      selected.value = desired && (desired === props.conversationId || result.items.some(item => item.id === desired))
        ? desired : result.items[0]?.id ?? ''
    }
    if (!selected.value) return
    const result = await personal.sessionTraces(account, selected.value, next, request.signal)
    if (isCurrent()) {
      cursor.value = next
      previous.value = trail
      page.value = result
    }
  } catch (reason) {
    if (isCurrent()) {
      // A failed read must not keep potentially stale permissions or choices on screen.
      clear()
      error.value = errorMessage(reason)
    }
  } finally {
    if (active === request) {
      active = undefined
      busy.value = false
    }
  }
}

function nextPage() {
  const next = page.value?.next_cursor
  if (next) void load({ next, trail: [...previous.value, cursor.value] })
}

function back() {
  if (previous.value.length) {
    void load({ next: previous.value.at(-1), trail: previous.value.slice(0, -1) })
  }
}

function selectConversation(event: Event) {
  const id = (event.target as HTMLSelectElement).value
  clear(false)
  selected.value = id
  void load()
}

function changeCatalog(offset: number) {
  if (catalog.value) void load({ listPage: catalog.value.page + offset, desired: '', trail: [] })
}

function refresh() {
  const listPage = catalog.value?.page ?? 1
  const desired = selected.value || props.conversationId
  clear()
  void load({ listPage, desired })
}

function toggle() {
  if (view.value?.open) refresh()
  else clear()
}

watch([() => props.conversationId, () => session.epoch, () => session.account?.elderId], () => {
  clear()
  if (view.value) view.value.open = false
}, { flush: 'sync' })
onMemoryInvalidation(online => {
  if (online && view.value?.open) refresh()
  else {
    clear()
    if (view.value?.open) error.value = '当前权限暂无法核对，请连接后再试。'
  }
})
onScopeDispose(() => clear())
</script>

<template>
  <details ref="view" class="session-trace-history" @toggle="toggle">
    <summary>会话处理记录</summary>
    <p>最多显示近 24 小时的处理摘要。</p>
    <button type="button" class="elder-text" :disabled="busy" @click="refresh">刷新记录</button>
    <template v-if="catalog">
      <label v-if="catalog.items.length || conversationId" class="session-trace-select">
        选择会话
        <select :value="selected" @change="selectConversation">
          <option v-if="conversationId && !hasCurrent" :value="conversationId">当前会话</option>
          <option v-for="(item, index) in catalog.items" :key="item.id" :value="item.id">
            {{ item.id === conversationId ? '当前会话' : '会话 ' + (catalog.total - (catalog.page - 1) * catalog.size - index) }} · {{ memoryDate(item.created_at) }}
          </option>
        </select>
      </label>
      <p v-else-if="!catalog.total">还没有会话。</p>
      <button v-if="catalog.page > 1" type="button" class="elder-text" :disabled="busy" @click="changeCatalog(-1)">更新的会话</button>
      <button v-if="catalog.page * catalog.size < catalog.total" type="button" class="elder-text" :disabled="busy" @click="changeCatalog(1)">更早的会话</button>
    </template>
    <p v-if="busy" role="status">正在读取处理记录…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <template v-else-if="page">
      <p v-if="!rows.length">此会话近 24 小时内没有处理记录。</p>
      <ol v-else aria-label="会话处理摘要">
        <li v-for="entry in rows" :key="entry.id">
          <time :datetime="entry.at">{{ memoryDate(entry.at) }}</time>
          <strong> {{ entry.modality }}</strong>
          <p v-if="entry.authorizationChanged">授权有变化，旧的私人依据已隐藏。</p>
          <ul>
            <li v-for="task in entry.tasks" :key="task.id">
              {{ task.label }}：{{ task.status }}<span v-if="task.evidenceCount">（{{ task.evidenceCount }} 条可查依据）</span>
            </li>
          </ul>
          <p v-for="(notice, index) in entry.errors" :key="index">{{ notice }}</p>
        </li>
      </ol>
      <button v-if="previous.length" type="button" class="elder-text" @click="back">上一页</button>
      <button v-if="page.next_cursor" type="button" class="elder-text" @click="nextPage">下一页</button>
    </template>
  </details>
</template>

<style scoped>
.session-trace-history { margin-block: .5rem; }
.session-trace-history summary { cursor: pointer; padding-block: .4rem; }
.session-trace-select { display: grid; gap: .35rem; margin-block: .5rem; }
.session-trace-select select { min-height: 2.75rem; max-width: 100%; font: inherit; color: inherit; }
.session-trace-history ol, .session-trace-history ul { padding-inline-start: 1.25em; }
.session-trace-history ol > li { margin-block: .5rem; }
</style>
