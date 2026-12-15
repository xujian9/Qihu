<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ArrowUpRight, Cpu, Download, Layers3, Pause, Play, Plus, SlidersHorizontal } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import Tag from '../../components/common/Tag.vue'
import Modal from '../../components/common/Modal.vue'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import SegmentedControl from '../../components/common/SegmentedControl.vue'
import ProgressTrack from '../../components/common/ProgressTrack.vue'
import ProcessSteps from '../../components/common/ProcessSteps.vue'
import TrendChart from '../../components/charts/TrendChart.vue'
import { exampleLoss } from '../../mocks/study'
import { useSession } from '../../stores/session'
import type { Run, RunConfig } from '../../types'

const session = useSession()
const data = computed(() => session.data!)
const admin = computed(() => session.account?.role === 'admin')
const tab = ref('训练任务')
const tabs = ['训练任务', '数据集', '模型与评估'].map((label) => ({ value: label, label }))
const stages = ['保存配置', '标记待执行', '启动训练'] as const
const draft = ref<RunConfig>()
const selectedRunId = ref<string>()
const selected = computed(() => data.value.runs.find((item) => item.id === selectedRunId.value))
const baseModel = (id: string) => data.value.models.find((item) => item.id === id)
const trainingDataset = (id: string) => data.value.datasets.find((item) => item.id === id)
const evaluationMetrics = ['样本通过率', '照护意图准确率', '推理延迟 P95']
const dataset = ref<{ name: string; count: number; description: string }>()
const step = ref(exampleLoss.length)
const preview = computed(() => exampleLoss.slice(0, step.value))
const labels = computed(() => preview.value.map((_, index) => String(index + 1)))
const series = computed(() => [{ name: 'Loss 样例', values: preview.value }])
const playing = ref(false)
let playback: ReturnType<typeof setInterval> | undefined

function pausePreview() {
  clearInterval(playback)
  playback = undefined
  playing.value = false
}

function playPreview() {
  if (playing.value) { pausePreview(); return }
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    step.value = exampleLoss.length
    return
  }
  if (step.value >= exampleLoss.length) step.value = 2
  playing.value = true
  playback = setInterval(() => {
    step.value++
    if (step.value === exampleLoss.length) pausePreview()
  }, 240)
}
watch(tab, pausePreview)
onBeforeUnmount(pausePreview)

function open() {
  draft.value = { name: '', model: data.value.models[0]?.id || '', dataset: data.value.datasets[0]?.id || '', method: 'LoRA', rank: 16, learningRate: .0002, epochs: 3 }
}
async function save() {
  if (draft.value && await session.change({ type: 'run.create', config: { ...draft.value } }, '训练配置已保存，尚未执行')) draft.value = undefined
}
async function addDataset() {
  if (dataset.value && await session.change({ type: 'dataset.add', ...dataset.value }, '数据集样例已添加')) dataset.value = undefined
}
async function queueRun() {
  if (selected.value) await session.change({ type: 'run.queue', id: selected.value.id }, '已标记待执行，尚未启动训练')
}
function exportConfig(item: Run) {
  const blob = new Blob([JSON.stringify({
    stage: 'P0',
    configuration: item.config,
    baseModel: data.value.models.find((model) => model.id === item.config.model)?.name,
    dataset: data.value.datasets.find((entry) => entry.id === item.config.dataset)?.name,
  }, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'qihu-training-config.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
</script>

<template>
  <div>
    <PageHeader title="模型训练" description="配置适配器训练，查阅模型版本与评测状态。">
      <button v-if="admin" class="btn primary" @click="open"><Plus :size="18" />新建训练配置</button><RouterLink v-else class="btn secondary" to="/login?role=admin&next=/admin/models">使用管理员配置</RouterLink>
    </PageHeader>
    <div class="stack">
      <section class="kpi-strip cols-3" aria-label="训练资源概览">
        <div class="kpi-cell">
          <div class="kpi-head"><span>基础模型候选</span><span class="kpi-icon-badge"><Layers3 :size="15" /></span></div>
          <div class="kpi-num"><strong class="train-kpi-text">{{ data.models[0]?.name || '待选型' }}</strong></div>
          <div class="kpi-foot"><span>共 {{ data.models.length }} 个可选基座版本</span></div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-head"><span>算力资源状态</span><span class="kpi-icon-badge"><Cpu :size="15" /></span></div>
          <div class="kpi-num"><strong class="train-kpi-text">未连接 GPU</strong></div>
          <div class="kpi-foot"><span>支持导出配置至受控云 GPU 执行</span></div>
        </div>
        <div class="kpi-cell">
          <div class="kpi-head"><span>本机训练配置</span><span class="kpi-icon-badge"><SlidersHorizontal :size="15" /></span></div>
          <div class="kpi-num"><strong><AnimatedNumber :value="data.runs.length" /></strong><small>项 · {{ data.runs.filter((item) => item.status === '待执行').length }} 项待执行</small></div>
          <div class="kpi-foot"><span>严格受控，禁止普通家属触发</span></div>
        </div>
      </section>
      <div>
        <div class="component-toolbar"><SegmentedControl v-model="tab" label="训练中心栏目" :options="tabs" /></div>
        <div v-if="tab === '训练任务'" class="two-col">
          <Panel title="训练任务列表" description="本机训练草案与待执行配置">
            <template #actions><Tag dot>执行器未连接</Tag></template>
            <div v-if="data.runs.length" class="training-queue">
              <button v-for="item in data.runs" :key="item.id" class="record record-button task-choice" type="button" @click="selectedRunId = item.id">
                <span class="record-main"><strong>{{ item.config.name }}</strong><small>{{ baseModel(item.config.model)?.name || '基础模型待配置' }} · {{ item.time }}</small>
                  <span class="training-code">{{ item.config.method }} · Rank {{ item.config.rank }} · {{ item.config.epochs }} epochs</span></span>
                <span class="training-task-state"><Tag :tone="item.status === '待执行' ? 'info' : 'neutral'">{{ item.status }}</Tag><small>训练未开始</small></span>
                <ArrowUpRight :size="15" />
              </button>
            </div>
            <EmptyState v-if="!data.runs.length" title="还没有训练配置" detail="创建一份 LoRA 或 QLoRA 草案后，可检查参数并导出 JSON。" />
          </Panel>
          <Panel title="Loss 曲线" description="预置样例 · 实际训练未开始">
            <template #actions><button class="btn secondary small" @click="playPreview"><Pause v-if="playing" :size="16" /><Play v-else :size="16" />{{ playing ? '暂停回放' : '回放样例' }}</button></template>
            <TrendChart :labels="labels" :series="series" />
            <div class="loss-scrubber"><label for="loss-step">预览步数 <strong>{{ step }} / {{ exampleLoss.length }}</strong></label><input id="loss-step" v-model.number="step" type="range" min="2" :max="exampleLoss.length" @input="pausePreview" /></div>
            <ProgressTrack label="样例回放进度" :value="step" :max="exampleLoss.length" :value-text="'第 ' + step + ' / ' + exampleLoss.length + ' 步'" />
          </Panel>
        </div>
        <Panel v-else-if="tab === '数据集'" title="示例数据目录" description="显示配置引用与合成样本规模。">
          <template #actions><button v-if="admin" class="btn secondary small" @click="dataset = { name: '', count: 10, description: '' }"><Plus :size="16" />登记目录</button></template>
          <div v-for="item in data.datasets" :key="item.id" class="record"><span class="icon-box"><Layers3 :size="17" /></span><div class="record-main"><strong>{{ item.name }}</strong><p>{{ item.description }}</p></div><Tag tone="info">{{ item.count }} 条声明样本</Tag></div>
        </Panel>
        <div v-else class="two-col">
          <Panel title="模型版本" description="基座候选与计划版本"><div v-for="item in data.models" :key="item.id" class="record"><span class="icon-box"><Layers3 :size="17" /></span><div class="record-main"><strong>{{ item.name }}</strong><p>{{ item.description }}</p></div><Tag>{{ item.version }}</Tag></div><EmptyState v-if="!data.models.length" title="暂无模型版本" /></Panel>
          <Panel title="评测指标" description="关联训练产物后才会生成结果">
            <template #actions><Tag dot>未评测</Tag></template>
            <dl class="training-evaluation"><div v-for="metric in evaluationMetrics" :key="metric"><dt>{{ metric }}</dt><dd aria-label="暂无结果">—</dd></div></dl>
            <RouterLink v-if="admin" to="/admin/experiments" class="link-text">查看 Agent 评测样例 <ArrowUpRight :size="16" /></RouterLink>
          </Panel>
        </div>
      </div>
    </div>
    <Modal v-if="draft" title="新建训练配置" submit="保存配置" :busy="session.saving" @close="draft = undefined" @submit="save">
      <label>任务名称<input v-model="draft.name" placeholder="例如：居家陪伴 LoRA 草案" maxlength="60" required /></label>
      <div class="form-grid"><label>基础模型<select v-model="draft.model" required><option v-for="item in data.models" :key="item.id" :value="item.id">{{ item.name }}</option></select></label><label>数据集<select v-model="draft.dataset" required><option v-for="item in data.datasets" :key="item.id" :value="item.id">{{ item.name }}</option></select></label></div>
      <div class="form-grid"><label>训练方法<select v-model="draft.method"><option>LoRA</option><option>QLoRA</option></select></label><label>适配器 Rank<input v-model.number="draft.rank" type="number" min="1" max="256" required /></label><label>学习率<input v-model.number="draft.learningRate" type="number" min="0.0000001" max="1" step="any" required /></label><label>训练轮数<input v-model.number="draft.epochs" type="number" min="1" max="30" required /></label></div>
    </Modal>
    <Modal v-if="selected" :title="selected.config.name" :submit="admin && selected.status === '配置已保存' ? '标记待执行' : undefined" :busy="session.saving" @close="selectedRunId = undefined" @submit="queueRun">
      <ProcessSteps label="配置流程" :steps="stages" :completed="selected.status === '待执行' ? 2 : 1" :active="session.saving ? 1 : undefined" />
      <dl class="kv-list"><div><dt>基础模型</dt><dd>{{ baseModel(selected.config.model)?.name || selected.config.model }}</dd></div><div><dt>数据集</dt><dd>{{ trainingDataset(selected.config.dataset)?.name || selected.config.dataset }}</dd></div><div><dt>状态</dt><dd>{{ selected.status }}</dd></div><div><dt>方法 / Rank</dt><dd class="training-code">{{ selected.config.method }} / {{ selected.config.rank }}</dd></div><div><dt>学习率 / 轮数</dt><dd class="training-code">{{ selected.config.learningRate }} / {{ selected.config.epochs }}</dd></div><div><dt>实际训练进度</dt><dd>未开始</dd></div></dl>
      <div><button class="btn secondary" type="button" @click="exportConfig(selected)"><Download :size="17" />导出配置</button></div>
    </Modal>
    <Modal v-if="dataset" title="登记演示数据目录" submit="保存目录" :busy="session.saving" @close="dataset = undefined" @submit="addDataset"><label>目录名称<input v-model="dataset.name" required maxlength="70" /></label><label>声明样本数<input v-model.number="dataset.count" type="number" min="1" max="1000000" required /></label><label>样本说明<textarea v-model="dataset.description" rows="3" required maxlength="400"></textarea></label></Modal>
  </div>
</template>

<style scoped>
.train-kpi-text { font-size: clamp(18px, 2vw, 24px) !important; }
</style>
