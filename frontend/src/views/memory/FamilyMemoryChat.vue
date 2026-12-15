<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { ArrowUpRight, Bot } from 'lucide-vue-next'
import Modal from '../../components/common/Modal.vue'
import PerceptionSummary from '../../components/common/PerceptionSummary.vue'
import SessionTraceHistory from '../../components/common/SessionTraceHistory.vue'
import Tag from '../../components/common/Tag.vue'
import TextTurnEvidence from '../../components/common/TextTurnEvidence.vue'
import { useSession } from '../../stores/session'
import { onMemoryInvalidation } from '../../composables/memoryEvents'
import { errorMessage, mockMode } from '../../api'
import { localTest, personal, type TextTurn } from '../../api/personalMemory'

const props = defineProps<{ askOnly?: boolean }>()
const emit = defineEmits<{ close: []; inspect: [id: string] }>()
const session = useSession()
const input = ref('')
const history = ref<HTMLElement>()
const liveMessages = ref<{ id: string; text: string; turn: TextTurn }[]>([])
const mode = ref<'remember' | 'ask'>(props.askOnly ? 'ask' : 'remember')
const modelConsent = ref(false)
const modelAvailable = ref(false)
const cloudAvailable = ref(false)
const cancelled = ref(false)
const agentLabels = { safety: '安全分流', memory: '个人记忆', care: '专业照护', companion: '陪伴回答', care_plan: '照护安排' }

function taskLabels(turn: TextTurn) {
  const agents = turn.agent_trace?.steps
    .filter(({ agent, status }) => agent !== 'safety' || status === 'blocked' || status === 'clarify')
    .map(({ agent }) => agentLabels[agent]) || []
  return [...new Set(agents)].join(' · ')
}
const conversationId = ref('')
const error = ref('')
const activeRequest = shallowRef<AbortController>()
const busy = computed(() => Boolean(activeRequest.value))
onBeforeUnmount(() => activeRequest.value?.abort())
onMemoryInvalidation(() => {
  activeRequest.value?.abort()
  activeRequest.value = undefined
  liveMessages.value = liveMessages.value.filter(({ turn }) => !turn.evidence.some(({ kind }) => kind === 'personal'))
})
watch(() => [session.account, session.epoch] as const, async ([account], old, onCleanup) => {
  let current = true
  onCleanup(() => { current = false })
  modelConsent.value = false
  modelAvailable.value = false
  cloudAvailable.value = false
  if (old) {
    activeRequest.value?.abort()
    activeRequest.value = undefined
    cancelled.value = false
    error.value = ''
    conversationId.value = ''
    liveMessages.value = []
    input.value = ''
  }
  if (!mockMode && account?.elderId) {
    try {
      const state = await personal.modelStatus(account)
      if (current) {
        modelAvailable.value = state.enabled
        cloudAvailable.value = state.cloud_available ?? state.enabled
      }
    } catch {
      if (current) modelAvailable.value = false
    }
  }
}, { immediate: true })

function stopRequest() {
  activeRequest.value?.abort()
  cancelled.value = true
}
const messages = computed(() => (session.data?.familyMemoryMessages || []).slice(0, 6).reverse())
const examples = ['我妈喜欢茉莉花茶。', '林阿姨每天早上在窗边坐一会儿。']

async function send() {
  const text = input.value.trim()
  if (!text || session.saving || busy.value) return
  if (!mockMode) {
    const account = session.account
    if (!account) return
    const epoch = session.epoch
    const request = new AbortController()
    activeRequest.value = request
    cancelled.value = false
    error.value = ''
    try {
      const id = conversationId.value || await personal.open(account, request.signal)
      if (request.signal.aborted || session.epoch !== epoch) return
      conversationId.value = id
      const previous = liveMessages.value.at(-1)
      const previousStatus = previous?.turn.status
      const remember = mode.value === 'remember'
      const turn = await personal.turn(account, id, text, remember, cloudAvailable.value && !remember && modelConsent.value,
        previousStatus && ['candidate_pending', 'no_candidate', 'private_content'].includes(previousStatus)
          ? '' : previous?.text, 'companion', request.signal)
      if (request.signal.aborted || session.epoch !== epoch) return
      if (!session.memoryOnline && turn.evidence.some(({ kind }) => kind === 'personal')) return
      liveMessages.value.push({ id: String(liveMessages.value.length), text, turn })
      input.value = ''
      if (turn.candidate) void session.load(true)
      await nextTick()
      history.value?.scrollTo({ top: history.value.scrollHeight })
    } catch (reason) { if (!request.signal.aborted && session.epoch === epoch) error.value = errorMessage(reason) }
    finally { if (activeRequest.value === request) activeRequest.value = undefined }
    return
  }
  if (await session.change({ type: 'memory.capture', text }, '已处理家庭记忆消息')) {
    input.value = ''
    await nextTick()
    history.value?.scrollTo({ top: history.value.scrollHeight })
  }
}
</script>

<template>
  <Modal :title="askOnly ? '照护文字问答' : '和 AI 说家里的事'" :submit="mockMode || mode === 'ask' ? '发送给 AI' : '提交给老人确认'" :busy="session.saving || busy" @close="emit('close')" @submit="send">
    <div class="row"><span class="icon-box"><Bot :size="18" /></span><Tag tone="info" dot>{{ mockMode ? '本机模拟提取' : 'AI 文字助手' }}</Tag></div>
    <div v-if="!mockMode && !askOnly" class="row" aria-label="对话用途">
      <button type="button" class="btn secondary" :disabled="busy" :aria-pressed="mode === 'remember'" @click="mode = 'remember'">提交家庭记忆</button>
      <button type="button" class="btn secondary" :disabled="busy" :aria-pressed="mode === 'ask'" @click="mode = 'ask'">文字问答</button>
    </div>
    <p v-if="!mockMode && mode === 'remember'" class="muted">提交时仅保存可形成候选的这句话。老人确认后，可选择把这条记忆分享给您。</p>
    <p v-if="!mockMode && !modelAvailable && mode === 'ask'" class="muted">可以查找专业照护资料，也可以问已获授权的家庭记忆。</p>
    <label v-if="!mockMode && cloudAvailable && mode === 'ask'" class="row">
      <input v-model="modelConsent" type="checkbox" :disabled="busy" /> 使用云端文字模型，同意发送本轮文字、必要上文和获准资料
    </label>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="cancelled" role="status">已停止等待回复，草稿仍保留。</p>
    <button v-if="busy && mode === 'ask'" type="button" class="btn secondary" @click="stopRequest">停止等待</button>
    <div v-if="!mockMode && liveMessages.length" ref="history" class="memory-chat-log" role="log" aria-label="文字对话">
      <div v-for="message in liveMessages" :key="message.id" class="memory-chat-turn">
        <div class="memory-chat-user"><p>{{ message.text }}</p></div>
        <div class="memory-chat-ai">
          <small v-if="!message.turn.context?.reply && taskLabels(message.turn)" class="block">{{ taskLabels(message.turn) }}</small>
          <small v-if="message.turn.generated">{{ message.turn.model_source === 'local' ? '本地模型回复' : message.turn.model_source === 'cloud' ? '云端模型回复' : '文字模型回复' }}{{ message.turn.citation_status ? ' · 引用已核对' : '' }}</small>
          <small v-else-if="message.turn.model_error === 'citation_rejected'">生成内容未通过引用核对</small>
          <small v-else-if="['call_limit', 'token_budget'].includes(message.turn.model_error ?? '')">今日模型用量已满 · 栖护提示</small>
          <small v-else-if="message.turn.status === 'model_error' || message.turn.model_status === 'failed'">{{ message.turn.model_attempt_source === 'local' ? '本地模型暂未返回可用回复' : message.turn.model_attempt_source === 'cloud' ? '云端模型暂未返回可用回复' : '文字模型暂未返回可用回复' }}</small>
          <small v-else-if="message.turn.status === 'model_unavailable'">{{ message.turn.model_error === 'not_authorized' ? '文字模型未开启' : '文字模型暂不可用' }} · 栖护提示</small>
          <small v-else-if="message.turn.mode.endsWith('_llm')">文字模型选证 · 来源核对</small>
          <p>{{ message.turn.answer }}</p>
          <PerceptionSummary :context="message.turn.context" show-text />
          <details v-if="message.turn.evidence.length" class="surface-block memory-chat-sources">
            <summary>查看依据（{{ message.turn.evidence.length }} 条）</summary>
            <TextTurnEvidence :evidence="message.turn.evidence" :explanations="message.turn.professional_explanations" labeled />
          </details>
          <details v-if="localTest && askOnly && message.turn.agent_trace" class="surface-block">
            <summary>查看本轮执行步骤</summary>
            <ol class="stack" aria-label="真实 Agent 执行步骤">
              <li v-for="(step, index) in message.turn.agent_trace.steps" :key="index">
                {{ agentLabels[step.agent] }} · {{ step.tool }} · {{ step.status }} · {{ step.elapsed_ms }} ms
                <small v-if="step.evidence_count"> · {{ step.evidence_count }} 条证据</small>
              </li>
            </ol>
          </details>
        </div>
      </div>
    </div>
    <SessionTraceHistory v-if="!mockMode && session.account?.elderId" :conversation-id="conversationId" />
    <div v-if="mockMode && messages.length" ref="history" class="memory-chat-log" role="log" aria-label="家庭记忆对话">
      <div v-for="message in messages" :key="message.id" class="memory-chat-turn">
        <div class="memory-chat-user"><small>{{ message.author }} · {{ message.time }}</small><p>{{ message.text }}</p></div>
        <div class="memory-chat-ai"><small>AI 陪伴助手</small><p>{{ message.reply }}</p>
          <button v-for="item in (session.data?.memories || []).filter((memory) => memory.messageId === message.id)" :key="item.id" class="link-text memory-chat-link" type="button" @click="emit('inspect', item.id)">{{ item.title }} <ArrowUpRight :size="15" /></button>
        </div>
      </div>
    </div>
    <p v-else-if="mockMode" class="muted">告诉我一件家庭事实、日常习惯、喜好或故事。你确认后，老人端才可查看。</p>
    <div v-if="!askOnly && mode === 'remember' && !messages.length" class="row"><button v-for="example in examples" :key="example" type="button" class="btn secondary small" @click="input = example">{{ example }}</button></div>
    <label>想告诉 AI 的事<textarea v-model="input" rows="3" required :maxlength="mockMode ? 500 : 250"
      :placeholder="mode === 'remember' ? '例如：我妈喜欢茉莉花茶。' : '例如：认知障碍老人反复提问时，如何沟通？'" /></label>
  </Modal>
</template>
