<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ArrowUpRight, BookOpen, Database, FileText, Search } from 'lucide-vue-next'
import { errorMessage } from '../../api'
import { medicalKnowledge, type KnowledgeCorpus, type KnowledgeJurisdiction, type KnowledgeLibrary, type MedicalAnswer, type MedicalDocument, type MedicalEvidence, type MedicalStatus } from '../../api/medicalKnowledge'
import EmptyState from '../../components/common/EmptyState.vue'
import ListControls from '../../components/common/ListControls.vue'
import Modal from '../../components/common/Modal.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import Pager from '../../components/common/Pager.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import { useList } from '../../composables/list'
import { useSession } from '../../stores/session'

const session = useSession()
const status = ref<MedicalStatus>()
const docs = ref<MedicalDocument[]>([])
const loading = ref(false)
const loadError = ref('')
const category = ref('')
const corpus = ref<KnowledgeCorpus>('all')
const libraryNames: Record<KnowledgeLibrary, string> = {
  medical_knowledge: '医学知识', caregiving_guides: '日常照护', communication: '认知障碍沟通',
  safety_guides: '安全照护', nutrition_sleep: '营养与睡眠', caregiver_support: '家属照护支持',
}
const libraryKeys = Object.keys(libraryNames) as KnowledgeLibrary[]
const regions: Record<KnowledgeJurisdiction, string> = {
  CN: '中国大陆（国家层面）', 'CN-BJ': '中国大陆北京市', 'CN-SH': '中国大陆上海市',
  'CN-HK': '中国香港', 'GB-ENG': '英格兰', US: '美国', OTHER: '其他地区',
}
const jurisdiction = ref<KnowledgeJurisdiction | ''>('')
const canSearchPolicy = computed(() => corpus.value === 'all' || corpus.value === 'caregiver_support')
const activeLibraries = computed(() => libraryKeys.filter((key) => corpus.value === 'all' || corpus.value === key))
const topics = computed(() => activeLibraries.value.flatMap((key) => status.value?.libraries[key]?.categories ?? []))
const ready = computed(() => activeLibraries.value.some((key) => status.value?.libraries[key]?.ready))
const nhsLicence = 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
const prompt = ref('')
const matched = ref<MedicalEvidence[]>([])
const answer = ref<MedicalAnswer>()
const searched = ref(false)
const searching = ref(false)
const searchError = ref('')
const searchNotice = ref('')
const latency = ref(0)
const selected = ref<{ doc: MedicalDocument; evidence?: MedicalEvidence }>()
const filtered = computed(() => docs.value.filter((item) =>
  (corpus.value === 'all' || item.corpus === corpus.value)
  && (!category.value || (item.topics ?? [item.category]).includes(category.value)),
))
const reviews = { approved: '准入通过', pending: '待核验', restricted: '使用范围待确认', quarantine: '待处理', duplicate: '重复' } as const
const label = (review: string) => reviews[review as keyof typeof reviews] || '待核验'
const auditLabels: Record<string, string> = {
  authoritative: '权威或专业机构', verified: '已核对官方发布', official_reference: '官方相应页面可追溯',
  reference_only: '可追溯引用', unverified: '待核验', approved_ranges_verified: '已核对准入正文',
  readable_unverified: '正文可提取，待逐项对照', blank_pages: '含空白页', partial_copy: '副本缺少部分章节', extraction_issue: '抽取异常',
  fit_for_scope: '可用于已核科普范围', in_effect: '当前适用', time_sensitive: '时效敏感，待复核',
  version_unverified: '副本时效待复核', public_domain_text: '公开领域正文', official_administrative_text: '获准行政正文',
  pending: '待确认', permission_required: '须书面许可', limited_extracts: '条款仅明确有限摘录',
  translation_pending: '译本使用权限待核', indexed: '已入库', eligible: '准入通过，待发布', held: '暂缓入库',
  noncommercial_attribution: '署名后限非商业用途', open_licence: '开放许可及来源条款', public_domain: '公有领域原文',
  cc_by_nc_sa: '署名、非商业及相同方式共享',
}
const auditLabel = (value?: string) => value ? auditLabels[value] || value : '待核验'
const { query, filter, descending, page, pages, rows, count } = useList(filtered, {
  haystack: (item) => [item.title, item.publisher, item.file, item.category].join(' '),
  filter: (item) => label(item.review), sort: (item) => item.title,
})

async function load() {
  loading.value = true
  loadError.value = ''
  try { [status.value, docs.value] = await Promise.all([medicalKnowledge.status(), medicalKnowledge.documents('all')]) }
  catch (error) { loadError.value = errorMessage(error) }
  finally { loading.value = false }
}
onMounted(load)

async function run(mode: 'retrieve' | 'answer') {
  const term = prompt.value.trim()
  if (term.length < 2 || searching.value) return
  const epoch = session.epoch
  searching.value = true
  searched.value = true
  searchError.value = ''
  searchNotice.value = ''
  matched.value = []
  answer.value = undefined
  try {
    if (mode === 'retrieve') {
      const result = await medicalKnowledge.retrieve(term, corpus.value, category.value || undefined, jurisdiction.value || undefined)
      if (session.epoch !== epoch) return
      matched.value = result.items
      searchNotice.value = result.notice || ''
      latency.value = result.latency_ms
      session.recordKnowledgeSearch(result.items.length, epoch)
    } else {
      const result = await medicalKnowledge.answer(term, corpus.value, category.value || undefined, jurisdiction.value || undefined)
      if (session.epoch !== epoch) return
      answer.value = result
      matched.value = result.evidence
      latency.value = result.latency_ms
    }
  } catch (error) { searchError.value = errorMessage(error) }
  finally { searching.value = false }
}

async function openEvidence(evidence: MedicalEvidence) {
  try { selected.value = { doc: await medicalKnowledge.document(evidence.document_id), evidence } }
  catch (error) { searchError.value = errorMessage(error) }
}

function changeCategory() {
  page.value = 1
  searched.value = false
  searchError.value = ''
  searchNotice.value = ''
  matched.value = []
  answer.value = undefined
}

function selectCorpus(key: KnowledgeLibrary) {
  corpus.value = corpus.value === key ? 'all' : key
  changeCorpus()
}

function changeCorpus() {
  category.value = ''
  if (!canSearchPolicy.value) jurisdiction.value = ''
  changeCategory()
}
</script>

<template>
  <div>
    <PageHeader title="专业 RAG 知识库" description="按主题检索医学和照护资料，查看证据原文、来源和地区适用范围。">
      <button class="btn secondary" :disabled="loading" @click="load">刷新索引状态</button>
    </PageHeader>
    <div class="stack">
      <div v-if="loadError" class="inline-notice risk" role="alert">{{ loadError }}</div>
      <div v-else-if="loading" class="inline-notice" role="status">正在加载索引清单…</div>
      <template v-else-if="status">
        <Panel title="检索测试与证据问答" :description="ready ? '本地 Chroma 向量检索 · 可点击下方分类卡片快速切换检索范围' : '当前分类尚无可用索引。'">
          <form class="rag-search" @submit.prevent="run('retrieve')">
            <input v-model="prompt" aria-label="检索词" class="field" placeholder="例如：阿兹海默病的不同阶段有哪些表现？" minlength="2" maxlength="360" required />
            <button class="btn primary" :disabled="searching || prompt.trim().length < 2 || !ready"><Search :size="16" />检索</button>
          </form>
          <div class="rag-examples" role="group" aria-label="检索选项">
            <label class="row">检索范围<select v-model="corpus" class="select-sm" :disabled="searching" @change="changeCorpus"><option value="all">全部知识库</option><option v-for="key in libraryKeys" :key="key" :value="key">{{ libraryNames[key] }}</option></select></label>
            <label class="row">资料主题<select v-model="category" class="select-sm" :disabled="searching" @change="changeCategory"><option value="">全部主题</option><option v-for="group in topics" :key="group">{{ group }}</option></select></label>
            <label v-if="canSearchPolicy" class="row">政策地区<select v-model="jurisdiction" class="select-sm" :disabled="searching" @change="changeCategory"><option value="">选择适用地区</option><option v-for="(name, key) in regions" :key="key" :value="key">{{ name }}</option></select></label>
            <button type="button" class="btn secondary" :disabled="searching || prompt.trim().length < 2 || !ready" @click="run('answer')">证据问答</button>
          </div>
          <p v-if="searching" role="status" class="inline-notice">正在本地检索…</p>
          <p v-else-if="searchError" class="inline-notice risk" role="alert">{{ searchError }}</p>
          <template v-else-if="searched">
            <p v-if="searchNotice" class="inline-notice" :class="{ risk: !matched.length }" :role="matched.length ? 'status' : 'alert'">{{ searchNotice }}</p>
            <p v-if="answer?.notice" class="inline-notice" role="status">{{ answer.notice }}</p>
            <details v-for="review in answer?.source_reviews" :key="review.intent_id" class="inline-notice">
              <summary>需人工核对的来源</summary>
              <ul>
                <li v-for="source in review.sources" :key="source.id">
                  <a v-if="source.source_url.startsWith('https://')" :href="source.source_url" target="_blank" rel="noopener noreferrer">{{ source.locator || '打开原始来源' }}</a>
                  <span> · {{ source.published_or_updated || '日期未核实' }} {{ source.date_kind }} {{ source.document_version }}</span>
                  <p>{{ source.topics.join('、') || '适用主题待核对' }}</p>
                </li>
              </ul>
            </details>
            <p v-if="answer" class="inline-notice" :class="{ risk: answer.status === 'needs_clinician' }" :role="answer.status === 'needs_clinician' ? 'alert' : 'status'">{{ answer.answer }}</p>
            <ul v-if="answer?.intents && answer.intents.length > 1" class="rag-intent-summary" aria-label="各问题的证据状态">
              <li v-for="intent in answer.intents" :key="intent.id">
                <Tag :tone="intent.status === 'supported' ? 'ok' : 'warn'">{{ ['source_conflict', 'cross_document_review'].includes(intent.selection?.basis || '') ? '来源待核对' : intent.status === 'supported' ? '有依据' : '依据不足' }}</Tag>
                <span>{{ intent.query }}</span>
              </li>
            </ul>
            <p class="retrieval-count">{{ matched.length }} 个片段 · {{ latency }} ms</p>
            <ol v-if="matched.length" class="rag-results" aria-label="检索来源">
              <li v-for="item in matched" :key="item.id">
                <span class="rag-result-source"><FileText :size="15" />{{ item.title }} · {{ item.locator }}</span>
                <small v-for="intent in answer?.intents?.filter((intent) => answer?.intents && answer.intents.length > 1 && intent.evidence_ids.includes(item.id))" :key="intent.id" class="rag-reference">对应问题 {{ intent.query }}</small>
                <small class="rag-reference">{{ libraryNames[item.corpus] }} · {{ item.file }}</small>
                <small v-if="item.jurisdiction" class="rag-reference">适用 {{ regions[item.jurisdiction] }} · 施行 {{ item.effective_date }}<template v-if="item.expires_on"> · 截至 {{ item.expires_on }}</template></small>
                <p :lang="item.language">{{ item.text }}</p>
                <a v-if="item.attribution" class="rag-reference" :href="item.source_url" target="_blank" rel="noopener noreferrer">{{ item.attribution }}</a>
                <a v-if="item.license_url" class="rag-reference" :href="item.license_url" target="_blank" rel="noopener noreferrer">查看原文许可</a>
                <div class="rag-result-actions"><button type="button" class="link-text" @click="openEvidence(item)">查看来源 <ArrowUpRight :size="15" /></button></div>
              </li>
            </ol>
            <EmptyState v-else-if="!answer && !searchNotice" title="未找到匹配片段" />
          </template>
        </Panel>
        <div class="library-summary" aria-label="分类索引概览">
          <button
            v-for="key in libraryKeys"
            :key="key"
            type="button"
            class="library-card"
            :class="{ 'is-selected': corpus === key }"
            :aria-pressed="corpus === key"
            @click="selectCorpus(key)"
          >
            <div class="library-card-head">
              <span class="icon-box"><BookOpen v-if="key === 'medical_knowledge'" :size="18" /><Database v-else :size="18" /></span>
              <h2>{{ libraryNames[key] }}</h2>
              <Tag :tone="status.libraries[key].ready ? 'ok' : 'warn'" dot>{{ status.libraries[key].ready ? '可检索' : '暂不可用' }}</Tag>
            </div>
            <dl>
              <div><dt>文件总数</dt><dd>{{ status.libraries[key].files }}</dd></div>
              <div><dt>已审核</dt><dd>{{ status.libraries[key].reviewed }}</dd></div>
              <div><dt>已入库</dt><dd>{{ status.libraries[key].indexed }}</dd></div>
              <div><dt>知识片段</dt><dd>{{ status.libraries[key].chunks }}</dd></div>
            </dl>
          </button>
        </div>
        <Panel title="资料与审核记录" description="未获批准的资料仅展示来源和审核状态。">
          <ListControls v-model:query="query" v-model:filter="filter" v-model:descending="descending" :filters="Object.values(reviews)" placeholder="搜索标题或发布机构" sortable />
          <div v-if="rows.length" class="table-scroll"><table class="data-table">
            <thead><tr><th scope="col">文档</th><th scope="col">分类</th><th scope="col">发布机构</th><th scope="col">准入审核</th><th scope="col">索引</th><th scope="col">日期</th><th scope="col">来源</th></tr></thead>
            <tbody><tr v-for="doc in rows" :key="doc.id"><td><strong>{{ doc.title }}</strong></td><td>{{ doc.category }}</td><td>{{ doc.publisher || '待核对' }}</td><td><Tag :tone="doc.review === 'approved' ? 'ok' : 'warn'">{{ label(doc.review) }}</Tag></td><td>{{ doc.indexed ? `${doc.chunks} 段` : '未收录' }}</td><td>{{ doc.date || '待核对' }}</td><td><button type="button" class="link-text" @click="selected = { doc }">查看来源</button></td></tr></tbody>
          </table></div>
          <EmptyState v-else title="未找到对应资料" />
          <Pager v-model="page" :pages="pages" :count="count" />
        </Panel>
        <p v-if="libraryKeys.some((key) => key !== 'medical_knowledge' && status?.libraries[key]?.indexed)" class="inline-notice"><a :href="nhsLicence" target="_blank" rel="noopener noreferrer">Information from the NHS website is licensed under the Open Government Licence v3.0</a></p>
      </template>
    </div>
    <Modal v-if="selected" title="知识来源" @close="selected = undefined">
      <div class="surface-block"><strong>{{ selected.doc.title }}</strong><p>{{ selected.doc.publisher || '发布机构待核对' }}</p><p>{{ selected.doc.date || '日期待核对' }} {{ selected.doc.date_kind }} · {{ selected.doc.language }}</p><p>{{ selected.doc.license }} · {{ label(selected.doc.review) }}</p><p>{{ selected.doc.note }}</p>
        <a v-if="selected.doc.source_url.startsWith('https://')" class="link-text" :href="selected.doc.source_url" target="_blank" rel="noopener noreferrer">{{ selected.doc.review === 'approved' ? '查看原始发布页' : '查看机构来源页' }} <ArrowUpRight :size="15" /></a>
        <a v-if="selected.doc.license_url.startsWith('https://')" class="link-text" :href="selected.doc.license_url" target="_blank" rel="noopener noreferrer">查看许可说明 <ArrowUpRight :size="15" /></a>
        <a v-if="selected.doc.reference_url?.startsWith('https://')" class="link-text" :href="selected.doc.reference_url" target="_blank" rel="noopener noreferrer">查看核对来源 <ArrowUpRight :size="15" /></a>
      </div>
      <div v-if="selected.doc.authority" class="surface-block">
        <dl class="source-review">
          <div><dt>来源权威性</dt><dd>{{ auditLabel(selected.doc.authority) }}</dd></div>
          <div><dt>原始网址</dt><dd>{{ auditLabel(selected.doc.source_verification) }}<small>{{ selected.doc.source_check_note }}</small></dd></div>
          <div><dt>文档完整性</dt><dd>{{ auditLabel(selected.doc.integrity) }}<small>{{ selected.doc.document_quality_note }}</small><small v-if="selected.doc.blank_pages.length">空白页 {{ selected.doc.blank_pages.join('、') }}</small></dd></div>
          <div v-if="selected.doc.jurisdiction"><dt>适用地区</dt><dd>{{ regions[selected.doc.jurisdiction] }}</dd></div>
          <div><dt>时效与版本</dt><dd>{{ auditLabel(selected.doc.freshness) }}<small>{{ selected.doc.document_version }}</small><small v-if="selected.doc.publication_date">发布 {{ selected.doc.publication_date }}</small><small v-if="selected.doc.source_page_date">核对的官网页面日期 {{ selected.doc.source_page_date }}</small><small v-if="selected.doc.effective_date">实施 {{ selected.doc.effective_date }}</small><small v-if="selected.doc.expires_on">截至 {{ selected.doc.expires_on }}</small></dd></div>
          <div><dt>版权与许可</dt><dd>{{ auditLabel(selected.doc.reuse_status) }}</dd></div>
          <div><dt>索引准入</dt><dd>{{ auditLabel(selected.doc.index_state) }}<small>{{ selected.doc.admission_reason }}</small><small>{{ selected.doc.admission_requirements }}</small><small v-if="selected.doc.admitted_pages?.length">收录原文件页 {{ selected.doc.admitted_pages.join('、') }}</small></dd></div>
        </dl>
        <p v-if="selected.doc.reviewed_on">复核日期 {{ selected.doc.reviewed_on }}</p>
      </div>
      <div v-if="selected.evidence" class="surface-block"><strong>{{ selected.evidence.locator }}</strong><p class="rag-reference">{{ selected.evidence.file }}</p><p :lang="selected.evidence.language">{{ selected.evidence.text }}</p><a v-if="selected.evidence.attribution" :href="selected.evidence.source_url" target="_blank" rel="noopener noreferrer">{{ selected.evidence.attribution }}</a></div>
    </Modal>
  </div>
</template>

<style scoped>
.library-summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr)); gap: 16px; }
.library-card {
  display: grid;
  gap: 14px;
  padding: 18px 20px;
  border-radius: 22px;
  background: var(--surface);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-soft);
  text-align: left;
  transition: transform 180ms var(--ease-ui), border-color 180ms var(--ease-ui), box-shadow 180ms var(--ease-ui), background 180ms var(--ease-ui);
}
.library-card:hover {
  transform: translateY(-2px);
  border-color: var(--line-strong);
  box-shadow: var(--shadow-hover);
}
.library-card.is-selected {
  border-color: var(--ink);
  box-shadow: var(--shadow-hover);
}
.library-card-head { display: flex; align-items: center; gap: 10px; }
.library-card h2 { font-size: 15.5px; font-weight: 700; margin: 0 auto 0 0; color: var(--ink); }
.library-card dl { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 0; padding-top: 12px; border-top: 1px solid var(--line); }
.library-card dt { font-size: 11.5px; color: var(--muted); font-weight: 560; }
.library-card dd { margin: 4px 0 0; font-size: 20px; font-weight: 700; color: var(--ink); font-variant-numeric: tabular-nums; letter-spacing: -.02em; }
.rag-reference { display: block; overflow-wrap: anywhere; }
.source-review { display: grid; gap: 12px; margin: 0; }
.source-review > div { display: grid; grid-template-columns: minmax(5.5rem, auto) minmax(0, 1fr); gap: 12px; }
.source-review dt { font-weight: 600; }
.source-review dd { margin: 0; overflow-wrap: anywhere; }
.source-review small { display: block; margin-top: 4px; }
</style>
