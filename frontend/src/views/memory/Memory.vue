<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { BookHeart, Brain, CheckCircle2, ChevronRight, History, MessageCircle, Plus, Search, ShieldAlert } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Modal from '../../components/common/Modal.vue'
import Tag from '../../components/common/Tag.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import Pager from '../../components/common/Pager.vue'
import ListControls from '../../components/common/ListControls.vue'
import FamilyMemoryChat from './FamilyMemoryChat.vue'
import MemoryEpisodes from '../../components/common/MemoryEpisodes.vue'
import { errorMessage, mockMode } from '../../api'
import { memoryDate, personal, type PersonalRecord } from '../../api/personalMemory'
import { useList } from '../../composables/list'
import { onMemoryInvalidation } from '../../composables/memoryEvents'
import { memoryCategories, memoryCategory, memoryConflicts, normalizeMemoryText } from '../../domain/memory'
import { useSession } from '../../stores/session'
import type { KnowledgeState, Memory, MemoryCategory } from '../../types'

const session = useSession()
const data = computed(() => session.data!)
const source = computed(() => data.value.memories)
const categoryFilter = ref<MemoryCategory | ''>('')
const categorized = computed(() => categoryFilter.value ? source.value.filter((item) => memoryCategory(item.category) === categoryFilter.value) : source.value)
const { query, filter, descending, page, pages, rows, count } = useList(categorized, {
  haystack: (item) => [item.title, item.content, item.author, memoryCategory(item.category)].join(' '),
  filter: (item) => item.status,
  sort: (item) => item.title,
})
watch(categoryFilter, () => { page.value = 1 })
const draft = ref<Memory>()
const chatOpen = ref(false)
const removing = ref<Memory>()
const detail = ref<{ id: string; match?: string }>()
const term = ref('')
const requested = ref('')
const serverHits = ref<PersonalRecord[]>([])
const searchError = ref('')
const searching = ref(false)
let searchVersion = 0
const verified = computed(() => source.value.filter((item) => item.status === '已核实'))
const conflicts = computed(() => new Map(source.value.map((item) => [item.id, memoryConflicts(item, source.value)])))
const conflictCount = computed(() => [...conflicts.value.values()].filter((matches) => matches.length > 0).length)
const detailItem = computed(() => source.value.find((item) => item.id === detail.value?.id))
const detailMessage = computed(() => data.value.familyMemoryMessages?.find((item) => item.id === detailItem.value?.messageId))
const detailConflicts = computed(() => conflicts.value.get(detailItem.value?.id || '') || [])
const hits = computed(() => requested.value ? verified.value.flatMap((item) => {
  if (normalizeMemoryText(item.title).includes(requested.value)) return [{ item, match: '标题' }]
  if (normalizeMemoryText(item.content).includes(requested.value)) return [{ item, match: '内容' }]
  return []
}) : [])
async function searchMemory() {
  if (!session.memoryOnline) return
  const account = session.account
  const epoch = session.epoch
  const text = term.value.trim()
  const version = ++searchVersion
  requested.value = mockMode ? normalizeMemoryText(text) : text
  if (mockMode || !account) return
  searching.value = true
  searchError.value = ''
  serverHits.value = []
  try {
    const rows = await personal.search(account, text)
    if (session.epoch === epoch && version === searchVersion) serverHits.value = rows
  } catch (reason) {
    if (session.epoch === epoch && version === searchVersion) searchError.value = errorMessage(reason)
  } finally {
    if (version === searchVersion) searching.value = false
  }
}
function clearResults() {
  searchVersion++
  searching.value = false
  requested.value = ''
  serverHits.value = []
  searchError.value = ''
  detail.value = undefined
}
onMemoryInvalidation(() => { clearResults(); draft.value = undefined; removing.value = undefined })
watch(() => session.epoch, () => { clearResults(); chatOpen.value = false; draft.value = undefined; removing.value = undefined })
function refreshShares() {
  if (mockMode) return
  clearResults()
  void session.load(true)
}
onMounted(() => window.addEventListener('focus', refreshShares))
onUnmounted(() => {
  searchVersion++
  window.removeEventListener('focus', refreshShares)
})
const timeline = computed(() => source.value.flatMap((item) =>
  (item.history || []).map((change, index) => ({ ...change, title: item.title, memoryId: item.id, key: item.id + ':' + index })),
).sort((a, b) => b.at.localeCompare(a.at)).slice(0, 6))
const citations = computed(() => data.value.chats.filter((item) => item.topic === '家庭记忆' && item.source).slice(0, 4))
const metrics = computed(() => [
  { label: '已核实', value: verified.value.length, icon: CheckCircle2, status: '已核实' as const },
  { label: '待核实', value: source.value.filter((item) => item.status === '待核实').length, icon: History, status: '待核实' as const },
  { label: '疑似冲突条目', value: conflictCount.value, icon: ShieldAlert, status: '' as const },
])
const tones = { 已核实: 'ok', 待核实: 'warn', 已撤回: 'neutral' } as const
const timelineDate = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit' })

function cannotVerify(id: string) {
  return conflicts.value.get(id)?.some((item) => item.status === '已核实')
}
function edit(item?: Memory) {
  draft.value = item ? { ...item, category: memoryCategory(item.category) } : { id: '', title: '', content: '', author: '', category: '家庭成员', status: '待核实' }
}
async function save() {
  if (!draft.value) return
  const { id, title, content, category } = draft.value
  if (await session.change(id ? { type: 'memory.edit', value: draft.value } : { type: 'memory.add', value: { title, content, category } }, '记忆已保存，等待家属核实')) draft.value = undefined
}
async function review(item: Memory, status: KnowledgeState) {
  await session.change({ type: 'memory.review', id: item.id, status }, status === '已核实' ? '记忆已核实，老人端可查看' : '记忆已撤回')
}
async function remove() {
  if (removing.value && await session.change({ type: 'memory.remove', id: removing.value.id }, '记忆已移除')) removing.value = undefined
}
</script>

<template>
  <div>
    <PageHeader title="个人长期记忆管理" description="管理家庭成员、生活习惯、个人喜好与家庭故事。">
      <button class="btn secondary" @click="edit()"><Plus :size="18" />手动新增</button>
      <button v-if="mockMode || (session.account?.role === 'family' && session.account.elderId)" class="btn primary" @click="chatOpen = true"><MessageCircle :size="18" />和 AI 说家里的事</button>
    </PageHeader>
    <div class="stack">
      <Panel v-if="!mockMode && session.account?.elderId" title="已共享的情景记忆">
        <MemoryEpisodes :key="session.epoch" />
      </Panel>
      <div class="memory-overview">
        <div class="memory-source"><span class="icon-box"><Brain :size="22" /></span><div><strong>家庭记忆库</strong><p>{{ mockMode ? '本机演示 · 家属确认后可用' : '展示您提交的候选和老人分享的记忆' }}</p></div></div>
        <button
          v-for="item in metrics"
          :key="item.label"
          type="button"
          class="memory-stat"
          :class="{ 'is-filterable': Boolean(item.status), 'is-active': Boolean(item.status) && filter === item.status }"
          :disabled="!item.status"
          @click="item.status && (filter = filter === item.status ? '' : item.status, page = 1)"
        >
          <small><component :is="item.icon" :size="15" />{{ item.label }}</small>
          <strong>{{ item.value }}</strong>
        </button>
      </div>

      <div class="dashboard-grid memory-workspace">
        <Panel title="家庭知识卡片" description="候选由老人本人确认，已分享的记忆可在此查看。">
          <ListControls v-model:query="query" v-model:filter="filter" v-model:descending="descending" :filters="['待核实', '已核实', '已撤回']" placeholder="搜索标题、内容或来源" sortable>
            <select v-model="categoryFilter" class="select-sm" aria-label="记忆分类"><option value="">全部类型</option><option v-for="category in memoryCategories" :key="category">{{ category }}</option></select>
          </ListControls>
          <div v-if="rows.length" class="memory-cards">
            <article v-for="item in rows" :key="item.id" class="memory-card">
              <div class="memory-card-head"><span>{{ memoryCategory(item.category) }}</span><Tag :tone="tones[item.status]" dot>{{ item.status }}</Tag></div>
              <h3><button type="button" class="memory-card-title" @click="detail = { id: item.id }">{{ item.title }}<ChevronRight :size="15" /></button></h3>
              <p class="memory-content">{{ item.content }}</p>
              <p class="memory-source-label">{{ item.messageId ? '来源 · 家属对话 · ' : '来源 · ' }}{{ item.author }}</p>
              <p v-if="conflicts.get(item.id)?.length" class="memory-conflict"><ShieldAlert :size="15" />{{ cannotVerify(item.id) && item.status === '待核实' ? '与已核实记忆冲突，请先更正或撤回冲突条目' : '存在同名且内容不同的条目' }}</p>
              <div class="memory-card-actions">
                <button v-if="mockMode && item.status === '待核实'" type="button" class="link-text" :disabled="session.saving || cannotVerify(item.id)" @click="review(item, '已核实')">核实</button>
                <button v-if="mockMode && item.status === '已核实'" type="button" class="link-text" :disabled="session.saving" @click="review(item, '已撤回')">撤回</button>
                <button v-if="mockMode || item.status === '待核实'" type="button" class="link-text" @click="edit(item)">更正</button>
                <button v-if="mockMode || item.status === '待核实'" type="button" class="link-text danger-link" @click="removing = item">删除</button>
              </div>
            </article>
          </div>
          <EmptyState v-else title="没有匹配的记忆条目" detail="试试其他关键词或清除筛选。" />
          <Pager v-model="page" :count="count" :pages="pages" />
        </Panel>

        <div class="stack">
          <Panel title="查找共享记忆" :description="mockMode ? '演示关键词匹配' : '只能查到老人本人确认并分享给您的记忆。'">
            <form class="row" :aria-busy="searching" @submit.prevent="searchMemory"><input v-model="term" class="field flex-1 min-w-0" aria-label="记忆关键词" placeholder="例如：女儿" maxlength="80" required /><button class="btn primary" :disabled="searching || term.trim().length < (mockMode ? 1 : 2)"><Search :size="16" />{{ searching ? '查找中' : '查找' }}</button></form>
            <p v-if="searchError" class="inline-notice risk" role="alert">{{ searchError }}</p>
            <p v-if="searching" class="retrieval-count" role="status">正在查找已共享的记忆…</p>
            <p v-else-if="requested && !searchError" class="retrieval-count" role="status">“{{ requested }}” 命中 {{ mockMode ? hits.length : serverHits.length }} 条记忆</p>
            <article v-for="item in serverHits" :key="item.id" class="record"><div class="record-main"><strong>{{ item.title }}</strong><p>{{ item.content }}</p><small v-if="item.confirmed_at">本人确认于 {{ memoryDate(item.confirmed_at) }}</small></div></article>
            <button v-for="{ item, match } in hits" :key="item.id" type="button" class="record record-button task-choice" @click="detail = { id: item.id, match }">
              <span class="icon-box"><BookHeart :size="17" /></span><span class="record-main"><strong>{{ item.title }}</strong><small>匹配{{ match }} · 来源 {{ item.author }}</small></span><ChevronRight :size="17" />
            </button>
            <EmptyState v-if="requested && !searching && !searchError && !(mockMode ? hits.length : serverHits.length)" title="没有匹配的已核实记忆" detail="可尝试更短的关键词。" />
          </Panel>

          <Panel title="记忆时间线" description="新增、更正与核实的最近记录">
            <ol v-if="timeline.length" class="care-timeline" aria-label="记忆变更记录">
              <li v-for="item in timeline" :key="item.key">
                <span class="icon-box"><History :size="16" /></span>
                <div class="timeline-copy"><small><time :datetime="item.at">{{ timelineDate.format(new Date(item.at)) }}</time> · {{ item.actor }}</small>
                  <button type="button" class="memory-card-title" @click="detail = { id: item.memoryId }">{{ item.title }}<ChevronRight :size="14" /></button></div>
                <Tag :tone="item.action === '已核实' ? 'ok' : 'neutral'">{{ item.action }}</Tag>
              </li>
            </ol>
            <ol v-else-if="citations.length" class="care-timeline" aria-label="较早的对话引用">
              <li v-for="item in citations" :key="item.id"><span class="icon-box"><BookHeart :size="16" /></span>
                <div class="timeline-copy"><small>{{ item.time }} · {{ item.source }}</small><strong>{{ item.question }}</strong><p>{{ item.answer }}</p></div><Tag>对话引用</Tag>
              </li>
            </ol>
            <EmptyState v-else title="暂未记录变更时间" detail="新增或更正记忆后，变更会出现在这里。" />
          </Panel>

          <Panel title="最近对话" description="查看陪伴回答及其标注来源">
            <div v-for="item in data.chats.slice(0, 4)" :key="item.id" class="record"><div class="record-main"><strong>{{ item.question }}</strong><p>{{ item.answer }}</p><small>{{ item.source || item.topic }} · {{ item.time }}</small></div></div>
            <EmptyState v-if="!data.chats.length" title="还没有对话" />
          </Panel>
        </div>
      </div>
    </div>

    <FamilyMemoryChat v-if="chatOpen" @close="chatOpen = false" @inspect="chatOpen = false; detail = { id: $event }" />
    <Modal v-if="detailItem" :title="detail?.match ? '记忆检索详情' : '家庭记忆详情'" @close="detail = undefined">
      <section class="surface-block memory-detail"><h3>{{ detailItem.title }}</h3><p>{{ detailItem.content }}</p></section>
      <dl class="kv-list">
        <div><dt>来源记录人</dt><dd>{{ detailItem.author }}</dd></div><div><dt>分类</dt><dd>{{ memoryCategory(detailItem.category) }}</dd></div>
        <div v-if="detailItem.sourceAt"><dt>记录时间</dt><dd>{{ memoryDate(detailItem.sourceAt) }}</dd></div>
        <div><dt>可信状态</dt><dd><Tag :tone="tones[detailItem.status]">{{ detailItem.status }}</Tag></dd></div>
        <div v-if="detail?.match"><dt>命中依据</dt><dd>{{ detail.match }}包含“{{ requested }}”</dd></div>
        <div><dt>冲突检测</dt><dd>{{ detailConflicts.length ? detailConflicts.length + ' 条同类同名记录内容不同' : '未发现同类同名冲突' }}</dd></div>
      </dl>
      <div v-if="detailMessage" class="surface-block memory-detail"><strong>家属对话原话</strong><p>{{ detailMessage.text }}</p></div>
      <div v-if="detailItem.sourceExcerpt" class="surface-block memory-detail"><strong>您提交的原话</strong><p>{{ detailItem.sourceExcerpt }}</p></div>
      <div v-for="item in detailConflicts" :key="item.id" class="surface-block memory-detail"><div class="row"><ShieldAlert :size="17" /><strong>{{ item.author }} · {{ item.status }}</strong></div><p>{{ item.content }}</p></div>
      <div v-if="detailItem.status === '待核实'" class="row"><button v-if="mockMode" type="button" class="btn primary small" :disabled="session.saving || cannotVerify(detailItem.id)" @click="review(detailItem, '已核实')">确认这条记忆</button><button type="button" class="btn secondary small" @click="edit(detailItem); detail = undefined">修改内容</button></div>
    </Modal>
    <Modal v-if="draft" :title="draft.id ? '更正家庭记忆' : '新增家庭记忆'" submit="提交核实" :busy="session.saving" @close="draft = undefined" @submit="save">
      <label>标题<input v-model="draft.title" required maxlength="60" /></label><label>类型<select v-model="draft.category"><option v-for="category in memoryCategories" :key="category">{{ category }}</option></select></label><label>内容<textarea v-model="draft.content" rows="3" required maxlength="500"></textarea></label>
    </Modal>
    <Modal v-if="removing" title="删除家庭记忆" submit="确认删除" :busy="session.saving" @close="removing = undefined" @submit="remove"><p>「{{ removing.title }}」将从家庭记忆列表和后续检索中删除。</p></Modal>
  </div>
</template>
