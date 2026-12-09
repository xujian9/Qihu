<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { errorMessage } from '../../api'
import { experience } from '../../api/experience'
import { memoryDate } from '../../api/personalMemory'
import { useSession } from '../../stores/session'
import { onMemoryInvalidation } from '../../composables/memoryEvents'

const session = useSession()
const rows = ref<Awaited<ReturnType<typeof experience.timeline>>>([])
const episodes = ref<Awaited<ReturnType<typeof experience.episodes>>>()
const query = ref('')
const loading = ref(false)
const error = ref('')
let request: AbortController | undefined
onBeforeUnmount(() => request?.abort())

async function refresh() {
  request?.abort()
  request = undefined
  const epoch = session.epoch
  const account = session.account
  rows.value = []
  episodes.value = undefined
  error.value = ''
  if (!account?.elderId || !session.memoryOnline) {
    loading.value = false
    return
  }
  const active = new AbortController()
  request = active
  loading.value = true
  try {
    const [timeline, summary] = await Promise.allSettled([
      experience.timeline(account, active.signal), experience.episodes(account, query.value.trim(), active.signal),
    ])
    if (active.signal.aborted || epoch !== session.epoch) return
    if (timeline.status === 'fulfilled') rows.value = timeline.value
    if (summary.status === 'fulfilled') episodes.value = summary.value
    if (timeline.status === 'rejected') error.value = errorMessage(timeline.reason)
    else if (summary.status === 'rejected') error.value = '情景分组暂无法加载。' + errorMessage(summary.reason)
  } catch (reason) {
    if (!active.signal.aborted && epoch === session.epoch) error.value = errorMessage(reason)
  } finally {
    if (request === active) {
      request = undefined
      loading.value = false
    }
  }
}
watch(() => [session.epoch, session.data] as const, refresh, { immediate: true })
onMemoryInvalidation(() => { void refresh() })
</script>

<template>
  <section aria-label="家庭故事与习惯">
    <h2>家庭故事与习惯</h2>
    <p>按记录时间排列。故事发生日期可能不同。</p>
    <button class="btn secondary" :disabled="loading" @click="refresh">刷新故事</button>
    <form class="row" @submit.prevent="refresh">
      <input v-model="query" class="field" aria-label="查找已确认的情景" maxlength="80" placeholder="例如：公园" />
      <button class="btn secondary" :disabled="loading">查找情景</button>
    </form>
    <p v-if="episodes?.status === 'pending'" role="status">故事正在整理，您仍可查看下面的记录。</p>
    <details v-for="group in episodes?.items" :key="group.title" class="record">
      <summary>{{ group.title }} · {{ group.summary }}</summary>
      <article v-for="item in group.sources" :key="item.id">
        <h3>{{ item.title }}</h3><p>{{ item.excerpt }}</p>
        <small>确认于 {{ memoryDate(item.confirmed_at) }}</small>
      </article>
    </details>
    <p v-if="error" class="inline-notice warn" role="alert">{{ error }}</p>
    <p v-else-if="loading" role="status">正在读取已确认的故事…</p>
    <p v-else-if="!rows.length">这里会显示当前有权查看的已确认故事和习惯。</p>
    <article v-for="item in rows" :key="item.id" class="record">
      <div class="record-main"><h3>{{ item.title }}</h3><p>{{ item.description }}</p>
        <small>{{ item.observed_at ? '记录于 ' + memoryDate(item.observed_at) + ' · ' : '' }}确认于 {{ memoryDate(item.confirmed_at) }}</small>
      </div>
    </article>
  </section>
</template>
