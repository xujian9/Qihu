<script setup lang="ts">
import { computed, ref } from 'vue'
import { AlertTriangle, Bell, CheckCircle2, Clock3, Plus, Settings2, ShieldCheck } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import Modal from '../../components/common/Modal.vue'
import ListControls from '../../components/common/ListControls.vue'
import Pager from '../../components/common/Pager.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import ProgressTrack from '../../components/common/ProgressTrack.vue'
import { useList } from '../../composables/list'
import { useSession } from '../../stores/session'
import { errorMessage, mockMode } from '../../api'
import { care } from '../../api/care'
import { useFeedback } from '../../stores/feedback'
import type { CareEvent } from '../../types'

const session = useSession()
const data = computed(() => session.data!)
const levels = { 优先: 'risk', 关注: 'warn', 信息: 'info' } as const
const source = computed(() => data.value.alerts)
const acknowledged = computed(() => source.value.filter((item) => item.status === '已确认').length)
const pendingCount = computed(() => source.value.length - acknowledged.value)
const urgentCount = computed(() => source.value.filter((item) => item.status === '待确认' && item.level === '优先').length)
const ackRate = computed(() => source.value.length ? Math.round((acknowledged.value / source.value.length) * 100) : 100)
const statusCounts = computed(() => ({ '': source.value.length, 已确认: acknowledged.value, 待确认: pendingCount.value }))
const { query, filter, descending, page, pages, rows, count } = useList(source, {
  haystack: (item) => item.title + item.detail + item.level + (item.resolution || ''),
  filter: (item) => item.status,
  sort: (item) => item.time,
})

const selected = ref<CareEvent>()
const note = ref('')
const quickResolutions = [
  '已电话联系老人核实，目前居家安全平稳。',
  '情况属实，已通知家人前往查看并跟进。',
  '【误报申诉】经核实为环境误触/误报，已申诉归档。',
]
const config = ref(false)
const appNotice = ref(false)
const email = ref(false)
const event = ref<{ title: string; detail: string; category: string; severity: string; activity_minutes: number }>()
const submitting = ref(false)
const eventError = ref('')

function openEvent() {
  eventError.value = ''
  event.value = { title: '', detail: '', category: 'observation', severity: '信息', activity_minutes: 0 }
}

async function record() {
  if (!event.value || !session.account) return
  submitting.value = true
  eventError.value = ''
  try {
    await care.recordEvent(session.account, { ...event.value, activity_minutes: event.value.category === 'activity' ? event.value.activity_minutes : 0 })
    event.value = undefined
    const problem = await session.load(true)
    useFeedback().show(problem ? { kind: 'error', title: '事件已保存，刷新失败', detail: problem } : { kind: 'success', title: '照护事件已登记' })
  } catch (error) { eventError.value = errorMessage(error) }
  finally { submitting.value = false }
}

function openConfig() {
  appNotice.value = data.value.preferences.appNotice
  email.value = data.value.preferences.email
  config.value = true
}

async function confirm() {
  if (selected.value && await session.change({ type: 'alert.ack', id: selected.value.id, resolution: note.value }, '预警已确认并记录处理结果')) selected.value = undefined
}

async function save() {
  if (await session.change({ type: 'preferences', value: { appNotice: appNotice.value, email: email.value } }, '演示通知设置已保存')) config.value = false
}
</script>

<template>
  <div class="stack">
    <PageHeader title="智能预警" description="分级核实居家照护事件、记录人工处理结果并跟踪闭环状态。">
      <button v-if="!mockMode" class="btn primary" @click="openEvent"><Plus :size="17" />登记照护事件</button>
      <button class="btn secondary" @click="openConfig"><Settings2 :size="17" /> 通知配置</button>
    </PageHeader>

    <!-- 4-Column Alert Triage KPI Strip -->
    <section class="kpi-strip" aria-label="预警状态概览">
      <button type="button" class="kpi-cell" :class="{ 'is-active': filter === '待确认' }" @click="filter = filter === '待确认' ? '' : '待确认'; page = 1">
        <div class="kpi-head"><span>待核实预警</span><span class="kpi-icon-badge" :class="pendingCount ? 'is-warn' : 'is-ok'"><Clock3 :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="pendingCount" /></strong><small>件</small></div>
        <div class="kpi-foot"><span :class="{ 'is-warn': pendingCount > 0 }">{{ pendingCount ? '点击筛选待处理项' : '当前无待核实预警' }}</span></div>
      </button>
      <div class="kpi-cell">
        <div class="kpi-head"><span>优先级别</span><span class="kpi-icon-badge" :class="urgentCount ? 'is-warn' : ''"><AlertTriangle :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="urgentCount" /></strong><small>件</small></div>
        <div class="kpi-foot"><span :class="{ 'is-warn': urgentCount > 0 }">{{ urgentCount ? '建议优先联系确认' : '暂无高优先事件' }}</span></div>
      </div>
      <button type="button" class="kpi-cell" :class="{ 'is-active': filter === '已确认' }" @click="filter = filter === '已确认' ? '' : '已确认'; page = 1">
        <div class="kpi-head"><span>已核实闭环</span><span class="kpi-icon-badge is-ok"><CheckCircle2 :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="acknowledged" /></strong><small>/ {{ source.length }} 件</small></div>
        <div class="kpi-foot"><span>点击查看已处理记录</span></div>
      </button>
      <div class="kpi-cell">
        <div class="kpi-head"><span>核实完成率</span><span class="kpi-icon-badge"><ShieldCheck :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="ackRate" /></strong><small>%</small></div>
        <ProgressTrack label="事件核实进度" :value="acknowledged" :max="Math.max(1, source.length)" :value-text="acknowledged + ' 项已核实，共 ' + source.length + ' 项'" />
      </div>
    </section>

    <div class="dashboard-grid alerts-grid">
      <Panel title="预警分诊队列" :description="mockMode ? '模拟事件需由家属人工核实确认' : '家属登记与系统生成的关注和优先事件'">
        <ListControls
          v-model:query="query"
          v-model:filter="filter"
          v-model:descending="descending"
          :filters="['待确认', '已确认']"
          :state-counts="statusCounts"
          placeholder="搜索标题、详情或风险等级"
          sortable
        />

        <div v-if="rows.length" class="triage-list">
          <article v-for="item in rows" :key="item.id" class="triage-card" :class="['level-' + levels[item.level], { 'is-done': item.status === '已确认' }]">
            <div class="triage-head">
              <span class="icon-box" :class="levels[item.level]"><Bell :size="17" /></span>
              <div class="triage-title">
                <div class="triage-badges">
                  <strong>{{ item.title }}</strong>
                  <Tag :tone="levels[item.level]">{{ item.level }}</Tag>
                  <Tag :tone="item.status === '已确认' ? 'ok' : 'warn'" dot>{{ item.status }}</Tag>
                </div>
                <small>{{ item.time }}</small>
              </div>
              <button
                type="button"
                class="btn small"
                :class="item.status === '待确认' ? 'primary' : 'secondary'"
                @click="note = ''; selected = item"
              >
                {{ item.status === '待确认' ? '立即核实' : '查看详情' }}
              </button>
            </div>
            <p class="triage-detail">{{ item.detail }}</p>
            <div v-if="item.resolution" class="triage-resolution">
              <ShieldCheck :size="14" />
              <span><strong>处理结论：</strong>{{ item.resolution }}</span>
            </div>
          </article>
        </div>
        <EmptyState v-else title="没有匹配的预警" detail="当前筛选条件下暂无预警记录。" />
        <Pager v-model="page" :count="count" :pages="pages" />
      </Panel>

      <Panel title="处理闭环时间线" description="按时间记录每次人工核实与跟进结果">
        <ol v-if="data.alerts.length" class="care-timeline">
          <li v-for="item in data.alerts.slice(0, 7)" :key="item.id">
            <span class="icon-box" :class="item.status === '已确认' ? 'ok' : 'warn'"><ShieldCheck :size="16" /></span>
            <div class="timeline-copy">
              <small>{{ item.confirmedAt || item.time }}</small>
              <strong>{{ item.title }}</strong>
              <p>{{ item.resolution || '等待家属人工核实并填写处理结果' }}</p>
            </div>
            <Tag :tone="item.status === '已确认' ? 'ok' : 'warn'" dot>{{ item.status }}</Tag>
          </li>
        </ol>
        <EmptyState v-else title="还没有处理记录" />
      </Panel>
    </div>

    <Modal v-if="selected" :title="selected.title" :submit="selected.status === '待确认' ? '确认已核实' : undefined" :busy="session.saving" @close="selected = undefined" @submit="confirm">
      <div class="row">
        <Tag :tone="levels[selected.level]">{{ selected.level }}</Tag>
        <Tag :tone="selected.status === '已确认' ? 'ok' : 'warn'" dot>{{ selected.status }}</Tag>
        <span class="muted">{{ selected.time }}</span>
      </div>
      <p class="surface-block">{{ selected.detail }}</p>
      <div v-if="selected.status === '待确认'" class="stack">
        <div class="quick-resolutions" aria-label="快捷核实与误报申诉">
          <button v-for="tpl in quickResolutions" :key="tpl" type="button" class="quick-res-pill" @click="note = tpl">{{ tpl }}</button>
        </div>
        <label>人工处理结果或误报申诉说明<textarea v-model="note" rows="3" placeholder="填写与家人核实后的结果，若为误报可直接点击上方误报申诉" required maxlength="300"></textarea></label>
      </div>
      <div v-else class="surface-block"><strong>核实结果</strong><p>{{ selected.resolution }}</p></div>
    </Modal>

    <Modal v-if="config" title="演示通知配置" submit="保存设置" :busy="session.saving" @close="config = false" @submit="save">
      <p class="inline-notice">以下设置用于演示；系统不会从 P0 发送邮件或外部通知。</p>
      <label class="check"><input v-model="appNotice" type="checkbox" /> 站内预警通知</label>
      <label class="check"><input v-model="email" type="checkbox" /> 邮件提醒配置</label>
    </Modal>

    <Modal v-if="event" title="登记照护事件" submit="保存事件" :busy="submitting" @close="event = undefined" @submit="record">
      <label>标题<input v-model="event.title" required maxlength="120" /></label>
      <label>事件详情<textarea v-model="event.detail" required rows="3" maxlength="1500"></textarea></label>
      <div class="form-grid">
        <label>事件分类<select v-model="event.category"><option value="observation">日常观察</option><option value="activity">居家活动</option><option value="safety">居家安全</option></select></label>
        <label>关注程度<select v-model="event.severity"><option>信息</option><option>关注</option><option>优先</option></select></label>
      </div>
      <label v-if="event.category === 'activity'">活动分钟<input v-model.number="event.activity_minutes" type="number" min="0" max="1440" required /></label>
      <p v-if="eventError" class="inline-notice risk" role="alert">{{ eventError }}</p>
    </Modal>
  </div>
</template>

<style scoped>
.alerts-grid { margin-top: 0; align-items: start; }
.triage-list { display: grid; gap: 12px; }
.triage-card {
  position: relative;
  display: grid;
  gap: 10px;
  padding: 16px 18px;
  border-radius: 18px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-left-width: 3px;
  transition: border-color 160ms, background 160ms;
}
.triage-card:hover { background: var(--surface); border-color: var(--line-strong); box-shadow: var(--shadow-soft); }
.triage-card.level-risk { border-left-color: var(--risk-ink); }
.triage-card.level-warn { border-left-color: var(--warn-ink); }
.triage-card.level-info { border-left-color: var(--muted); }
.triage-card.is-done { opacity: .85; }
.triage-head { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.triage-title { flex: 1 1 200px; min-width: 0; display: grid; gap: 3px; }
.triage-badges { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.triage-badges strong { font-size: 15px; font-weight: 680; overflow-wrap: anywhere; }
.triage-title small { color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.triage-detail { color: var(--subtle); font-size: 13.5px; line-height: 1.55; overflow-wrap: anywhere; }
.triage-resolution {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--surface);
  border: 1px solid var(--line);
  color: var(--ok-ink);
  font-size: 12.5px;
  line-height: 1.5;
}
.triage-resolution strong { color: var(--ink); }
.triage-resolution span { color: var(--subtle); }
.quick-resolutions { display: flex; flex-wrap: wrap; gap: 6px; }
.quick-res-pill {
  padding: 5px 11px;
  border-radius: 999px;
  border: 1px solid var(--line-strong);
  background: var(--surface-soft);
  color: var(--subtle);
  font-size: 12px;
  font-weight: 560;
  text-align: left;
  transition: background 150ms, color 150ms, border-color 150ms;
}
.quick-res-pill:hover { background: var(--ink); border-color: var(--ink); color: var(--surface); }
</style>
