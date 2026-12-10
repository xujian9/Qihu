<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight, ArrowUpRight, AudioLines, BookOpen, Brain, HeartHandshake, MessageCircle, Route, ShieldAlert } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import Workflow from '../../components/ai/Workflow.vue'
import AgentTopology from '../../components/ai/AgentTopology.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import FamilyMemoryChat from '../memory/FamilyMemoryChat.vue'
import { mockMode } from '../../api'
import { useSession } from '../../stores/session'

const route = useRoute()
const router = useRouter()
const session = useSession()
const data = computed(() => session.data!)
const step = ref(0)
const chatOpen = ref(false)
const live = computed(() => !mockMode && !isAdmin.value)
const trace = computed(() => data.value.traces.find((item) => item.id === route.query.trace) || data.value.traces[0])
const origin = computed(() => {
  const current = trace.value
  if (!current) return undefined
  if (current.source?.kind === 'sensor') {
    const event = data.value.sensorEvents.find((item) => item.id === current.source?.id)
    if (event) return { label: '感知事件', title: event.title, time: event.time, icon: AudioLines, to: { path: '/family/sensors', query: { event: event.id } } }
  } else {
    // 早期的陪伴记录与任务共用同一个 ID。
    const conversation = data.value.chats.find((item) => item.id === (current.source?.id || current.id))
    if (conversation) return { label: '陪伴对话', title: conversation.question, time: conversation.time, icon: MessageCircle, to: { path: '/family/voice-consents', query: { conversation: conversation.id } } }
  }
  return undefined
})
const recentTasks = computed(() => {
  const recent = data.value.traces.slice(0, 10)
  return trace.value && !recent.some((item) => item.id === trace.value.id) ? [trace.value, ...recent] : recent
})
const nodes = computed(() => trace.value?.steps.flatMap((id) => data.value.agents.filter((item) => item.id === id)) || [])
const node = computed(() => nodes.value[step.value])
const isAdmin = computed(() => session.account?.role === 'admin')

const liveCapabilities = [
  { name: '陪伴智能体', role: '温和自然地回应日常倾诉，并汇总多智能体协作结果。', badge: '主控对话', icon: HeartHandshake },
  { name: '认知与记忆智能体', role: '按权限检索老人本人确认并分享的家庭长期记忆。', badge: '记忆检索', icon: Brain },
  { name: '日常照护智能体', role: '从六类专业医学与照护资料中检索，并保留原文定位。', badge: 'RAG 证据', icon: BookOpen },
  { name: '安全守护智能体', role: '优先拦截高风险症状、隐私越权或安全求助信号。', badge: '安全边界', icon: ShieldAlert },
]

watch(() => trace.value?.id, () => { step.value = 0 })
watch(() => session.epoch, () => { chatOpen.value = false })

function selectTask(id: string) {
  void router.replace({ query: { ...route.query, trace: id } })
}
</script>

<template>
  <div class="stack">
    <PageHeader title="AI 照护中心" description="查看多智能体如何协同分工，透明追踪每轮照护推理与来源。">
      <RouterLink v-if="isAdmin" class="btn secondary" to="/admin/experiments">实验评测 <ArrowUpRight :size="16" /></RouterLink>
      <button v-if="live" type="button" class="btn primary" :disabled="!session.account?.elderId" @click="chatOpen = true">
        <MessageCircle :size="17" /> 开始照护问答
      </button>
    </PageHeader>

    <div v-if="live" class="stack">
      <Panel title="多智能体协同工作台" description="每轮问答由 LangGraph 实时调度，返回真实执行步骤与可核对的专业来源。">
        <template #actions><Tag tone="ok" dot>真实工作流在线</Tag></template>
        <div class="agent-cap-grid">
          <article v-for="item in liveCapabilities" :key="item.name" class="agent-cap-card">
            <div class="agent-cap-head">
              <span class="icon-box"><component :is="item.icon" :size="18" /></span>
              <strong>{{ item.name }}</strong>
              <Tag tone="neutral">{{ item.badge }}</Tag>
            </div>
            <p>{{ item.role }}</p>
          </article>
        </div>
        <div class="row mt-4">
          <button type="button" class="btn primary" :disabled="!session.account?.elderId" @click="chatOpen = true">
            <MessageCircle :size="17" /> 发起照护问答
          </button>
          <span v-if="!session.account?.elderId" class="muted">请先创建或选择老人档案。</span>
        </div>
      </Panel>
      <FamilyMemoryChat v-if="chatOpen" ask-only @close="chatOpen = false" />
    </div>

    <div v-else class="stack">
      <Panel title="多智能体协作拓扑" class="agent-topology-panel" description="主控按意图分派任务，专职智能体协同完成回复与核实。">
        <template #actions><Tag tone="info" dot>本机模拟 · 服务未接入</Tag></template>
        <AgentTopology :agents="data.agents" :participants="trace?.steps" />
      </Panel>

      <div class="dashboard-grid agents-grid">
        <Panel title="任务执行流程" :description="trace ? trace.title + ' · ' + trace.time : undefined">
          <template v-if="trace" #actions><Tag :tone="trace.sample ? 'info' : 'neutral'">{{ trace.sample ? '路由样例' : '任务记录' }}</Tag></template>
          <RouterLink v-if="origin" class="task-origin" :to="origin.to">
            <span class="icon-box"><component :is="origin.icon" :size="17" aria-hidden="true" /></span>
            <span><small>触发来源 · {{ origin.label }} · {{ origin.time }}</small><strong>{{ origin.title }}</strong></span>
            <ArrowUpRight :size="16" aria-hidden="true" />
          </RouterLink>
          <p v-else-if="trace" class="task-origin-missing">此任务未记录触发来源</p>
          <template v-if="node">
            <Workflow :nodes="nodes" :selected-step="step" @select-step="step = $event" />
            <section class="agent-inspector surface-block" aria-label="节点详情" aria-live="polite">
              <div><small>步骤 {{ step + 1 }} / {{ nodes.length }}</small><h3>{{ node.name }}</h3><p>{{ node.role }}</p></div>
              <dl><dt>{{ trace?.sample ? '工具调用样例' : '配置工具' }}</dt><dd>{{ node.tool }}</dd></dl>
            </section>
            <div class="agent-step-actions">
              <button class="btn secondary small" type="button" :disabled="step === 0" @click="step--"><ArrowLeft :size="15" />上一步</button>
              <button class="btn secondary small" type="button" :disabled="step >= nodes.length - 1" @click="step++">下一步<ArrowRight :size="15" /></button>
            </div>
          </template>
          <EmptyState v-else title="暂无可查看的流程节点" />
        </Panel>
        <Panel title="最近协同任务" :description="data.traces.length + ' 条任务记录'">
          <button v-for="item in recentTasks" :key="item.id" class="record record-button task-choice" type="button"
            :aria-pressed="trace?.id === item.id" @click="selectTask(item.id)">
            <span class="icon-box"><Route :size="17" /></span><span class="record-main"><strong>{{ item.title }}</strong><small>{{ item.time }} · {{ item.steps.length }} 个节点</small></span>
            <Tag :tone="trace?.id === item.id ? 'info' : 'neutral'">{{ trace?.id === item.id ? '查看中' : item.sample ? '样例' : '记录' }}</Tag>
          </button>
          <EmptyState v-if="!data.traces.length" title="暂无任务记录" detail="模拟感知事件或陪伴对话会在这里留下协作样例。" />
        </Panel>
      </div>
    </div>
  </div>
</template>

<style scoped>
.agents-grid { margin-top: 0; align-items: start; }
.agent-cap-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.agent-cap-card {
  display: grid;
  gap: 8px;
  padding: 18px 20px;
  border-radius: 18px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-top: 2px solid rgba(15, 92, 86, 0.28);
  transition: transform 180ms var(--ease-ui), border-color 180ms, background 180ms, box-shadow 180ms;
}
.agent-cap-card:hover {
  background: var(--surface);
  border-color: rgba(15, 92, 86, 0.28);
  border-top-color: var(--accent);
  box-shadow: var(--shadow-hover);
  transform: translateY(-2px);
}
.agent-cap-head { display: flex; align-items: center; gap: 10px; }
.agent-cap-head strong { flex: 1; font-size: 15px; font-weight: 680; }
.agent-cap-card p { color: var(--muted); font-size: 13px; line-height: 1.55; }
@media (max-width: 720px) {
  .agent-cap-grid { grid-template-columns: 1fr; }
}
</style>
