<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Activity, AudioLines, Camera, ChevronRight, Languages, Plus, Radio, ShieldCheck } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import Modal from '../../components/common/Modal.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import SegmentedControl from '../../components/common/SegmentedControl.vue'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import { useSession } from '../../stores/session'
import { mockMode } from '../../api'
import type { Channel, Sensor, Severity } from '../../types'

const TrendChart = defineAsyncComponent(() => import('../../components/charts/TrendChart.vue'))

const session = useSession()
const route = useRoute()
const router = useRouter()
const data = computed(() => session.data!)
const icons = { 语音: AudioLines, 摄像头: Camera, 环境: Activity }
const channelNames = { 语音: '语音感知', 摄像头: '视觉感知', 环境: '环境感知' }
const channelDescs = {
  语音: '识别日常求助、情绪波动与方言对话意图',
  摄像头: '仅在授权后用于居家安全状态监测',
  环境: '统计居家活动时长与作息节律变化',
}
const filters = [{ value: '', label: '全部' }, { value: '语音', label: '语音' }, { value: '摄像头', label: '视觉' }, { value: '环境', label: '环境' }] as const
const severityTones = { 信息: 'info', 关注: 'warn', 优先: 'risk' } as const
const active = computed(() => data.value.sensors.filter((item) => item.enabled))
const simulate = ref(false)
const channel = ref<Channel>('环境')
const level = ref<Severity>('关注')
const changing = ref<Sensor>()
const selection = ref<Channel | ''>('')
const events = computed(() => data.value.sensorEvents.filter((item) => !selection.value || item.channel === selection.value))
const focusedEvent = computed(() => data.value.sensorEvents.find((item) => item.id === route.query.event))
const taskByEvent = computed(() => new Map(data.value.traces.flatMap((trace) => trace.source?.kind === 'sensor' ? [[trace.source.id, trace.id] as const] : [])))
const channelEvents = computed(() => ({
  语音: data.value.sensorEvents.filter((item) => item.channel === '语音'),
  摄像头: data.value.sensorEvents.filter((item) => item.channel === '摄像头'),
  环境: data.value.sensorEvents.filter((item) => item.channel === '环境'),
}))
const latestEvent = computed(() => data.value.sensorEvents[0])

async function publish() {
  if (await session.change({ type: 'sensor.sample', channel: channel.value, level: level.value }, '已注入模拟事件，可前往预警中心确认')) simulate.value = false
}
async function change() {
  if (changing.value && await session.change({ type: 'sensor.toggle', id: changing.value.id }, '演示授权已更新')) changing.value = undefined
}
</script>

<template>
  <div class="stack">
    <PageHeader title="多模态感知" description="管理语音、视觉与环境采集授权，追踪感知事件进入照护流程的路径。">
      <RouterLink class="btn secondary" to="/family/dialect"><Languages :size="16" />方言识别中心</RouterLink>
      <button v-if="mockMode" class="btn primary" :disabled="!active.length" @click="channel = active[0].channel; simulate = true"><Plus :size="17" /> 注入模拟事件</button>
    </PageHeader>

    <!-- 3-Column Sensor Overview Strip -->
    <section class="kpi-strip cols-3" aria-label="感知通道概览">
      <div class="kpi-cell">
        <div class="kpi-head"><span>已开启通道</span><span class="kpi-icon-badge is-ok"><ShieldCheck :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="active.length" /></strong><small>/ {{ data.sensors.length }} 路</small></div>
        <div class="kpi-foot"><span>{{ mockMode ? '模拟采集授权状态' : '设备档案配置状态' }}</span></div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-head"><span>累计感知事件</span><span class="kpi-icon-badge"><Radio :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="data.sensorEvents.length" /></strong><small>条</small></div>
        <div class="kpi-foot"><span>已自动关联预警与智能体流程</span></div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-head"><span>最近触发通道</span><span class="kpi-icon-badge"><Activity :size="15" /></span></div>
        <div class="kpi-num"><strong class="sensor-latest-kpi">{{ latestEvent ? channelNames[latestEvent.channel] : '暂无' }}</strong></div>
        <div class="kpi-foot"><span>{{ latestEvent ? `${latestEvent.time} · ${latestEvent.title}` : '等待感知事件记录' }}</span></div>
      </div>
    </section>

    <div class="inline-notice sensor-notice">
      <Tag tone="info" dot>{{ mockMode ? '演示数据' : '设备档案' }}</Tag>
      <span>{{ mockMode ? '采集授权与事件来自本机模拟器，物理传感器尚未接入。' : '设备配置来自业务数据库，实时硬件采集待接入。' }}</span>
    </div>

    <div class="three-col">
      <Panel v-for="item in data.sensors" :key="item.id" class="sensor-card" :class="{ 'is-enabled': item.enabled, 'is-selected': selection === item.channel }" :data-channel="item.channel">
        <div class="sensor-card-head">
          <span class="icon-box channel-icon"><component :is="icons[item.channel]" :size="20" /></span>
          <div class="sensor-head-copy">
            <div class="row">
              <h2>{{ channelNames[item.channel] }}</h2>
              <Tag :tone="item.enabled ? 'ok' : 'neutral'" dot>{{ item.enabled ? '已授权' : '已关闭' }}</Tag>
            </div>
            <p>{{ item.name }}</p>
          </div>
        </div>
        <p class="sensor-desc">{{ channelDescs[item.channel] }}</p>
        <dl class="sensor-properties">
          <div><dt>物理设备</dt><dd>待接入</dd></div>
          <div><dt>通道事件</dt><dd>{{ channelEvents[item.channel].length }} 条</dd></div>
        </dl>
        <div class="sensor-card-foot">
          <button type="button" class="link-text" :aria-pressed="selection === item.channel" @click="selection = selection === item.channel ? '' : item.channel">
            {{ selection === item.channel ? '显示全部事件' : '仅看此通道事件' }} <ChevronRight :size="15" />
          </button>
          <button
            type="button"
            class="btn small"
            :class="item.enabled ? 'secondary' : 'primary'"
            :aria-label="channelNames[item.channel] + (item.enabled ? '：关闭演示授权' : '：开启演示授权')"
            @click="changing = item"
          >
            {{ item.enabled ? '关闭授权' : '开启授权' }}
          </button>
        </div>
      </Panel>
    </div>

    <div class="dashboard-grid sensors-grid">
      <Panel title="历史活动趋势" :description="mockMode ? '近 7 天模拟活动时长' : '近 7 天家属登记活动时长'">
        <TrendChart :labels="data.trends.slice(-7).map((item) => item.date)" :series="[{ name: mockMode ? '环境活动样例' : '家属登记活动', values: data.trends.slice(-7).map((item) => item.activity) }]" unit=" 分钟" />
      </Panel>
      <Panel title="感知事件时间线" :description="events.length + ' 条记录 · 按时间倒序'">
        <template #actions>
          <SegmentedControl v-model="selection" label="筛选感知通道" :options="filters" />
        </template>
        <ol v-if="events.length" class="care-timeline" aria-label="模拟感知事件">
          <li v-for="item in events.slice(0, 8)" :key="item.id" :data-channel="item.channel">
            <span class="icon-box channel-icon"><component :is="icons[item.channel]" :size="16" /></span>
            <div class="timeline-copy">
              <small>{{ item.time }} · {{ channelNames[item.channel] }}</small>
              <strong>{{ item.title }}</strong>
              <p>{{ item.note }}</p>
              <RouterLink v-if="taskByEvent.has(item.id)" class="link-text source-link" :to="{ path: '/family/agents', query: { trace: taskByEvent.get(item.id) } }">查看协作任务 <ChevronRight :size="14" /></RouterLink>
            </div>
            <Tag v-if="item.level" :tone="severityTones[item.level]">{{ item.level }}</Tag>
          </li>
        </ol>
        <EmptyState v-else title="该通道暂无感知事件" />
      </Panel>
    </div>

    <Modal v-if="focusedEvent" title="感知事件详情" @close="router.replace({ query: { ...route.query, event: undefined } })">
      <div class="surface-block" :data-channel="focusedEvent.channel">
        <div class="row"><span class="icon-box channel-icon"><component :is="icons[focusedEvent.channel]" :size="18" /></span><strong>{{ focusedEvent.title }}</strong><Tag tone="info">演示数据</Tag></div>
        <p>{{ focusedEvent.time }} · {{ channelNames[focusedEvent.channel] }}<template v-if="focusedEvent.level"> · {{ focusedEvent.level }}</template></p>
        <p>{{ focusedEvent.note }}</p>
      </div>
      <RouterLink v-if="taskByEvent.has(focusedEvent.id)" class="link-text justify-self-start" :to="{ path: '/family/agents', query: { trace: taskByEvent.get(focusedEvent.id) } }">打开关联协作任务 <ChevronRight :size="15" /></RouterLink>
    </Modal>
    <Modal v-if="simulate" title="注入模拟事件" submit="生成事件" :busy="session.saving" @close="simulate = false" @submit="publish"><div class="form-grid"><label>感知通道<select v-model="channel"><option v-for="item in active" :key="item.id">{{ item.channel }}</option></select></label><label>演示风险等级<select v-model="level"><option>信息</option><option>关注</option><option>优先</option></select></label></div><p>生成一条演示预警与 Agent 路由记录，交给家属人工确认。</p></Modal>
    <Modal v-if="changing" title="修改采集演示授权" submit="确认修改" :busy="session.saving" @close="changing = undefined" @submit="change"><p>将{{ changing.enabled ? '关闭' : '开启' }}{{ changing.channel }}通道的模拟输入权限。此设置只影响本机演示。</p></Modal>
  </div>
</template>

<style scoped>
.sensor-latest-kpi { font-size: clamp(20px, 2.2vw, 26px) !important; }
.sensors-grid { margin-top: 0; align-items: start; }
.sensor-card { transition: border-color 180ms var(--ease-ui), box-shadow 180ms var(--ease-ui), transform 180ms var(--ease-ui); }
.sensor-card:hover { border-color: var(--line-strong); transform: translateY(-1px); }
.sensor-card.is-selected { border-color: var(--ink); box-shadow: var(--shadow-hover); }
.sensor-head-copy { flex: 1; min-width: 0; }
.sensor-desc { color: var(--muted); font-size: 12.5px; line-height: 1.5; margin-top: 10px; }
</style>
