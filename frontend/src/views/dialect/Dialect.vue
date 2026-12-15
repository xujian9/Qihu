<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { AudioLines, ChevronRight, Headphones, History, Languages, Mic, Play, RefreshCw, Sparkles, Square, Volume2 } from 'lucide-vue-next'
import { api, errorMessage, mockMode } from '../../api'
import { experience } from '../../api/experience'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import ProcessSteps from '../../components/common/ProcessSteps.vue'
import ProgressTrack from '../../components/common/ProgressTrack.vue'
import SegmentedControl from '../../components/common/SegmentedControl.vue'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import { useSession } from '../../stores/session'
import { useSpeech } from '../../composables/speech'
import { useLocalRecording } from '../../composables/localRecording'
import { dialectSamples, type Dialect } from '../../mocks/dialect'
import type { Preferences } from '../../types'

const session = useSession()
const { speak, stop, reading, paused, speechError } = useSpeech()
const recording = useLocalRecording()
const { state: recordingState, url: recordingUrl, problem: recordingProblem } = recording
const filters = [
  { value: '', label: '全部' }, { value: '普通话', label: '普通话' },
  { value: '粤语', label: '粤语' }, { value: '四川话', label: '四川话' },
] as const
const steps = ['载入选定样例', '显示预置转写'] as const
const filter = ref<Dialect | ''>('')
const preferredDialect = ref<Dialect | ''>(session.data?.preferences.speechDialect || '')
const voice = ref<Preferences['voice']>(session.data?.preferences.voice || '温和女声')
const hint = ref<Dialect | ''>(preferredDialect.value)
const sampleId = ref<string>(dialectSamples[0].id)
const selected = computed(() => dialectSamples.find((sample) => sample.id === sampleId.value))
const visibleSamples = computed(() => dialectSamples.filter((sample) => !filter.value || sample.dialect === filter.value))
type Result = Awaited<ReturnType<typeof api.previewDialect>>
const history = ref<{ id: number; value: Result }[]>([])
const result = ref<Result>()
const pending = ref(false)
const error = ref('')
const mediaState = ref<{ speech: string; asr?: string; asr_languages?: string[] }>()
const dialectMetrics = ref<{ available: boolean; recognized: number; empty: number; unavailable: number }>()
const statusLoading = ref(false)
const statusNote = ref('')
let nextRun = 0
let disposed = false

const mandarinServerReady = computed(() => Boolean(mediaState.value?.asr_languages?.includes('zh-CN')))
const cantoneseServerReady = computed(() => Boolean(mediaState.value?.asr_languages?.includes('zh-HK')))
const serverSpeechReady = computed(() => mediaState.value?.speech === 'local_stream')

async function refreshVoiceStatus() {
  if (mockMode || !session.account?.elderId) {
    mediaState.value = undefined
    dialectMetrics.value = undefined
    statusNote.value = mockMode ? '当前为本机演示模式。' : '当前账号未绑定老人档案，仅显示预置样例对照。'
    return
  }
  statusLoading.value = true
  statusNote.value = ''
  const account = session.account
  try {
    mediaState.value = await experience.media(account)
    try {
      dialectMetrics.value = await experience.dialectQuality(account)
    } catch {
      dialectMetrics.value = undefined
    }
  } catch (reason) {
    if (!disposed) statusNote.value = errorMessage(reason)
  } finally {
    if (!disposed) statusLoading.value = false
  }
}

onMounted(() => { void refreshVoiceStatus() })
watch(() => session.account?.elderId, () => { void refreshVoiceStatus() })
onBeforeUnmount(() => { disposed = true })

function choose(id: string) {
  stop()
  sampleId.value = id
  result.value = undefined
  error.value = ''
}

function showPrevious(value: Result) {
  choose(value.sample.id)
  hint.value = value.hint
  filter.value = ''
  result.value = value
}

async function replay() {
  if (pending.value || !session.account || !selected.value) return
  pending.value = true
  result.value = undefined
  error.value = ''
  stop()
  const epoch = session.epoch
  try {
    const value = await api.previewDialect(sampleId.value, hint.value, session.account)
    if (disposed || epoch !== session.epoch) return
    result.value = value
    history.value = [{ id: ++nextRun, value }, ...history.value].slice(0, 6)
  } catch (reason) {
    if (!disposed) error.value = errorMessage(reason)
  } finally {
    pending.value = false
  }
}

async function savePreference() {
  if (await session.change({ type: 'preferences', value: { voice: voice.value, speechDialect: preferredDialect.value } }, '语音偏好已保存')) hint.value = preferredDialect.value
}
</script>

<template>
  <div class="stack">
    <PageHeader title="方言识别中心" description="对照普通话、粤语与四川话转写、普通话释义及居家照护意图。" />

    <!-- 3-Column Dialect Overview Strip -->
    <section class="kpi-strip cols-3" aria-label="方言识别概览">
      <div class="kpi-cell">
        <div class="kpi-head"><span>实时语音引擎状态</span><span class="kpi-icon-badge" :class="{ 'is-ok': mandarinServerReady || cantoneseServerReady }"><Languages :size="15" /></span></div>
        <div class="kpi-num"><strong>{{ mockMode ? '演示' : (mandarinServerReady || cantoneseServerReady ? '已就绪' : '浏览器回退') }}</strong></div>
        <div class="kpi-foot">
          <span v-if="!mockMode && mediaState">普通话：{{ mandarinServerReady ? '服务端' : '浏览器' }} · 粤语：{{ cantoneseServerReady ? '服务端' : '未加载' }}</span>
          <span v-else>普通话 · 粤语 · 四川话（样例对照）</span>
        </div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-head"><span>{{ !mockMode && dialectMetrics ? '粤语真实转写统计' : '预置照护样例' }}</span><span class="kpi-icon-badge"><AudioLines :size="15" /></span></div>
        <div v-if="!mockMode && dialectMetrics" class="kpi-num"><strong><AnimatedNumber :value="dialectMetrics.recognized" /></strong><small>次识别</small></div>
        <div v-else class="kpi-num"><strong><AnimatedNumber :value="dialectSamples.length" /></strong><small>条对话</small></div>
        <div class="kpi-foot">
          <span v-if="!mockMode && dialectMetrics">空转写 {{ dialectMetrics.empty }} 次 · 不可用 {{ dialectMetrics.unavailable }} 次</span>
          <span v-else>覆盖生活求助、用药与闲聊</span>
        </div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-head"><span>当前语音与朗读</span><span class="kpi-icon-badge is-ok"><Volume2 :size="15" /></span></div>
        <div class="kpi-num"><strong class="dialect-pref-kpi">{{ preferredDialect || '自动跟随' }}</strong></div>
        <div class="kpi-foot"><span>音色：{{ voice }} · {{ !mockMode && mediaState ? (serverSpeechReady ? '本机语音流' : '浏览器朗读') : '浏览器朗读' }}</span></div>
      </div>
    </section>

    <div v-if="!mockMode" class="inline-notice sensor-notice">
      <Tag :tone="mandarinServerReady || cantoneseServerReady ? 'ok' : 'info'" dot>{{ mandarinServerReady || cantoneseServerReady ? '服务端语音在线' : '状态检查' }}</Tag>
      <span v-if="statusNote">{{ statusNote }}</span>
      <span v-else>老人端实时普通话/粤语转写与朗读受老人本人会话隔离保护；家属端可在此查看服务状态、调整默认方言偏好并使用下方样例对照。</span>
      <button type="button" class="btn ghost small" :disabled="statusLoading" @click="refreshVoiceStatus">
        <RefreshCw :size="14" />{{ statusLoading ? '刷新中…' : '刷新状态' }}
      </button>
    </div>

    <div class="dashboard-grid dialect-workbench">
      <Panel title="方言样例库" description="选择一条照护对话样例，查看方言转写与意图理解。">
        <template #actions>
          <SegmentedControl v-model="filter" label="按方言筛选样例" :options="filters" />
        </template>
        <div class="dialect-cases">
          <button
            v-for="item in visibleSamples"
            :key="item.id"
            class="record record-button task-choice"
            type="button"
            :disabled="pending"
            :aria-pressed="sampleId === item.id"
            @click="choose(item.id)"
          >
            <span class="icon-box"><AudioLines :size="17" /></span>
            <span class="record-main"><strong>{{ item.title }}</strong><small>{{ item.transcript }}</small></span>
            <Tag :tone="sampleId === item.id ? 'info' : 'neutral'">{{ item.dialect }}</Tag>
          </button>
        </div>
      </Panel>

      <Panel title="转写与意图对照" :description="selected ? '当前样例 · ' + selected.title : undefined">
        <form class="dialect-replay-bar" @submit.prevent="replay">
          <select v-model="hint" class="select-sm" aria-label="方言提示" :disabled="pending">
            <option value="">方言提示：跟随样例</option>
            <option value="普通话">方言提示：普通话</option>
            <option value="粤语">方言提示：粤语</option>
            <option value="四川话">方言提示：四川话</option>
          </select>
          <button type="submit" class="btn primary small" :disabled="pending || !selected"><Play :size="15" />{{ pending ? '正在载入…' : '回放模拟识别' }}</button>
        </form>

        <ProcessSteps v-if="pending || result" class="dialect-progress" label="样例回放进度" :steps="steps" :completed="result ? steps.length : 0" :active="pending ? 0 : undefined" />

        <div v-if="result" class="dialect-result" aria-live="polite">
          <div class="row mb-3">
            <Tag tone="ok" dot>识别完成</Tag>
            <strong>{{ result.sample.dialect }}</strong>
            <Tag v-if="result.hintMatches === false" tone="warn">与所选提示不同</Tag>
          </div>
          <div class="dialect-compare-cards">
            <div class="dialect-compare-card">
              <small>方言转写原文</small>
              <p>{{ result.sample.transcript }}</p>
            </div>
            <div class="dialect-compare-card is-highlight">
              <small><Sparkles :size="12" /> 普通话标准释义</small>
              <p>{{ result.sample.mandarin }}</p>
            </div>
            <div class="dialect-compare-card">
              <small>识别照护意图</small>
              <p><strong>{{ result.sample.intent }}</strong></p>
            </div>
          </div>
          <div class="component-progress dialect-confidence">
            <div><span>模拟置信度</span><strong>{{ result.sample.sampleConfidence }}%</strong></div>
            <ProgressTrack label="模拟置信度" :value="result.sample.sampleConfidence" :max="100" />
          </div>
          <button type="button" class="btn secondary small mt-2" @click="speak(result.sample.mandarin, result.sample.id, session.data?.preferences.voice || '温和女声')">
            <Headphones :size="15" />{{ reading === result.sample.id ? (paused ? '继续朗读' : '暂停朗读') : '朗读普通话释义' }}
          </button>
          <p v-if="speechError" class="muted mt-2" role="status">{{ speechError }}</p>
        </div>
        <p v-else-if="error" class="inline-notice risk mt-3" role="alert">{{ error }}</p>
        <EmptyState v-else-if="!pending" title="等待回放识别" detail="在左侧选择一条方言样例后，点击「回放模拟识别」即可对照查看。" />
      </Panel>
    </div>

    <div class="two-col">
      <Panel title="本机语音输入" description="录制最多 30 秒的语音并在本机回听。">
        <div class="dialect-record-box">
          <div class="row">
            <button v-if="recordingState === 'recording'" type="button" class="btn primary" @click="recording.stop"><Square :size="15" />结束录音</button>
            <button v-else type="button" class="btn primary" :disabled="!recording.supported || recordingState === 'requesting'" @click="recording.start"><Mic :size="16" />{{ recordingState === 'requesting' ? '等待麦克风授权…' : '开始本机录音' }}</button>
            <Tag v-if="recordingState === 'recording'" tone="risk" dot>正在录音</Tag>
            <Tag v-else-if="recordingUrl" tone="info">已录制 · 待接入实时转写</Tag>
          </div>
          <div v-if="recordingUrl" class="dialect-audio-row">
            <audio class="flex-1 max-w-full" controls :src="recordingUrl" aria-label="本机录音回听" />
            <button class="link-text danger-link" @click="recording.clear">清除</button>
          </div>
          <p v-if="recordingProblem || !recording.supported" class="muted" role="status">{{ recordingProblem || '当前浏览器无法录音，可使用上方预置样例体验。' }}</p>
        </div>
      </Panel>

      <Panel title="方言与朗读偏好" description="保存老人端默认方言提示和 AI 朗读音色。">
        <form class="form" @submit.prevent="savePreference">
          <div class="form-grid">
            <label>默认方言提示<select v-model="preferredDialect"><option value="">跟随样例</option><option v-for="option in filters.slice(1)" :key="option.value">{{ option.value }}</option></select></label>
            <label>AI 朗读音色<select v-model="voice"><option>温和女声</option><option>沉稳男声</option></select></label>
          </div>
          <div><button class="btn primary small" :disabled="session.saving || pending">保存语音偏好</button></div>
        </form>
      </Panel>
    </div>

    <div v-if="mockMode" class="inline-notice sensor-notice">
      <Tag tone="info" dot>本机演示</Tag>
      <span>预置样例可完整演示方言转写与意图识别；录音仅供本机回听，实时语音识别在老人端实机模式下运行。</span>
    </div>

    <Panel title="本次回放记录" description="当前会话内最近回放的方言识别记录。">
      <button v-for="entry in history" :key="entry.id" class="record record-button task-choice" type="button" :disabled="pending" @click="showPrevious(entry.value)">
        <span class="icon-box"><History :size="17" /></span>
        <span class="record-main"><strong>{{ entry.value.sample.title }}</strong><small>{{ entry.value.sample.dialect }} · {{ entry.value.sample.intent }}</small></span>
        <ChevronRight :size="16" />
      </button>
      <EmptyState v-if="!history.length" title="尚未回放样例" />
    </Panel>
  </div>
</template>

<style scoped>
.dialect-pref-kpi { font-size: clamp(20px, 2.2vw, 28px) !important; }
.dialect-record-box { display: grid; gap: 12px; }
.dialect-audio-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.dialect-replay-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 14px; }
.dialect-compare-cards { display: grid; gap: 10px; margin-bottom: 14px; }
.dialect-compare-card {
  display: grid;
  gap: 4px;
  padding: 13px 15px;
  border-radius: 14px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
}
.dialect-compare-card.is-highlight { background: var(--surface); border-color: var(--line-strong); box-shadow: var(--shadow-soft); }
.dialect-compare-card small { display: inline-flex; align-items: center; gap: 4px; font-size: 11.5px; font-weight: 640; color: var(--muted); }
.dialect-compare-card p { font-size: 14.5px; line-height: 1.55; color: var(--ink); overflow-wrap: anywhere; }
</style>
