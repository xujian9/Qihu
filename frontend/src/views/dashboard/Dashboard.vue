<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { Activity, ArrowDownRight, ArrowRight, ArrowUpRight, Bell, Brain, CalendarDays, Check, ChevronRight, Clock3, Coffee, Headphones, Images, MessageCircle, Mic, Plus, RefreshCw, ShieldCheck, Smartphone, Sparkles, Utensils } from 'lucide-vue-next'
import Panel from '../../components/common/Panel.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import Tag from '../../components/common/Tag.vue'
import ReminderForm from '../../components/common/ReminderForm.vue'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import ProgressTrack from '../../components/common/ProgressTrack.vue'
import SegmentedControl from '../../components/common/SegmentedControl.vue'
import AiCareStatus from './AiCareStatus.vue'
import UsageSheet from './UsageSheet.vue'
import { mockMode } from '../../api'
import { dayKey } from '../../api/errors'
import { useFeedback } from '../../stores/feedback'
import { useSession } from '../../stores/session'
import type { Reminder } from '../../types'

const TrendChart = defineAsyncComponent(() => import('../../components/charts/TrendChart.vue'))

const session = useSession()
const feedback = useFeedback()
const data = computed(() => session.data!)
const days = ref<7 | 14>(7)
const periods = [{ value: 7, label: '近 7 天' }, { value: 14, label: '近 14 天' }] as const
const agendaTab = ref<'all' | 'todo' | 'done'>('all')
const showReminder = ref(false)
const showUsage = ref(false)
const savingReminder = ref<string>()
const syncedTime = ref('')
const refreshState = ref<'idle' | 'loading' | 'success' | 'error'>('idle')

const today = new Date()
const hour = today.getHours()
const greeting = hour < 6 ? '夜深了' : hour < 12 ? '上午好' : hour < 14 ? '中午好' : hour < 18 ? '下午好' : '晚上好'
const date = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric' }).format(today) + ' · ' + new Intl.DateTimeFormat('zh-CN', { weekday: 'long' }).format(today)

const person = computed(() => data.value.person)
const reminders = computed(() => [...data.value.reminders].sort((a, b) => a.time.localeCompare(b.time)))
const filteredReminders = computed(() => {
  if (agendaTab.value === 'todo') return reminders.value.filter((item) => !item.done)
  if (agendaTab.value === 'done') return reminders.value.filter((item) => item.done)
  return reminders.value
})
const completed = computed(() => reminders.value.filter((item) => item.done).length)
const percentComplete = computed(() => reminders.value.length ? Math.round(completed.value / reminders.value.length * 100) : 0)
const pending = computed(() => data.value.alerts.filter((item) => item.status === '待确认'))
const priority = computed(() => pending.value.find((item) => item.level === '优先') || pending.value[0])
const chats = computed(() => data.value.chats.filter((item) => item.day ? item.day === dayKey() : !item.time.includes('昨日')))
const careRecords = computed(() => data.value.careRecords ?? data.value.alerts)
const samples = computed(() => data.value.trends.slice(-days.value))
const sparkBars = computed(() => {
  const recent = data.value.trends.slice(-7).map((item) => item.activity)
  const peak = Math.max(1, ...recent)
  return recent.map((val) => Math.max(18, Math.round((val / peak) * 100)))
})
const peakActivity = computed(() => samples.value.length ? Math.max(...samples.value.map((item) => item.activity)) : 0)
const trendLabels = computed(() => samples.value.map((item) => item.date))
const trendSeries = computed(() => [
  { name: '居家活动', values: samples.value.map((item) => item.activity) },
  ...(mockMode ? [{ name: '陪伴对话', values: samples.value.map((item) => item.companion) }] : []),
])
const latest = computed(() => data.value.trends.at(-1)?.activity ?? 0)
const average = computed(() => samples.value.length ? Math.round(samples.value.reduce((sum, item) => sum + item.activity, 0) / samples.value.length) : 0)
const comparison = computed(() => {
  const previous = data.value.trends.slice(-days.value * 2, -days.value)
  if (previous.length !== days.value || samples.value.length !== days.value) return null
  const previousAverage = Math.round(previous.reduce((sum, item) => sum + item.activity, 0) / previous.length)
  return average.value - previousAverage
})

const dailyBrief = computed(() => {
  const parts: string[] = []
  if (reminders.value.length) parts.push(`今日已完成 ${completed.value}/${reminders.value.length} 项生活安排`)
  if (data.value.chats[0]) parts.push(`最近一次陪伴对话在 ${data.value.chats[0].time}`)
  if (pending.value.length) parts.push(`有 ${pending.value.length} 件预警等待家属核实`)
  else parts.push('目前居家状态平稳安心')
  return parts.join('，') + '。'
})

const icons = { 饮水: Coffee, 用餐: Utensils, 活动: Activity, 日程: CalendarDays }
const metrics = computed(() => [
  { kind: 'activity', label: '今日居家活动', value: latest.value, suffix: '分钟', detail: comparison.value !== null ? `较上周期 ${comparison.value >= 0 ? '+' : ''}${comparison.value} 分钟` : '今日累计活动时长', icon: Activity, path: '/family/sensors' },
  { kind: 'companion', label: '今日陪伴对话', value: data.value.todayConversations ?? chats.value.length, suffix: '次', detail: data.value.chats[0] ? `最近 · ${data.value.chats[0].time}` : '老人端语音与文字会话', icon: MessageCircle, path: '/family/voice-consents#conversation-records' },
  { kind: 'alert', label: '待核实预警', value: pending.value.length, suffix: '件', detail: pending.value.length ? '建议尽快查看核实' : '目前居家状态平稳', icon: Bell, path: '/family/alerts' },
  { kind: 'reminder', label: '今日提醒完成', value: completed.value, suffix: `/ ${reminders.value.length} 项`, detail: `完成率 ${percentComplete.value}%`, icon: CalendarDays, path: '/family/reminders' },
])

async function refresh(noticeId?: number) {
  if (session.loading || session.saving) return
  const epoch = session.epoch
  refreshState.value = 'loading'
  const id = feedback.show({ kind: 'pending', title: '正在刷新照护数据', detail: '读取日程、预警和陪伴记录。' }, noticeId)
  const error = await session.load(true)
  if (session.epoch !== epoch) return
  if (error) {
    refreshState.value = 'error'
    feedback.show({ kind: 'error', title: '照护数据刷新失败', detail: error, retry: () => { void refresh(id) } }, id)
    return
  }
  syncedTime.value = new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date())
  refreshState.value = 'success'
  feedback.show({ kind: 'success', title: '照护数据已更新', detail: '日程、预警和陪伴记录已同步。' }, id)
}

async function markReminder(item: Reminder) {
  if (session.loading || session.saving) return
  savingReminder.value = item.id
  try {
    await session.change({ type: 'reminder.toggle', id: item.id }, item.done ? '已撤销提醒完成状态' : '提醒已标为完成')
  } finally {
    savingReminder.value = undefined
  }
}
</script>

<template>
  <div class="dashboard" data-screen-label="家属 · 照护总览">
    <!-- Elevated Executive Warm Hero Banner -->
    <header class="dash-banner">
      <div class="dash-banner-main">
        <RouterLink class="dash-elder-badge" to="/family/elders/lin" aria-label="查看老人档案">
          <span class="dash-avatar-ring" :class="{ 'has-alert': Boolean(priority) }">
            <span class="care-initial">{{ person.name.slice(0, 1) }}</span>
          </span>
          <span class="dash-elder-meta">
            <span class="dash-eyebrow"><Sparkles :size="12" aria-hidden="true" /> {{ date }} · {{ person.age === null ? '年龄待补充' : `${person.age} 岁` }} · {{ person.home }}</span>
            <h1>{{ greeting }}，{{ person.name }}的照护总览</h1>
            <p class="dash-brief">{{ dailyBrief }}</p>
          </span>
        </RouterLink>
      </div>
      <div class="dash-banner-side">
        <RouterLink class="care-summary-alert dash-status-pill" :class="{ 'has-alert': priority }" to="/family/alerts">
          <span class="status-dot" aria-hidden="true" />
          <span>{{ priority?.title || '居家状态平稳' }}</span>
          <ChevronRight :size="14" aria-hidden="true" />
        </RouterLink>
        <div class="dash-hero-actions">
          <button class="icon-btn dash-refresh-icon" aria-label="刷新照护数据" :disabled="session.loading || session.saving" @click="refresh()">
            <RefreshCw :size="16" :class="{ 'feedback-spin': refreshState === 'loading' }" />
          </button>
          <RouterLink class="btn secondary" to="/login?role=elder&switch=1">
            <Smartphone :size="15" /> {{ session.account?.demoSwitch ? '老人端' : '老人端预览' }}
          </RouterLink>
          <button class="btn primary" @click="showReminder = true"><Plus :size="16" /> 添加提醒</button>
        </div>
      </div>
    </header>

    <!-- Row 1: Unified Stripe / Apple 4-Column Stat Strip -->
    <section class="kpi-strip dash-kpi-strip" aria-label="今日照护指标">
      <RouterLink
        v-for="metric in metrics"
        :key="metric.kind"
        :to="metric.path"
        class="kpi-cell"
        :class="['kpi-' + metric.kind, { 'kpi-alert-hot': metric.kind === 'alert' && pending.length > 0 }]"
      >
        <div class="kpi-head">
          <span>{{ metric.label }}</span>
          <span class="kpi-icon-badge" :class="{ 'is-warn': metric.kind === 'alert' && pending.length > 0, 'is-ok': metric.kind === 'activity' }" aria-hidden="true">
            <component :is="metric.icon" :size="15" />
          </span>
        </div>
        <div class="kpi-num-row">
          <div class="kpi-num">
            <strong><AnimatedNumber :value="metric.value" /></strong>
            <small>{{ metric.suffix }}</small>
          </div>
          <div v-if="metric.kind === 'activity' && sparkBars.length" class="kpi-sparkbars" aria-hidden="true">
            <span v-for="(height, idx) in sparkBars" :key="idx" :style="{ height: height + '%' }" :class="{ 'is-last': idx === sparkBars.length - 1 }" />
          </div>
        </div>
        <div v-if="metric.kind === 'reminder'" class="kpi-mini-bar" aria-hidden="true">
          <span :style="{ width: percentComplete + '%' }" />
        </div>
        <div class="kpi-foot">
          <span :class="{ 'is-warn': metric.kind === 'alert' && pending.length > 0 }">{{ metric.detail }}</span>
          <ArrowUpRight :size="14" class="kpi-arrow" aria-hidden="true" />
        </div>
      </RouterLink>
    </section>

    <!-- Quick Action Rail: 4 High-Frequency Shortcuts Above the Fold -->
    <nav class="quick-rail" aria-label="高频照护快捷入口">
      <RouterLink class="quick-link" to="/family/memories"><span class="quick-link-copy"><span class="quick-icon-box"><Brain :size="14" /></span>核实家庭记忆</span><ArrowRight :size="15" /></RouterLink>
      <RouterLink class="quick-link" to="/family/album"><span class="quick-link-copy"><span class="quick-icon-box"><Images :size="14" /></span>家庭相册管理</span><ArrowRight :size="15" /></RouterLink>
      <RouterLink class="quick-link" to="/family/sensors"><span class="quick-link-copy"><span class="quick-icon-box"><ShieldCheck :size="14" /></span>多模态感知授权</span><ArrowRight :size="15" /></RouterLink>
      <button type="button" class="quick-link" @click="showReminder = true"><span class="quick-link-copy"><span class="quick-icon-box"><Clock3 :size="14" /></span>新建生活提醒</span><ArrowRight :size="15" /></button>
    </nav>

    <!-- Row 2: Above-the-Fold Main Focus (Activity Trend + Today's Agenda) -->
    <div class="dashboard-grid">
      <Panel title="居家活动趋势" :description="mockMode ? '每日活动与陪伴时长 · 演示数据' : '每日家属登记的活动时长'">
        <template #actions>
          <SegmentedControl v-model="days" label="趋势时间范围" :options="periods" />
        </template>
        <template v-if="samples.length">
          <div class="chart-summary-bar">
            <div class="chart-summary">
              <strong><AnimatedNumber :value="average" /><small> 分钟 / 日</small></strong>
              <span v-if="comparison !== null" class="chart-delta" :class="{ 'is-up': comparison >= 0 }">
                <component :is="comparison >= 0 ? ArrowUpRight : ArrowDownRight" :size="13" />
                较上周期 {{ comparison > 0 ? '+' : '' }}{{ comparison }} 分钟
              </span>
              <span v-else class="muted">共 {{ samples.length }} 天记录</span>
            </div>
            <span class="chart-peak">周期峰值 <strong>{{ peakActivity }}</strong> 分钟</span>
          </div>
          <TrendChart :labels="trendLabels" :series="trendSeries" unit=" 分钟" />
          <footer class="trend-footer">
            <div class="chart-legend"><span><i></i>居家活动</span><span v-if="mockMode"><i></i>陪伴对话</span></div>
            <button v-if="mockMode" class="link-text" @click="showUsage = true">年度使用 <ArrowUpRight :size="15" /></button>
          </footer>
        </template>
        <EmptyState v-else title="暂无活动记录" />
      </Panel>

      <Panel title="今日安排" :description="completed + ' 项完成 · 共 ' + reminders.length + ' 项'">
        <template #actions>
          <div class="dash-mini-tabs" role="tablist" aria-label="筛选今日安排">
            <button type="button" :class="{ 'is-active': agendaTab === 'all' }" @click="agendaTab = 'all'">全部</button>
            <button type="button" :class="{ 'is-active': agendaTab === 'todo' }" @click="agendaTab = 'todo'">待办 {{ reminders.length - completed }}</button>
            <button type="button" :class="{ 'is-active': agendaTab === 'done' }" @click="agendaTab = 'done'">已完成</button>
          </div>
          <RouterLink to="/family/reminders" class="link-text">全部 <ChevronRight :size="16" /></RouterLink>
        </template>
        <div v-if="reminders.length" class="agenda">
          <div class="agenda-hero-progress">
            <div class="agenda-ring" :style="{ '--ring-pct': percentComplete + '%' }" aria-hidden="true">
              <span>{{ percentComplete }}%</span>
            </div>
            <div class="agenda-ring-copy">
              <strong>{{ completed === reminders.length ? '今日安排已全部完成' : `还有 ${reminders.length - completed} 项待完成` }}</strong>
              <ProgressTrack class="agenda-track" label="提醒完成进度" :value="percentComplete" :max="100" />
            </div>
          </div>
          <div v-for="item in filteredReminders.slice(0, 5)" :key="item.id" class="agenda-row" :class="{ 'is-completed': item.done }">
            <time>{{ item.time }}</time><span class="icon-box"><component :is="icons[item.kind]" :size="16" /></span><strong>{{ item.title }}</strong>
            <button class="agenda-toggle" :class="{ 'is-done': item.done }" :aria-label="(item.done ? '撤销完成：' : '标为完成：') + item.title" :disabled="session.loading || session.saving" @click="markReminder(item)"><Check v-if="item.done && savingReminder !== item.id" :size="13" />{{ savingReminder === item.id ? '保存中…' : item.done ? '已完成' : '标为完成' }}</button>
          </div>
          <p v-if="!filteredReminders.length" class="dash-empty-inline">
            {{ agendaTab === 'todo' ? '今日安排已全部完成。' : '还没有已完成的安排。' }}
          </p>
        </div>
        <EmptyState v-else title="今天还没有安排" detail="添加一项提醒，老人端即可查看。" />
      </Panel>
    </div>

    <!-- Row 3: Balanced 1:1 Care Records & Companion Dynamics -->
    <div class="two-col dash-row-balanced">
      <Panel title="最近照护记录" :description="pending.length ? pending.length + ' 项待家属核实' : '近期照护与安全记录'">
        <template #actions><RouterLink to="/family/alerts" class="link-text">预警中心 <ChevronRight :size="16" /></RouterLink></template>
        <RouterLink v-for="item in careRecords.slice(0, 4)" :key="item.id" to="/family/alerts" class="record record-link">
          <span class="icon-box" :class="item.level === '优先' ? 'risk' : item.level === '关注' ? 'warn' : 'neutral'"><Bell :size="17" /></span>
          <div class="record-main"><strong>{{ item.title }}</strong><p>{{ item.time }} · {{ item.detail }}</p></div>
          <Tag :tone="item.level === '优先' ? 'risk' : item.level === '关注' ? 'warn' : 'neutral'">{{ item.level }}</Tag>
        </RouterLink>
        <EmptyState v-if="!careRecords.length" title="暂无照护记录" />
      </Panel>

      <Panel title="最近陪伴动态" :description="data.chats.length ? `近 ${Math.min(2, data.chats.length)} 条老人端陪伴对话摘要` : '老人与 AI 陪伴助手的互动摘要'">
        <template #actions><RouterLink to="/family/voice-consents#conversation-records" class="link-text">全部对话 <ChevronRight :size="16" /></RouterLink></template>
        <div v-if="data.chats.length" class="dash-chat-stack">
          <div v-for="chat in data.chats.slice(0, 2)" :key="chat.id" class="dash-chat-preview">
            <div class="dash-chat-head">
              <span class="icon-box"><Headphones :size="16" /></span>
              <div class="dash-chat-meta">
                <span class="dash-chat-kicker">老人提问 · {{ chat.topic }} · {{ chat.time }}</span>
                <strong>“{{ chat.question }}”</strong>
              </div>
              <Mic :size="15" class="muted" />
            </div>
            <p v-if="chat.answer" class="dash-chat-answer"><span>AI 陪伴：</span>{{ chat.answer }}</p>
          </div>
        </div>
        <EmptyState v-else title="还没有陪伴对话" detail="老人与陪伴助手聊天后，对话摘要会显示在这里。" />
      </Panel>
    </div>

    <!-- Row 4: AI Intelligence Architecture Overview -->
    <AiCareStatus :data="data" />

    <Transition name="feedback">
      <div v-if="refreshState !== 'idle'" class="dashboard-sync" :class="'sync-' + refreshState" aria-label="数据刷新进度">
        <span :class="{ 'feedback-spin': refreshState === 'loading' }"><RefreshCw :size="14" /></span>
        {{ refreshState === 'loading' ? '正在读取照护数据' : refreshState === 'error' ? '本次刷新失败，正在显示上次数据' : syncedTime + ' 已同步照护数据' }}
      </div>
    </Transition>
    <ReminderForm v-if="showReminder" @close="showReminder = false" />
    <UsageSheet v-if="showUsage" @close="showUsage = false" />
  </div>
</template>

<style scoped>
.dash-banner {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 18px 24px;
  padding: 22px 26px;
  margin-bottom: 18px;
  border-radius: 26px;
  background:
    radial-gradient(ellipse 52% 95% at 0% 0%, rgba(5, 150, 105, 0.055), transparent 62%),
    var(--surface);
  border: 1px solid var(--line);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.025), 0 12px 32px -10px rgba(0, 0, 0, 0.055), inset 0 1px 0 rgba(255, 255, 255, 0.9);
}
:root.dark .dash-banner {
  background:
    radial-gradient(ellipse 52% 95% at 0% 0%, rgba(52, 211, 153, 0.08), transparent 62%),
    var(--surface);
  box-shadow: 0 12px 34px rgba(0, 0, 0, 0.42), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.dash-banner-main { flex: 1 1 380px; min-width: 0; }
.dash-avatar-ring {
  display: inline-grid;
  place-items: center;
  padding: 4px;
  border-radius: 19px;
  border: 1.5px solid rgba(5, 150, 105, 0.28);
  background: var(--ok-bg);
  flex: none;
}
.dash-avatar-ring.has-alert { border-color: rgba(161, 98, 7, 0.34); background: var(--warn-bg); }
.dash-elder-badge .care-initial { width: 52px; height: 52px; border-radius: 14px; font-size: 21px; }
.dash-eyebrow { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 600; color: var(--muted); }
.dash-eyebrow svg { color: var(--ok-ink); }
.quick-icon-box {
  display: inline-grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 8px;
  background: var(--surface);
  border: 1px solid var(--line);
  color: var(--ink);
  flex: none;
  transition: background 160ms, color 160ms, border-color 160ms;
}
.quick-link:hover .quick-icon-box { background: rgba(255, 255, 255, 0.16); border-color: transparent; color: var(--surface); }
:root.dark .quick-link:hover .quick-icon-box { background: rgba(9, 9, 11, 0.14); color: var(--surface); }
.dash-brief { margin-top: 4px; font-size: 13.5px; color: var(--subtle); line-height: 1.5; }

.dash-banner-side { display: grid; justify-items: end; gap: 10px; }
.dash-status-pill { min-height: 34px; padding: 0 12px 0 13px; gap: 7px; font-size: 12.5px; }

.kpi-num-row { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; }
.kpi-sparkbars { display: flex; align-items: flex-end; gap: 4px; height: 32px; padding-bottom: 2px; }
.kpi-sparkbars span { width: 5px; border-radius: 999px; background: var(--line-strong); transition: height 280ms var(--ease-ui), background 180ms; }
.kpi-sparkbars span.is-last { background: var(--ink); }
.kpi-alert-hot { background: linear-gradient(180deg, rgba(254, 252, 232, 0.55) 0%, transparent 100%); }
:root.dark .kpi-alert-hot { background: linear-gradient(180deg, rgba(245, 158, 11, 0.08) 0%, transparent 100%); }

.chart-summary-bar { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px 16px; margin-bottom: 4px; }
.chart-delta.is-up { background: var(--ok-bg); color: var(--ok-ink); }
.chart-peak { font-size: 12.5px; color: var(--muted); font-variant-numeric: tabular-nums; }
.chart-peak strong { color: var(--ink); font-weight: 700; }

.quick-rail {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin-top: 14px;
}
.quick-rail .quick-link {
  background: var(--surface);
  box-shadow: var(--shadow-soft);
}
.dash-row-balanced { margin-top: 16px; align-items: stretch; }
.dash-chat-stack { display: grid; gap: 12px; }
.dash-chat-kicker { display: block; font-size: 11.5px; font-weight: 600; color: var(--muted); margin-bottom: 2px; }
.dash-chat-answer span { font-weight: 660; color: var(--ink); }

.agenda-hero-progress {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 12px 14px;
  margin-bottom: 10px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
}
.agenda-ring {
  width: 48px;
  height: 48px;
  flex: none;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: conic-gradient(var(--ink) 0%, var(--ink) var(--ring-pct), var(--line-strong) var(--ring-pct), var(--line-strong) 100%);
}
.agenda-ring span {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--surface);
  font-size: 11.5px;
  font-weight: 740;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
}
.agenda-ring-copy { flex: 1; min-width: 0; display: grid; gap: 7px; }
.agenda-ring-copy strong { font-size: 13.5px; font-weight: 680; color: var(--ink); }
.agenda-ring-copy .agenda-track { margin-bottom: 0; }

.dashboard > .dash-banner,
.dashboard > .dash-kpi-strip,
.dashboard > .dashboard-grid,
.dashboard > .ai-engine-panel {
  animation: dash-rise 360ms var(--ease-ui) backwards;
}
.dashboard > .dash-kpi-strip { animation-delay: 40ms; }
.dashboard > .dashboard-grid:nth-of-type(1) { animation-delay: 80ms; }
.dashboard > .dashboard-grid:nth-of-type(2) { animation-delay: 120ms; }
.dashboard > .ai-engine-panel { animation-delay: 160ms; }
@keyframes dash-rise {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

@media (max-width: 970px) {
  .quick-rail { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 820px) {
  .dash-banner { padding: 18px; }
  .dash-banner-side { justify-items: start; width: 100%; }
}
@media (max-width: 520px) {
  .quick-rail { grid-template-columns: 1fr; }
}
</style>
