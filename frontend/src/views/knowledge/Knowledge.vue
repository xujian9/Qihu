<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowUpRight, Database, FileText, Search, ShieldCheck, Upload } from 'lucide-vue-next'
import { ElSkeleton, ElSkeletonItem } from 'element-plus'
import Panel from '../../components/common/Panel.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import Modal from '../../components/common/Modal.vue'
import ListControls from '../../components/common/ListControls.vue'
import Pager from '../../components/common/Pager.vue'
import Tag from '../../components/common/Tag.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import ProcessSteps from '../../components/common/ProcessSteps.vue'
import KnowledgePreview from './KnowledgePreview.vue'
import TextExcerpt from './TextExcerpt.vue'
import { useList } from '../../composables/list'
import { useSession } from '../../stores/session'
import { api, errorMessage } from '../../api'
import { isProfessionalSource, professionalCategories } from '../../domain/knowledge'
import type { DocumentEntry, DocumentReview, ProfessionalCategory, RetrievalHit } from '../../types'

const session = useSession()
const data = computed(() => session.data!)
const admin = computed(() => session.account?.role === 'admin')
const documents = computed(() => data.value.documents.filter((item) => professionalCategories.includes(item.category) && isProfessionalSource(item.source)))
const visible = computed(() => admin.value ? documents.value : documents.value.filter((item) => item.review === '已通过'))
const { query, filter, descending, page, pages, rows, count } = useList(visible, {
  haystack: (item) => [item.name, item.category, item.source.name].join(' '), filter: (item) => item.review, sort: (item) => item.name,
})
const tones = { 已通过: 'ok', 待审核: 'warn', 已退回: 'risk' } as const
const selected = ref<{ documentId?: string; result?: RetrievalHit; term?: string }>()
const selectedDocument = computed(() => visible.value.find((item) => item.id === selected.value?.documentId))
const remove = ref<DocumentEntry>()
const review = ref<{ item: DocumentEntry; status: Exclude<DocumentReview, '待审核'>; note: string }>()
const upload = ref(false)
const kind = ref<ProfessionalCategory>('认知障碍')
const sourceName = ref('')
const sourceUrl = ref('')
const publicOnly = ref(false)
const file = ref<File>()
const importSteps = ['读取文本', '登记待审核'] as const
const imported = ref<DocumentEntry>()
const importCompleted = ref(0)
const importActive = ref<number>()
const importFailed = ref<number>()
const importError = ref('')
const question = ref('')
const lastQuery = ref('')
const loading = ref(false)
const matches = ref<RetrievalHit[]>([])
const searchError = ref('')
let searchVersion = 0
const updates = computed(() => data.value.audit.filter((item) => item.action.includes('专业知识文档')))
const examples = computed(() => ['认知障碍', '阿尔茨海默病', '照护沟通'].filter((term) =>
  visible.value.some((item) => item.review === '已通过' && item.chunks.some((text) => text.includes(term))),
))
const approved = computed(() => documents.value.filter((item) => item.review === '已通过').length)
const metrics = computed(() => [
  { title: '专业文档', value: visible.value.length, icon: FileText },
  { title: '已通过', value: approved.value, icon: ShieldCheck },
  admin.value
    ? { title: '待审核', value: documents.value.filter((item) => item.review === '待审核').length, icon: Database }
    : { title: '资料来源', value: new Set(visible.value.map((item) => item.source.name)).size, icon: Database },
])

function openResult(result: RetrievalHit) {
  const document = visible.value.find((item) => result.documentId ? item.id === result.documentId : result.id === item.id + '-' + (result.order - 1))
  const sameExcerpt = document?.chunks[result.order - 1] === result.text
  selected.value = { documentId: sameExcerpt ? document?.id : undefined, result, term: lastQuery.value }
}

function openUpload() {
  file.value = undefined
  kind.value = '认知障碍'
  sourceName.value = ''
  sourceUrl.value = ''
  publicOnly.value = false
  imported.value = undefined
  importCompleted.value = 0
  importFailed.value = undefined
  importError.value = ''
  upload.value = true
}

async function submit() {
  if (importActive.value !== undefined || session.saving || session.loading || importCompleted.value === importSteps.length) return
  const current = file.value
  const source = { name: sourceName.value.trim(), url: sourceUrl.value.trim() }
  importCompleted.value = 0
  importFailed.value = undefined
  importError.value = ''
  if (!current || !/\.(md|txt)$/i.test(current.name) || current.size > 100_000) {
    importFailed.value = 0
    importError.value = '请选择 100 KB 以内的 TXT 或 Markdown。'
    return
  }
  if (!isProfessionalSource(source) || !publicOnly.value) {
    importFailed.value = 0
    importError.value = '请填写资料来源和 HTTPS 链接，并确认内容适合专业知识库。'
    return
  }
  const previous = new Set(documents.value.map((item) => item.id))
  importActive.value = 0
  try {
    const text = (await current.text()).trim()
    importCompleted.value = 1
    importActive.value = 1
    if (!text) {
      importFailed.value = 1
      importError.value = '文档没有正文。'
      return
    }
    const ok = await session.change({ type: 'document.add', name: current.name, category: kind.value, source, text, professionalOnly: publicOnly.value }, '已登记专业文档，等待审核')
    if (!ok) {
      importFailed.value = 1
      importError.value = '无法保存文档，请检查资料后重试。'
      return
    }
    imported.value = documents.value.find((item) => !previous.has(item.id) && item.name === current.name)
    importCompleted.value = importSteps.length
  } catch {
    importFailed.value = importCompleted.value
    importError.value = '无法读取文档，请更换文件或重试。'
  } finally { importActive.value = undefined }
}

async function search(term = question.value) {
  const keyword = term.trim()
  if (!session.account || !keyword || loading.value) return
  loading.value = true
  const version = ++searchVersion
  const epoch = session.epoch
  lastQuery.value = keyword
  searchError.value = ''
  matches.value = []
  try {
    const result = await api.search(keyword, session.account)
    if (version === searchVersion && epoch === session.epoch) {
      matches.value = result
      session.recordKnowledgeSearch(result.length, epoch)
    }
  } catch (reason) {
    if (version === searchVersion) searchError.value = errorMessage(reason)
  } finally {
    if (version === searchVersion) loading.value = false
  }
}

function invalidateResults() {
  searchVersion++
  loading.value = false
  matches.value = []
  lastQuery.value = ''
  searchError.value = ''
}

async function saveReview() {
  if (!review.value) return
  const { item, status, note } = review.value
  if (await session.change({ type: 'document.review', id: item.id, status, note }, '专业文档审核已保存')) {
    review.value = undefined
    invalidateResults()
  }
}

async function drop() {
  if (remove.value && await session.change({ type: 'document.remove', id: remove.value.id }, '专业文档已移除')) {
    remove.value = undefined
    invalidateResults()
  }
}
</script>

<template>
  <div>
    <PageHeader title="专业 RAG 知识库" description="演示样例 · 认知障碍、阿尔茨海默病、医学科普与专业照护资料。">
      <button v-if="admin" class="btn primary" @click="openUpload"><Upload :size="18" />登记专业文档</button>
    </PageHeader>
    <div class="stack">
      <!-- 3-Column Knowledge KPI Strip -->
      <section class="kpi-strip cols-3" aria-label="专业知识库概览">
        <div v-for="item in metrics" :key="item.title" class="kpi-cell">
          <div class="kpi-head"><span>{{ item.title }}</span><component :is="item.icon" :size="16" class="kpi-icon" /></div>
          <div class="kpi-num"><strong><AnimatedNumber :value="item.value" /></strong><small>{{ item.title === '资料来源' ? '个机构' : '份' }}</small></div>
          <div class="kpi-foot"><span>{{ item.title === '已通过' ? '已纳入检索引用范围' : item.title === '资料来源' ? '权威医学与照护指南' : '专业照护与科普文档' }}</span></div>
        </div>
      </section>
      <div class="dashboard-grid rag-workbench" :class="{ 'rag-public': !admin }">
        <Panel title="检索测试" description="在演示样例中按关键词查找片段。">
          <template #actions><Tag tone="info" dot>本机模拟检索</Tag></template>
          <form class="rag-search" @submit.prevent="search()"><input v-model="question" class="field" aria-label="检索词" placeholder="例如：照护沟通" maxlength="80" required /><button class="btn primary" :disabled="loading || !question.trim()"><Search :size="16" />{{ loading ? '检索中…' : '检索' }}</button></form>
          <div v-if="examples.length && !lastQuery" class="rag-examples"><span>示例关键词</span><button v-for="term in examples" :key="term" type="button" class="btn secondary small" @click="question = term; search(term)">{{ term }}</button></div>
          <div v-if="loading" class="retrieval-loading" role="status" aria-label="正在检索文档"><ElSkeleton animated aria-hidden="true"><template #template><div v-for="index in 2" :key="index" class="retrieval-ghost"><ElSkeletonItem variant="text" /><ElSkeletonItem variant="text" /></div></template></ElSkeleton></div>
          <div v-else-if="searchError" class="inline-notice risk retrieval-error"><p role="alert">{{ searchError }}</p><button class="btn secondary small" @click="search(lastQuery)">重试检索</button></div>
          <template v-else-if="lastQuery">
            <p class="retrieval-count" role="status">「{{ lastQuery }}」· 找到 {{ matches.length }} 段</p>
            <ol v-if="matches.length" class="rag-results" aria-label="检索结果">
              <li v-for="item in matches" :key="item.id">
                <span class="rag-result-source"><FileText :size="15" />{{ item.name }} · 第 {{ item.order }} 段</span>
                <TextExcerpt :text="item.text" :term="lastQuery" />
                <div class="rag-result-actions"><button type="button" class="link-text" :aria-label="'查看来源：' + item.name + ' 第 ' + item.order + ' 段'" @click="openResult(item)">查看来源 <ArrowUpRight :size="15" /></button></div>
              </li>
            </ol>
            <EmptyState v-else title="未找到匹配片段" detail="可尝试单个专业关键词，例如「认知障碍」。" />
          </template>
        </Panel>
        <Panel v-if="admin" title="知识更新记录"><div v-for="item in updates.slice(0, 6)" :key="item.id" class="record"><div class="record-main"><strong>{{ item.action }}</strong><p>{{ item.actor }} · {{ item.time }}</p></div></div><EmptyState v-if="!updates.length" title="还没有更新" detail="登记、审核和移除会留下记录。" /></Panel>
      </div>
      <Panel :title="admin ? '专业文档管理' : '已审核的知识来源'">
        <template v-if="admin" #actions><Tag tone="neutral" dot>向量索引未构建</Tag></template>
        <ListControls v-model:query="query" v-model:filter="filter" v-model:descending="descending" :filters="admin ? ['待审核', '已通过', '已退回'] : undefined" placeholder="搜索文档或来源" sortable />
        <div v-if="rows.length" class="table-scroll"><table class="data-table"><thead><tr><th scope="col">文档</th><th scope="col">分类</th><th scope="col">知识来源</th><th v-if="admin" scope="col">审核状态</th><th scope="col">更新日期</th><th scope="col">操作</th></tr></thead><tbody>
          <tr v-for="item in rows" :key="item.id">
            <td><span class="rag-document-name"><FileText :size="16" aria-hidden="true" /><strong>{{ item.name }}</strong></span></td>
            <td>{{ item.category }}</td><td>{{ item.source.name }}</td><td v-if="admin"><Tag :tone="tones[item.review]">{{ item.review }}</Tag></td><td>{{ item.updated }}</td>
            <td class="actions"><button class="link-text" @click="selected = { documentId: item.id }">预览来源</button><button v-if="admin" class="link-text" @click="review = { item, status: item.review === '已通过' ? '已退回' : '已通过', note: '' }">审核</button><button v-if="admin" class="link-text danger-link" @click="remove = item">移除</button></td>
          </tr>
        </tbody></table></div><EmptyState v-else title="没有匹配的专业文档" />
        <Pager v-model="page" :count="count" :pages="pages" />
      </Panel>
    </div>
    <Modal v-if="upload" title="登记专业知识文档" :submit="importCompleted < importSteps.length ? '提交审核' : undefined" :busy="importActive !== undefined || session.saving" @close="upload = false" @submit="submit">
      <template v-if="importCompleted < importSteps.length">
        <label>资料分类<select v-model="kind"><option v-for="category in professionalCategories" :key="category">{{ category }}</option></select></label>
        <label>来源机构或出版物<input v-model="sourceName" required maxlength="100" /></label>
        <label>来源链接<input v-model.trim="sourceUrl" type="url" maxlength="450" placeholder="https://…" required /></label>
        <label>文档文件<input type="file" accept=".md,.txt,text/plain" required @change="file = ($event.target as HTMLInputElement).files?.[0]" /></label>
        <label class="check"><input v-model="publicOnly" type="checkbox" required />我确认这是可引用的专业资料，且未包含个人记忆或患者信息</label>
      </template>
      <ProcessSteps label="登记与送审" :steps="importSteps" :active="importActive" :completed="importCompleted" :failed="importFailed" />
      <p v-if="importError" class="inline-notice risk" role="alert">{{ importError }}</p>
      <p v-if="imported" class="inline-notice" role="status">文档待审核。通过后可参与本机检索测试。</p>
    </Modal>
    <KnowledgePreview v-if="selected" :document="selectedDocument" :result="selected.result" :term="selected.term" @close="selected = undefined" />
    <Modal v-if="review" title="审核专业知识文档" submit="保存审核" :busy="session.saving" @close="review = undefined" @submit="saveReview">
      <div class="surface-block"><strong>{{ review.item.name }}</strong><p>{{ review.item.source.name }} · {{ review.item.category }}</p><a v-if="isProfessionalSource(review.item.source)" class="link-text" :href="review.item.source.url" target="_blank" rel="noopener noreferrer">查看来源网页 <ArrowUpRight :size="15" /></a></div>
      <label>审核结果<select v-model="review.status"><option>已通过</option><option>已退回</option></select></label>
      <label>审核备注<textarea v-model="review.note" :required="review.status === '已退回'" maxlength="300" rows="3" /></label>
    </Modal>
    <Modal v-if="remove" title="移除专业文档" submit="确认移除" :busy="session.saving" @close="remove = undefined" @submit="drop"><p>移除「{{ remove.name }}」及其本机演示片段。</p></Modal>
  </div>
</template>
