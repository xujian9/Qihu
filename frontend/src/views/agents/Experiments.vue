<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowRight, Clock3, GitBranch, ListChecks, Play } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import Workflow from '../../components/ai/Workflow.vue'
import AgentTopology from '../../components/ai/AgentTopology.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import SegmentedControl from '../../components/common/SegmentedControl.vue'
import { evaluationCases } from '../../mocks/study'
import { useSession } from '../../stores/session'
const session = useSession()
const fixture = ref('E01')
const mode = ref<'single' | 'multiple'>('multiple')
const modes = [{ value: 'single', label: '单 Agent' }, { value: 'multiple', label: '多 Agent' }] as const
const filter = ref('all')
const replayed = ref(false)
const step = ref(0)
const scenario = computed(() => evaluationCases.find((item) => item.id === fixture.value) || evaluationCases[0])
const routeAgent = { 认知辅助: 'cognition', 生活照护: 'care', 情感陪伴: 'companion', 安全预警: 'safety' } as const
const samples = computed(() => evaluationCases.filter((item) => filter.value === 'all' || (filter.value === 'route' ? item[mode.value] !== item.reference : !(mode.value === 'single' ? item.singleDone : item.multipleDone))))
const observedRoute = computed(() => scenario.value[mode.value] as keyof typeof routeAgent)
const nodes = computed(() => {
  const agent = routeAgent[observedRoute.value]
  return (mode.value === 'multiple' ? ['coordinator', agent] : [agent]).flatMap((id) => (session.data?.agents || []).filter((item) => item.id === id))
})
const passed = computed(() => mode.value === 'single' ? scenario.value.singleDone : scenario.value.multipleDone)
const participants = computed(() => replayed.value ? nodes.value.map((node) => node.id) : undefined)
const replayStatus = computed(() => !replayed.value ? '待回放' : step.value === nodes.value.length - 1 ? '样例末节点' : '样例回放中')
watch(samples, (items) => {
  if (items.length && !items.some((item) => item.id === fixture.value)) fixture.value = items[0].id
})
watch([fixture, mode, filter], () => { replayed.value = false; step.value = 0 })
const pct = (count: number) => Math.round(count / evaluationCases.length * 100) + '%'
const summaries = [
  { title: '路由准确率', icon: GitBranch, single: pct(evaluationCases.filter((item) => item.single === item.reference).length), multi: pct(evaluationCases.filter((item) => item.multiple === item.reference).length) },
  { title: '任务完成率', icon: ListChecks, single: pct(evaluationCases.filter((item) => item.singleDone).length), multi: pct(evaluationCases.filter((item) => item.multipleDone).length) },
  { title: '平均响应时间', icon: Clock3, single: Math.round(evaluationCases.reduce((total, item) => total + item.sampleTime[0], 0) / evaluationCases.length) + ' ms', multi: Math.round(evaluationCases.reduce((total, item) => total + item.sampleTime[1], 0) / evaluationCases.length) + ' ms' },
]
</script>
<template>
  <div>
    <PageHeader title="Agent 实验评测" description="对照单 Agent 与多 Agent 的路由及任务结果。" />
    <div class="stack">
      <section class="kpi-strip cols-3" aria-label="单多智能体对比概览">
        <div v-for="item in summaries" :key="item.title" class="kpi-cell">
          <div class="kpi-head"><span>{{ item.title }}（多 Agent）</span><span class="kpi-icon-badge"><component :is="item.icon" :size="15" /></span></div>
          <div class="kpi-num"><strong>{{ item.multi }}</strong></div>
          <div class="kpi-foot"><span>单 Agent 基线：{{ item.single }}</span></div>
        </div>
      </section>
      <Panel title="评测数据集" description="居家陪伴与照护路由 · 合成案例 · 点击任意行选中样例">
        <template #actions><SegmentedControl v-model="mode" label="评测对照模式" :options="modes" /></template>
        <div class="component-toolbar"><select v-model="filter" class="select-sm" aria-label="筛选评测案例"><option value="all">全部案例</option><option value="route">路由不一致</option><option value="incomplete">任务未完成</option></select></div>
        <div v-if="samples.length" class="table-scroll"><table class="data-table"><thead><tr><th scope="col">编号</th><th scope="col">测试输入</th><th scope="col">预期路由</th><th scope="col">样例路由</th><th scope="col">操作</th></tr></thead><tbody>
          <tr v-for="item in samples" :key="item.id" class="exp-row" :class="{ 'is-selected': fixture === item.id }" @click="fixture = item.id"><td><strong>{{ item.id }}</strong></td><td>{{ item.question }}</td><td>{{ item.reference }}</td><td><Tag :tone="item.reference === item[mode] ? 'ok' : 'warn'">{{ item[mode] }}</Tag></td><td><button type="button" class="link-text" :aria-label="'选中样例 ' + item.id" :aria-pressed="fixture === item.id" @click.stop="fixture = item.id">{{ fixture === item.id ? '已选中' : '选中样例' }}</button></td></tr>
        </tbody></table></div><EmptyState v-else title="没有符合条件的样例" />
      </Panel>
      <Panel title="多智能体工作流" class="agent-topology-panel" description="选择节点查看职责，回放后高亮所选样例的路径。">
        <template #actions><Tag :tone="replayed ? 'info' : 'neutral'" dot>{{ replayStatus }}</Tag></template>
        <AgentTopology :agents="session.data?.agents ?? []" :participants="participants" />
      </Panel>
      <div class="two-col" aria-label="评测样例详情">
        <Panel title="工作流回放" :description="scenario.id + ' · ' + scenario.question">
          <template #actions><button class="btn primary small" :disabled="!samples.length || !nodes.length" @click="replayed = true; step = 0"><Play :size="15" /> 回放样例</button></template>
          <Workflow v-if="replayed && nodes.length" :nodes="nodes" :selected-step="step" @select-step="step = $event" />
          <EmptyState v-else title="等待回放" detail="选中一个案例后，回放它的预置节点顺序。" />
          <button v-if="replayed && nodes.length > 1" class="btn secondary small" :disabled="step >= nodes.length - 1" @click="step++">下一节点 <ArrowRight :size="15" /></button>
        </Panel>
        <Panel title="工具调用与样例结果" description="节点配置与预设评测记录。">
          <div v-if="replayed && nodes[step]" class="surface-block" aria-live="polite"><strong>{{ nodes[step].tool }}</strong><dl class="kv-list"><div><dt>预期路由</dt><dd>{{ scenario.reference }}</dd></div><div><dt>样例路由</dt><dd>{{ observedRoute }}</dd></div><div><dt>样例任务结果</dt><dd><Tag :tone="passed ? 'ok' : 'warn'">{{ passed ? '已完成' : '未完成' }}</Tag></dd></div><div><dt>示例耗时</dt><dd>{{ scenario.sampleTime[mode === 'single' ? 0 : 1] }} ms</dd></div></dl></div>
          <EmptyState v-else title="还没有回放记录" />
        </Panel>
      </div>
      <div class="inline-notice sensor-notice"><Tag tone="info" dot>合成评测样例</Tag><span>路由与完成率来自 {{ evaluationCases.length }} 条预设样例，响应时间为示例值。</span></div>
    </div>
  </div>
</template>

<style scoped>
.exp-row { cursor: pointer; }
.exp-row.is-selected td { background: var(--surface-soft); }
.exp-row.is-selected td:first-child { box-shadow: inset 3px 0 0 var(--ink); }
</style>
