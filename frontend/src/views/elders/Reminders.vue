<script setup lang="ts">
import { computed, ref } from 'vue'
import { Activity, CalendarDays, Check, CheckCircle2, Clock3, Coffee, Plus, Sparkles, Trash2, Utensils } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import Modal from '../../components/common/Modal.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import Pager from '../../components/common/Pager.vue'
import ListControls from '../../components/common/ListControls.vue'
import ReminderForm from '../../components/common/ReminderForm.vue'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import ProgressTrack from '../../components/common/ProgressTrack.vue'
import { useList } from '../../composables/list'
import { useSession } from '../../stores/session'
import type { Reminder } from '../../types'

const session = useSession()
const source = computed(() => session.data?.reminders || [])
const kindFilter = ref<'' | Reminder['kind']>('')
const kindScoped = computed(() => kindFilter.value ? source.value.filter((item) => item.kind === kindFilter.value) : source.value)
const { query, filter, descending, page, pages, rows, count } = useList(kindScoped, {
  haystack: (item) => item.title + item.kind + item.time,
  filter: (item) => item.done ? '已完成' : '待完成',
  sort: (item) => item.time,
})

const completedCount = computed(() => source.value.filter((item) => item.done).length)
const pendingCount = computed(() => source.value.length - completedCount.value)
const completionRate = computed(() => source.value.length ? Math.round((completedCount.value / source.value.length) * 100) : 0)
const statusCounts = computed(() => ({ '': kindScoped.value.length, 待完成: kindScoped.value.filter((item) => !item.done).length, 已完成: kindScoped.value.filter((item) => item.done).length }))

const icons = { 饮水: Coffee, 用餐: Utensils, 活动: Activity, 日程: CalendarDays }
const kinds: Array<{ value: '' | Reminder['kind']; label: string }> = [
  { value: '', label: '全部类型' },
  { value: '饮水', label: '饮水' },
  { value: '用餐', label: '用餐' },
  { value: '活动', label: '活动' },
  { value: '日程', label: '日程' },
]
const quickTemplates: Array<{ time: string; title: string; kind: Reminder['kind'] }> = [
  { time: '10:00', title: '上午喝一杯温水', kind: '饮水' },
  { time: '12:00', title: '按时吃午饭', kind: '用餐' },
  { time: '16:00', title: '室内伸展或散步 15 分钟', kind: '活动' },
  { time: '20:30', title: '睡前准备与关窗检查', kind: '日程' },
]

const create = ref(false)
const removing = ref<Reminder>()
const togglingId = ref<string>()
const addingTemplate = ref<string>()

async function toggleReminder(item: Reminder) {
  if (session.saving) return
  togglingId.value = item.id
  try {
    await session.change({ type: 'reminder.toggle', id: item.id }, item.done ? '已撤销完成状态' : '提醒已标为完成')
  } finally {
    togglingId.value = undefined
  }
}

async function addTemplate(tpl: { time: string; title: string; kind: Reminder['kind'] }) {
  if (session.saving) return
  addingTemplate.value = tpl.title
  try {
    await session.change({ type: 'reminder.add', value: { time: tpl.time, title: tpl.title, kind: tpl.kind } }, `已添加提醒「${tpl.title}」`)
  } finally {
    addingTemplate.value = undefined
  }
}

async function remove() {
  if (removing.value && await session.change({ type: 'reminder.remove', id: removing.value.id }, '提醒已移除')) removing.value = undefined
}
</script>

<template>
  <div class="stack">
    <PageHeader title="生活提醒" description="安排每日作息与饮水活动，实时同步到老人端并跟踪完成情况。">
      <button class="btn primary" @click="create = true"><Plus :size="17" /> 添加提醒</button>
    </PageHeader>

    <!-- 3-Column KPI Summary Strip -->
    <section class="kpi-strip cols-3" aria-label="今日提醒概览">
      <div class="kpi-cell">
        <div class="kpi-head"><span>今日安排总数</span><span class="kpi-icon-badge"><CalendarDays :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="source.length" /></strong><small>项</small></div>
        <div class="kpi-foot"><span>已同步至老人端首页</span></div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-head"><span>待完成事项</span><span class="kpi-icon-badge" :class="pendingCount ? 'is-warn' : 'is-ok'"><Clock3 :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="pendingCount" /></strong><small>项</small></div>
        <div class="kpi-foot"><span :class="{ 'is-warn': pendingCount > 0 }">{{ pendingCount ? '按时间顺序提醒老人' : '今日事项已全部完成' }}</span></div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-head"><span>今日完成率</span><span class="kpi-icon-badge is-ok"><CheckCircle2 :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="completionRate" /></strong><small>%（{{ completedCount }}/{{ source.length }}）</small></div>
        <ProgressTrack label="今日提醒完成率" :value="completionRate" :max="100" />
      </div>
    </section>

    <!-- Quick Templates Bar -->
    <section class="template-bar" aria-label="常用提醒快捷添加">
      <span class="template-label"><Sparkles :size="14" /> 快捷模板</span>
      <div class="template-pills">
        <button
          v-for="tpl in quickTemplates"
          :key="tpl.title"
          type="button"
          class="template-pill"
          :disabled="session.saving"
          @click="addTemplate(tpl)"
        >
          <component :is="icons[tpl.kind]" :size="13" />
          <span>{{ tpl.time }} {{ tpl.title }}</span>
          <Plus :size="13" />
        </button>
      </div>
    </section>

    <!-- Timeline Reminder Cards -->
    <Panel title="今日日程时间轴" :description="`${count} 项匹配提醒 · 点击左侧按钮可一键切换完成状态`">
      <template #actions>
        <div class="kind-pills" role="tablist" aria-label="按类型筛选">
          <button
            v-for="item in kinds"
            :key="item.value"
            type="button"
            class="kind-pill"
            :class="{ 'is-active': kindFilter === item.value }"
            @click="kindFilter = item.value; page = 1"
          >
            {{ item.label }}
          </button>
        </div>
      </template>

      <ListControls
        v-model:query="query"
        v-model:filter="filter"
        v-model:descending="descending"
        :filters="['待完成', '已完成']"
        :state-counts="statusCounts"
        placeholder="搜索提醒内容或时间"
        sortable
      />

      <ol v-if="rows.length" class="reminder-timeline">
        <li v-for="item in rows" :key="item.id" class="reminder-card" :class="{ 'is-done': item.done }">
          <button
            type="button"
            class="reminder-check"
            :class="{ 'is-checked': item.done }"
            :aria-label="(item.done ? '撤销完成：' : '标为完成：') + item.title"
            :disabled="session.saving"
            @click="toggleReminder(item)"
          >
            <Check v-if="item.done" :size="14" />
          </button>

          <time class="reminder-time">{{ item.time }}</time>

          <span class="icon-box reminder-icon"><component :is="icons[item.kind]" :size="17" /></span>

          <div class="reminder-body">
            <strong>{{ item.title }}</strong>
            <div class="reminder-meta">
              <Tag tone="neutral">{{ item.kind }}</Tag>
              <Tag :tone="item.done ? 'ok' : 'warn'" dot>{{ togglingId === item.id ? '更新中…' : item.done ? '已完成' : '待完成' }}</Tag>
            </div>
          </div>

          <div class="reminder-actions">
            <button type="button" class="btn secondary small" :disabled="session.saving" @click="toggleReminder(item)">
              {{ item.done ? '撤销完成' : '标为完成' }}
            </button>
            <button type="button" class="icon-btn reminder-delete" :aria-label="'移除提醒：' + item.title" @click="removing = item">
              <Trash2 :size="16" />
            </button>
          </div>
        </li>
      </ol>
      <EmptyState v-else title="没有匹配的提醒" detail="可以调整筛选条件，或点击上方按钮添加一项新的提醒。" />
      <Pager v-model="page" :count="count" :pages="pages" />
    </Panel>

    <ReminderForm v-if="create" @close="create = false" />
    <Modal v-if="removing" title="移除提醒" submit="确认移除" :busy="session.saving" @close="removing = undefined" @submit="remove">
      <p>「{{ removing.title }}」将从家属端和老人端的日程中移除。</p>
    </Modal>
  </div>
</template>

<style scoped>
.template-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
  padding: 12px 18px;
  border-radius: 18px;
  background: var(--surface);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-soft);
}
.template-label { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 680; color: var(--muted); white-space: nowrap; }
.template-pills { display: flex; flex-wrap: wrap; gap: 8px; flex: 1; }
.template-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 580;
  transition: background 150ms, border-color 150ms, color 150ms, transform 150ms;
}
.template-pill:hover:not(:disabled) { background: var(--ink); border-color: var(--ink); color: var(--surface); transform: translateY(-1px); }

.kind-pills { display: inline-flex; flex-wrap: wrap; gap: 4px; padding: 3px; border-radius: 999px; background: var(--surface-soft); border: 1px solid var(--line); }
.kind-pill {
  border: 0;
  background: transparent;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 620;
  color: var(--muted);
  transition: background 150ms, color 150ms;
}
.kind-pill.is-active { background: var(--surface); color: var(--ink); box-shadow: var(--shadow-soft); }

.reminder-timeline { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
.reminder-card {
  display: grid;
  grid-template-columns: auto 56px 38px minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  transition: border-color 160ms, background 160ms, opacity 160ms;
}
.reminder-card:hover { border-color: var(--line-strong); background: var(--surface); box-shadow: var(--shadow-soft); }
.reminder-card.is-done { opacity: .76; }
.reminder-card.is-done .reminder-body strong { text-decoration: line-through; color: var(--muted); }

.reminder-check {
  width: 24px;
  height: 24px;
  display: inline-grid;
  place-items: center;
  border-radius: 50%;
  border: 1.5px solid var(--line-strong);
  background: var(--surface);
  color: transparent;
  transition: background 150ms, border-color 150ms, color 150ms;
}
.reminder-check:hover:not(:disabled) { border-color: var(--ink); }
.reminder-check.is-checked { background: var(--ok-ink); border-color: var(--ok-ink); color: #ffffff; }

.reminder-time { font-size: 16px; font-weight: 720; font-variant-numeric: tabular-nums; letter-spacing: -.02em; color: var(--ink); }
.reminder-icon { background: var(--surface); }
.reminder-body { display: grid; gap: 5px; min-width: 0; }
.reminder-body strong { font-size: 15px; font-weight: 660; overflow-wrap: anywhere; }
.reminder-meta { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.reminder-actions { display: flex; align-items: center; gap: 6px; }
.reminder-delete { color: var(--muted); }
.reminder-delete:hover:not(:disabled) { color: var(--risk-ink); background: var(--risk-bg); border-color: transparent; }

@media (max-width: 720px) {
  .reminder-card { grid-template-columns: auto 50px minmax(0, 1fr); gap: 10px; }
  .reminder-icon { display: none; }
  .reminder-actions { grid-column: 1 / -1; justify-content: flex-end; padding-top: 6px; border-top: 1px solid var(--line); }
}
</style>
