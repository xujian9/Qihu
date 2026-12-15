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
function sourceText(kind?: string): string {
  if (kind === 'photo_story') return '照片故事'
  if (kind === 'family_statement') return '家属提交'
  if (kind === 'self_statement') return '本人对话'
  return '手动记录'
}

watch(() => [session.epoch, session.data] as const, refresh, { immediate: true })
onMemoryInvalidation(() => { void refresh() })
</script>

<template>
  <section aria-label="个人记忆时间线" class="memory-timeline-section">
    <h2>个人记忆时间线</h2>
    <p>按时间排列已确认的记忆，家属端仅显示老人明确授权分享的内容。</p>
    <button class="btn secondary" :disabled="loading" @click="refresh">刷新时间线</button>
    <form class="row" @submit.prevent="refresh">
      <input v-model="query" class="field" aria-label="查找已确认的情景" maxlength="80" placeholder="例如：粤剧、公园" />
      <button class="btn secondary" :disabled="loading">查找情景</button>
    </form>
    <p v-if="episodes?.status === 'pending'" role="status">情景分组正在整理，您仍可查看下方时间线。</p>
    <details v-for="group in episodes?.items" :key="group.title" class="record">
      <summary>{{ group.title }} · {{ group.summary }}</summary>
      <article v-for="item in group.sources" :key="item.id">
        <h3>{{ item.title }}</h3><p>{{ item.excerpt }}</p>
        <small>确认于 {{ memoryDate(item.confirmed_at) }}</small>
      </article>
    </details>
    <p v-if="error" class="inline-notice warn" role="alert">{{ error }}</p>
    <p v-else-if="loading" role="status">正在读取记忆时间线…</p>
    <p v-else-if="!rows.length">这里会显示当前有权查看的已确认记忆。</p>
    <article v-for="item in rows" :key="item.id" class="record timeline-item">
      <div class="record-main">
        <div class="timeline-head">
          <span v-if="item.category" class="timeline-pill">{{ item.category }}</span>
          <span class="timeline-pill muted">{{ sourceText(item.source_kind) }}</span>
          <span class="timeline-pill status">{{ item.status === 'revoked' ? '已撤销' : '已确认' }}</span>
        </div>
        <h3>{{ item.title }}</h3>
        <p>{{ item.description }}</p>
        <small>
          {{ item.observed_at ? '记录于 ' + memoryDate(item.observed_at) + ' · ' : '' }}
          确认于 {{ memoryDate(item.confirmed_at) }}
          {{ item.updated_at ? ' · 更新于 ' + memoryDate(item.updated_at) : '' }}
        </small>
      </div>
    </article>
  </section>
</template>

<style scoped>
.timeline-head {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 6px;
}
.timeline-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  background: rgba(140, 90, 60, 0.12);
  color: #6b4228;
}
.timeline-pill.muted {
  background: rgba(120, 110, 100, 0.12);
  color: #5b5248;
}
.timeline-pill.status {
  background: rgba(45, 135, 86, 0.14);
  color: #1f6b43;
}
</style>
