<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { Bell, CalendarClock, CheckCircle2, ClipboardList, Clock3, History, Moon, Pause, Pencil, Play, Plus, RefreshCw, Sparkles, X } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import Modal from '../../components/common/Modal.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import AnimatedNumber from '../../components/common/AnimatedNumber.vue'
import { errorMessage } from '../../api'
import { activityLabels, planning, shanghaiDate, taskLabels, type Change, type Delivery, type Plan, type PlanAction, type Schedule, type TaskRecord } from '../../api/carePlanning'
import { useSession } from '../../stores/session'

const session = useSession()
const rows = ref<Plan[]>([])
const records = ref<TaskRecord[]>([])
const changes = ref<Change[]>([])
const changePlan = ref<Plan>()
const deliveryResult = ref<Delivery | null>(null)
const deliveryError = ref(false)
const editable = ref(false)
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const formOpen = ref(false)
const editing = ref<Plan>()
const source = ref<Plan['source']>('user')
const title = ref('')
const newSchedule = (): Schedule => ({ kind: 'activity', start_day: shanghaiDate(), at: '09:00', repeat: 'once', reminder: false })
const schedule = ref(newSchedule())
const quietStart = ref('')
const quietEnd = ref('')
const planPage = ref(1)
const historyPage = ref(1)
const changePage = ref(1)
const planTotal = ref(0)
const historyTotal = ref(0)
const changeTotal = ref(0)

const planStatuses = { active: '已启用', paused: '已暂停', cancelled: '已取消', awaiting_confirmation: '待确认' }
const planTones = { active: 'ok', paused: 'neutral', cancelled: 'neutral', awaiting_confirmation: 'warn' } as const
const actionNames = { confirm: '确认并启用', pause: '暂停', resume: '恢复', cancel: '取消计划' }
const changeNames: Record<string, string> = { create: '创建', edit: '修改', confirm: '确认', pause: '暂停', resume: '恢复', cancel: '取消', authorization_revoked: '授权撤销并暂停' }
const deliveryLabels: Record<string, string> = {
  queued: '等待投递', sending: '正在交付', submitted: '推送服务已接收',
  displaying: '等待浏览器确认', displayed: '浏览器已显示', failed: '投递异常', expired: '已过期', in_site: '站内可查看',
}
const deliveryReasons: Record<string, string> = {
  push_unavailable: '系统通知不可用', notification_disabled: '系统通知未启用',
  push_connection_retry: '暂时连不上推送服务，等待重试', push_connection_failed: '无法连接推送服务',
  provider_retry: '推送服务暂不可用，等待重试', provider_rejected: '推送服务拒绝', delivery_unknown: '无法确认是否送达',
  subscription_expired: '浏览器订阅已失效', browser_display_failed: '浏览器未能显示', day_ended: '已过当天提醒时段',
}
const repeats = { once: '仅一次', daily: '每天', weekly: '每周' }
const dateFormat = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'short' })

const activeCount = computed(() => rows.value.filter((item) => item.status === 'active').length)
const awaitingCount = computed(() => rows.value.filter((item) => item.status === 'awaiting_confirmation').length)
const quietSummary = computed(() => quietStart.value && quietEnd.value ? `${quietStart.value} – ${quietEnd.value}` : '未开启')

let pending: AbortController | undefined
let changeRequest: AbortController | undefined
let timer: ReturnType<typeof setInterval> | undefined
let creation: { fingerprint: string; key: string } | undefined

async function load(includeQuiet = false) {
  const account = session.account
  if (!account?.elderId) { loading.value = false; return }
  pending?.abort()
  const request = new AbortController()
  pending = request
  loading.value = true
  try {
    const [plans, history, quiet] = await Promise.all([
      planning.plans(account, planPage.value, request.signal),
      planning.history(account, historyPage.value, request.signal),
      includeQuiet ? planning.quietHours(account, request.signal) : Promise.resolve(undefined),
    ])
    if (request.signal.aborted) return
    rows.value = plans.items
    planTotal.value = plans.total
    editable.value = plans.can_edit
    records.value = history.items
    historyTotal.value = history.total
    if (quiet) { quietStart.value = quiet.start ?? ''; quietEnd.value = quiet.end ?? '' }
  } catch (reason) {
    if (!request.signal.aborted) {
      rows.value = []; records.value = []; changes.value = []; changePlan.value = undefined
      editable.value = false; error.value = errorMessage(reason)
    }
  } finally { if (pending === request) { loading.value = false; pending = undefined } }
}

function reload() { error.value = ''; void load(true) }
function updateOnFocus() { if (!document.hidden && !busy.value) void load() }
watch(() => [session.epoch, session.account?.elderId], () => {
  pending?.abort(); changeRequest?.abort()
  rows.value = []; records.value = []; changes.value = []; changePlan.value = undefined; editable.value = false
  planPage.value = historyPage.value = 1; planTotal.value = historyTotal.value = 0
  creation = undefined; formOpen.value = busy.value = false; notice.value = ''
  reload()
}, { immediate: true })
onMounted(() => {
  timer = setInterval(updateOnFocus, 30_000)
  window.addEventListener('focus', updateOnFocus)
  document.addEventListener('visibilitychange', updateOnFocus)
})
onScopeDispose(() => {
  clearInterval(timer)
  pending?.abort(); changeRequest?.abort()
  window.removeEventListener('focus', updateOnFocus)
  document.removeEventListener('visibilitychange', updateOnFocus)
})

function open(plan?: Plan) {
  editing.value = plan
  source.value = plan?.source ?? 'user'
  title.value = plan?.title ?? ''
  schedule.value = plan ? { kind: plan.kind, start_day: plan.start_day, at: plan.at.slice(0, 5), repeat: plan.repeat, reminder: plan.reminder } : newSchedule()
  formOpen.value = true
}

async function mutate(run: () => Promise<unknown>, confirmation: string) {
  if (!editable.value || busy.value) return
  const epoch = session.epoch
  busy.value = true
  error.value = notice.value = ''
  try {
    await run()
    if (session.epoch !== epoch) return
    notice.value = confirmation
  } catch (reason) { if (session.epoch === epoch) error.value = errorMessage(reason) }
  finally {
    if (session.epoch === epoch) {
      await load()
      if (changePlan.value) await readChanges(changePlan.value, changePage.value)
      busy.value = false
    }
  }
}

function savePlan() {
  const account = session.account
  if (!account) return
  const epoch = session.epoch
  const plan = editing.value
  const label = title.value.trim()
  const suggestion = source.value === 'suggestion'
  void mutate(async () => {
    if (plan) await planning.edit(account, plan, { ...schedule.value, title: label })
    else {
      const data = { ...schedule.value, source: source.value, ...(suggestion ? {} : { title: label }) }
      const fingerprint = JSON.stringify(data)
      if (creation?.fingerprint !== fingerprint) creation = { fingerprint, key: crypto.randomUUID() }
      await planning.create(account, { ...data, request_key: creation.key })
    }
    if (session.epoch === epoch) { formOpen.value = false; creation = undefined; planPage.value = 1 }
  }, suggestion ? '日常建议已保存，确认后生效。' : '照护计划已保存。')
}

function transition(plan: Plan, action: PlanAction) {
  const account = session.account
  if (account) void mutate(() => planning.transition(account, plan, action), '计划已更新。')
}

function saveQuiet(clear = false) {
  const account = session.account
  if (!account) return
  const epoch = session.epoch
  void mutate(async () => {
    await planning.saveQuietHours(account, { start: clear ? null : quietStart.value || null, end: clear ? null : quietEnd.value || null })
    if (clear && session.epoch === epoch) quietStart.value = quietEnd.value = ''
  }, clear ? '已关闭免打扰。' : '免打扰时段已保存。')
}

async function readChanges(plan: Plan, page = 1) {
  const account = session.account
  if (!account) return
  changeRequest?.abort()
  const request = new AbortController()
  changeRequest = request
  changePlan.value = plan
  try {
    deliveryResult.value = null
    deliveryError.value = false
    const [result, delivery] = await Promise.all([
      planning.changes(account, plan.id, page, request.signal),
      planning.delivery(account, plan.id, request.signal).catch(() => undefined),
    ])
    if (!request.signal.aborted) { changes.value = result.items; changeTotal.value = result.total; changePage.value = page }
    if (!request.signal.aborted) { deliveryResult.value = delivery ?? null; deliveryError.value = delivery === undefined }
  } catch (reason) { if (!request.signal.aborted) { changes.value = []; error.value = errorMessage(reason) } }
}
</script>

<template>
  <div class="stack">
    <PageHeader title="照护计划" description="安排日常活动与周期提醒，帮助家人按自己的节奏度过每一天。">
      <button type="button" class="btn secondary" :disabled="loading || busy" @click="reload"><RefreshCw :size="16" :class="{ 'feedback-spin': loading }" />刷新</button>
      <button v-if="editable" type="button" class="btn primary" :disabled="busy" @click="open()"><Plus :size="17" />新建计划</button>
    </PageHeader>

    <p v-if="error" class="inline-notice risk" role="alert">{{ error }} <button class="link-text" @click="reload">重新加载</button></p>
    <p v-if="notice" class="inline-notice ok" role="status">{{ notice }}</p>

    <!-- 3-Column Overview Strip -->
    <section class="kpi-strip cols-3" aria-label="照护计划概览">
      <div class="kpi-cell">
        <div class="kpi-head"><span>已启用计划</span><span class="kpi-icon-badge is-ok"><ClipboardList :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="activeCount" /></strong><small>/ {{ planTotal }} 项</small></div>
        <div class="kpi-foot"><span>当前正在执行的周期安排</span></div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-head"><span>待确认建议</span><span class="kpi-icon-badge" :class="awaitingCount ? 'is-warn' : ''"><Sparkles :size="15" /></span></div>
        <div class="kpi-num"><strong><AnimatedNumber :value="awaitingCount" /></strong><small>项</small></div>
        <div class="kpi-foot"><span :class="{ 'is-warn': awaitingCount > 0 }">{{ awaitingCount ? '等待家属确认后生效' : '暂无待确认建议' }}</span></div>
      </div>
      <div class="kpi-cell">
        <div class="kpi-head"><span>免打扰时段</span><span class="kpi-icon-badge"><Moon :size="15" /></span></div>
        <div class="kpi-num"><strong class="quiet-kpi">{{ quietSummary }}</strong></div>
        <div class="kpi-foot"><span>此时段内不推送打扰提醒</span></div>
      </div>
    </section>

    <div class="dashboard-grid plans-grid">
      <Panel title="计划与待确认建议" :description="planTotal ? `共 ${planTotal} 项计划` : '尚未创建计划'">
        <p v-if="loading && !rows.length" class="muted" role="status">正在加载计划…</p>
        <div v-else-if="rows.length" class="plan-cards">
          <article v-for="item in rows" :key="item.id" class="plan-card" :class="{ 'is-awaiting': item.status === 'awaiting_confirmation', 'is-muted': item.status === 'cancelled' }">
            <div class="plan-card-head">
              <div class="plan-card-title">
                <div class="row">
                  <strong>{{ item.title }}</strong>
                  <Tag :tone="planTones[item.status]" dot>{{ planStatuses[item.status] }}</Tag>
                </div>
                <div class="plan-meta">
                  <span><CalendarClock :size="13" />{{ item.start_day }} {{ item.at.slice(0, 5) }}</span>
                  <span>· {{ repeats[item.repeat] }}</span>
                  <span>· {{ item.source === 'suggestion' ? '照护助手建议' : '家属设置' }}</span>
                  <span>· <Bell :size="12" /> {{ item.reminder ? '开启提醒' : '仅显示安排' }}</span>
                </div>
              </div>
            </div>
            <div class="plan-card-actions">
              <button v-if="item.status === 'awaiting_confirmation' && editable" type="button" class="btn primary small" :disabled="busy" @click="transition(item, 'confirm')">
                <CheckCircle2 :size="14" />{{ actionNames.confirm }}
              </button>
              <button v-if="item.status === 'active' && editable" type="button" class="btn secondary small" :disabled="busy" @click="transition(item, 'pause')">
                <Pause :size="14" />{{ actionNames.pause }}
              </button>
              <button v-if="item.status === 'paused' && editable" type="button" class="btn secondary small" :disabled="busy" @click="transition(item, 'resume')">
                <Play :size="14" />{{ actionNames.resume }}
              </button>
              <template v-if="item.status !== 'cancelled' && editable">
                <button type="button" class="btn secondary small" :disabled="busy" @click="open(item)"><Pencil :size="14" />修改</button>
                <button type="button" class="link-text danger-link" :disabled="busy" @click="transition(item, 'cancel')">{{ actionNames.cancel }}</button>
              </template>
              <button type="button" class="link-text plan-history-btn" @click="readChanges(item)"><History :size="14" />修改与投递记录</button>
            </div>
          </article>
        </div>
        <EmptyState v-else title="暂无照护计划" detail="点击右上角「新建计划」，可自行设置或由照护助手给出日常建议。" />
        <div v-if="planTotal > 20" class="pager">
          <span>第 {{ planPage }} 页 · 共 {{ planTotal }} 项</span>
          <div>
            <button type="button" class="btn secondary small" :disabled="planPage <= 1 || loading" @click="planPage--; load()">上一页</button>
            <button type="button" class="btn secondary small" :disabled="planPage * 20 >= planTotal || loading" @click="planPage++; load()">下一页</button>
          </div>
        </div>
      </Panel>

      <div class="stack">
        <Panel title="免打扰时段" description="设置夜间或午休免打扰，避免非必要打断">
          <form class="form" @submit.prevent="saveQuiet()">
            <div class="form-grid">
              <label>开始时间<input v-model="quietStart" type="time" :disabled="!editable || busy" /></label>
              <label>结束时间<input v-model="quietEnd" type="time" :disabled="!editable || busy" /></label>
            </div>
            <div v-if="editable" class="row">
              <button class="btn primary small" :disabled="busy">保存时段</button>
              <button type="button" class="btn secondary small" :disabled="busy" @click="saveQuiet(true)">关闭免打扰</button>
            </div>
          </form>
        </Panel>

        <Panel title="老人分享的执行记录" description="仅展示老人主动分享的完成情况">
          <ol v-if="records.length" class="care-timeline">
            <li v-for="item in records" :key="item.plan_id + item.day">
              <span class="icon-box ok"><Clock3 :size="15" /></span>
              <div class="timeline-copy">
                <small>{{ item.day }}</small>
                <strong>{{ item.title }}</strong>
              </div>
              <Tag tone="ok">{{ taskLabels[item.status] }}</Tag>
            </li>
          </ol>
          <EmptyState v-else title="暂无本人分享的完成记录" />
          <div v-if="historyTotal > 20" class="pager">
            <span>第 {{ historyPage }} 页</span>
            <div>
              <button type="button" class="btn secondary small" :disabled="historyPage <= 1 || loading" @click="historyPage--; load()">上一页</button>
              <button type="button" class="btn secondary small" :disabled="historyPage * 20 >= historyTotal || loading" @click="historyPage++; load()">下一页</button>
            </div>
          </div>
        </Panel>
      </div>
    </div>

    <!-- Change & Delivery Audit Panel -->
    <Panel v-if="changePlan" :title="'修改与投递记录 · ' + changePlan.title">
      <template #actions>
        <button type="button" class="btn secondary small" @click="changeRequest?.abort(); changePlan = undefined; changes = []"><X :size="14" />收起</button>
      </template>
      <div class="surface-block mb-3">
        <strong>最近投递状态</strong>
        <p v-if="deliveryResult">
          {{ deliveryLabels[deliveryResult.state] || '待核对' }}
          <span v-if="deliveryResult.reason"> · {{ deliveryReasons[deliveryResult.reason] || '暂不可用' }}</span>
          · {{ dateFormat.format(new Date(deliveryResult.at)) }}
        </p>
        <p v-else class="muted">{{ deliveryError ? '投递结果暂不可用。' : '暂无投递记录。' }}</p>
      </div>
      <ol v-if="changes.length" class="care-timeline">
        <li v-for="(item, index) in changes" :key="index">
          <span class="icon-box"><History :size="15" /></span>
          <div class="timeline-copy">
            <small>{{ dateFormat.format(new Date(item.at + 'Z')) }}</small>
            <strong>{{ changeNames[item.action.replace('care_plan.', '')] || item.action }}</strong>
          </div>
        </li>
      </ol>
      <div v-if="changeTotal > 20" class="pager">
        <span>第 {{ changePage }} 页</span>
        <div>
          <button type="button" class="btn secondary small" :disabled="changePage <= 1" @click="readChanges(changePlan, changePage - 1)">上一页</button>
          <button type="button" class="btn secondary small" :disabled="changePage * 20 >= changeTotal" @click="readChanges(changePlan, changePage + 1)">下一页</button>
        </div>
      </div>
    </Panel>

    <p class="inline-notice">
      日常安排和治疗方案由不同渠道管理。工作台仅展示老人主动分享的完成记录；未回应提醒不会触发紧急报警。
      <RouterLink class="link-text" to="/family/alerts">查看照护预警</RouterLink>
    </p>

    <Modal
      v-if="formOpen && editable"
      :title="editing ? '修改照护计划' : '新建照护计划'"
      :submit="editing ? '保存修改' : source === 'suggestion' ? '生成待确认建议' : '保存安排'"
      :busy="busy"
      @close="formOpen = false"
      @submit="savePlan"
    >
      <label v-if="!editing">来源<select v-model="source" :disabled="busy"><option value="user">家属自行设置</option><option value="suggestion">由照护助手给出日常建议</option></select></label>
      <label v-if="source === 'user' || editing">活动名称<input v-model="title" required maxlength="60" :disabled="busy || source === 'suggestion'" /></label>
      <div class="form-grid">
        <label>活动类别<select v-model="schedule.kind" :disabled="busy || Boolean(editing && source === 'suggestion')"><option v-for="(label, kind) in activityLabels" :key="kind" :value="kind">{{ label }}</option></select></label>
        <label>重复周期<select v-model="schedule.repeat" :disabled="busy"><option v-for="(label, frequency) in repeats" :key="frequency" :value="frequency">{{ label }}</option></select></label>
      </div>
      <div class="form-grid">
        <label>开始日期<input v-model="schedule.start_day" type="date" required :disabled="busy" /></label>
        <label>安排时间<input v-model="schedule.at" type="time" required :disabled="busy" /></label>
      </div>
      <label class="check"><input v-model="schedule.reminder" type="checkbox" :disabled="busy" /> 到点在老人端显示提醒</label>
    </Modal>
  </div>
</template>

<style scoped>
.plans-grid { margin-top: 0; align-items: start; }
.quiet-kpi { font-size: clamp(20px, 2.2vw, 28px) !important; }
.plan-cards { display: grid; gap: 12px; }
.plan-card {
  display: grid;
  gap: 12px;
  padding: 16px 18px;
  border-radius: 18px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  transition: border-color 160ms, background 160ms;
}
.plan-card:hover { background: var(--surface); border-color: var(--line-strong); box-shadow: var(--shadow-soft); }
.plan-card.is-awaiting { border-left: 3px solid var(--warn-ink); }
.plan-card.is-muted { opacity: .68; }
.plan-card-title { display: grid; gap: 6px; }
.plan-card-title strong { font-size: 15.5px; font-weight: 680; overflow-wrap: anywhere; }
.plan-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; color: var(--muted); font-size: 12.5px; font-variant-numeric: tabular-nums; }
.plan-meta span { display: inline-flex; align-items: center; gap: 4px; }
.plan-card-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding-top: 10px; border-top: 1px solid var(--line); }
.plan-history-btn { margin-inline-start: auto; font-size: 12.5px; }
</style>
