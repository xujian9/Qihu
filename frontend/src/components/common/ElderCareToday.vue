<script setup lang="ts">
import { onScopeDispose, ref, watch } from 'vue'
import { CalendarDays, Volume2 } from 'lucide-vue-next'
import { errorMessage } from '../../api'
import { planning, taskLabels, type Plan, type TaskAction, type TaskRecord, type TodayItem } from '../../api/carePlanning'
import { useCareToday } from '../../composables/careToday'
import { useCarePush } from '../../composables/carePush'
import { useSpeech } from '../../composables/speech'
import { useStreamSpeech } from '../../composables/streamSpeech'
import { useSession } from '../../stores/session'

const session = useSession()
const { items, suggestions, busy, error, load, refresh } = useCareToday()
const push = useCarePush()
const { speak, stop } = useSpeech()
const audio = useStreamSpeech()
const voiceError = ref('')
const reading = ref<string>()
const message = ref('')
const saving = ref(false)
const history = ref<TaskRecord[]>([])
const historyOpen = ref(false)
const historyPage = ref(1)
const historyTotal = ref(0)
const keys = new Map<string, string>()
let historyRequest: AbortController | undefined

function stopReading() { audio.stop(); stop(); reading.value = undefined }

function read(item: TodayItem) {
  if (reading.value === item.plan_id) return stopReading()
  const account = session.account
  if (!account) return
  stopReading()
  voiceError.value = ''
  reading.value = item.plan_id
  const value = `${item.at.slice(0, 5)}，${item.title}。`
  const events = { onStart() {}, onEnd: stopReading,
    onError(text: string) { voiceError.value = text; stopReading() } }
  void audio.play(account, value, events, {}, () => speak(value, item.plan_id,
    session.data?.preferences.voice ?? '温和女声', events))
}

async function loadHistory(page = 1) {
  const account = session.account
  if (!account?.elderId) return
  historyRequest?.abort()
  const request = new AbortController()
  historyRequest = request
  try {
    const result = await planning.history(account, page, request.signal)
    if (request.signal.aborted) return
    history.value = result.items
    historyPage.value = page
    historyTotal.value = result.total
  } catch (reason) {
    if (!request.signal.aborted) { history.value = []; message.value = errorMessage(reason) }
  }
}

async function change(run: () => Promise<unknown>) {
  if (saving.value) return
  const epoch = session.epoch
  saving.value = true
  stopReading()
  message.value = ''
  try { await run() }
  catch (reason) { if (epoch === session.epoch) message.value = errorMessage(reason) }
  finally {
    if (epoch === session.epoch) {
      await refresh()
      if (historyOpen.value) await loadHistory(historyPage.value)
      saving.value = false
    }
  }
}

function act(item: TaskRecord, action: TaskAction) {
  const account = session.account
  if (!account) return
  const key = `${item.plan_id}/${item.day}/${item.revision}/${action}`
  void change(async () => {
    if (!keys.has(key)) {
      if (keys.size >= 50) keys.clear()
      keys.set(key, crypto.randomUUID())
    }
    await planning.act(account, item, action, keys.get(key)!)
    keys.delete(key)
  })
}

function confirm(plan: Plan) {
  const account = session.account
  if (account) void change(() => planning.transition(account, plan, 'confirm'))
}

function toggleHistory() {
  historyOpen.value = !historyOpen.value
  if (historyOpen.value) void loadHistory()
}

watch(items, (next) => {
  if (reading.value && !next.some(({ plan_id, status }) => plan_id === reading.value && status !== 'paused' && status !== 'cancelled')) stopReading()
})
watch(() => session.epoch, () => { stopReading(); historyRequest?.abort(); history.value = []; keys.clear(); saving.value = false })
onScopeDispose(() => { stopReading(); historyRequest?.abort() })
</script>

<template>
  <section class="elder-list" aria-label="照护安排">
    <div v-if="push.available" class="elder-notice">
      <button v-if="push.state.value?.public_key || push.state.value?.enabled" class="elder-secondary" :disabled="push.busy.value" @click="push.toggle">
        {{ push.state.value?.enabled ? '关闭本机系统通知' : push.state.value?.other_device ? '改用本机接收系统通知' : '开启本机系统通知' }}
      </button>
      <p v-if="push.message.value" role="status">{{ push.message.value }}</p>
      <p v-else>{{ push.state.value?.enabled ? '本机接收提醒。' : '所有提醒都可以在今日安排查看。' }}</p>
    </div>
    <p v-if="error" class="elder-notice" role="alert">{{ error }} <button class="elder-secondary" @click="load">重新打开</button></p>
    <p v-else-if="!items.length" class="elder-notice" role="status">{{ busy ? '正在查看今天的安排…' : '今天没有新的照护安排。' }}</p>
    <p v-if="message || voiceError" class="elder-notice" role="alert">{{ message || voiceError }}</p>
    <article v-for="item in items" :key="item.plan_id" class="elder-row plan-row">
      <span class="elder-shortcut-icon"><CalendarDays :size="26" aria-hidden="true" /></span>
      <div><time>{{ item.at.slice(0, 5) }}</time><h2>{{ item.title }}</h2>
        <p>{{ item.due ? '到时间了' : taskLabels[item.status] }}<span v-if="item.snooze_until && !item.due"> · 稍后提醒</span></p></div>
      <div class="plan-actions">
        <template v-if="item.status === 'pending' || item.status === 'in_progress'">
          <button class="elder-secondary" :disabled="saving" @click="act(item, 'complete')">我做完了</button>
          <button v-if="item.due" class="elder-secondary" :disabled="saving" @click="act(item, 'snooze')">稍后提醒</button>
          <button class="elder-secondary" :disabled="saving" @click="act(item, 'skip')">跳过</button>
        </template>
        <details v-if="item.status === 'pending' || item.status === 'in_progress'" class="plan-more">
          <summary>更多操作</summary>
          <button v-if="item.status === 'pending'" class="elder-secondary" :disabled="saving" @click="act(item, 'start')">我开始了</button>
          <button v-else class="elder-secondary" :disabled="saving" @click="act(item, 'fail')">这次没做成</button>
        </details>
        <button v-if="item.status === 'completed'" class="elder-secondary" :disabled="saving" @click="act(item, item.shared ? 'unshare' : 'share')">{{ item.shared ? '撤回分享' : '告诉家人' }}</button>
        <button v-if="item.active && (item.status === 'completed' || item.status === 'skipped')" class="elder-secondary" :disabled="saving" @click="act(item, 'reopen')">{{ item.status === 'completed' ? '更正完成状态' : '重新安排' }}</button>
        <button v-if="item.active && item.status === 'failed'" class="elder-secondary" :disabled="saving" @click="act(item, 'retry')">再次安排</button>
        <button v-if="item.status !== 'paused' && item.status !== 'cancelled'" class="elder-secondary" @click="read(item)"><Volume2 :size="22" aria-hidden="true" /> {{ reading === item.plan_id ? '停止朗读' : '读给我听' }}</button>
      </div>
    </article>
    <article v-for="plan in suggestions" :key="plan.id" class="elder-row plan-row">
      <span class="elder-shortcut-icon"><CalendarDays :size="26" aria-hidden="true" /></span>
      <div><p>家人发起的日常建议 · 等您确认</p><h2>{{ plan.title }}</h2><p>{{ plan.start_day }} {{ plan.at.slice(0, 5) }}</p></div>
      <button class="elder-secondary" :disabled="saving" @click="confirm(plan)">加入我的安排</button>
    </article>
    <button class="elder-secondary" :aria-expanded="historyOpen" @click="toggleHistory">{{ historyOpen ? '收起以前的记录' : '查看以前的记录' }}</button>
    <div v-if="historyOpen" class="elder-list">
      <p v-if="!history.length" class="elder-notice">暂时没有执行记录。</p>
      <article v-for="item in history" :key="item.plan_id + item.day" class="elder-row plan-row">
        <span class="elder-shortcut-icon"><CalendarDays :size="26" aria-hidden="true" /></span>
        <div><time>{{ item.day }}</time><h2>{{ item.title }}</h2><p>{{ taskLabels[item.status] }}</p></div>
        <button v-if="item.status === 'completed'" class="elder-secondary" :disabled="saving" @click="act(item, item.shared ? 'unshare' : 'share')">{{ item.shared ? '撤回分享' : '告诉家人' }}</button>
      </article>
      <div v-if="historyTotal > 20" class="plan-actions">
        <button class="elder-secondary" :disabled="historyPage <= 1" @click="loadHistory(historyPage - 1)">上一页</button>
        <button class="elder-secondary" :disabled="historyPage * 20 >= historyTotal" @click="loadHistory(historyPage + 1)">下一页</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.plan-row { grid-template-columns: auto minmax(0, 1fr) auto; }
.plan-actions { display: flex; flex-wrap: wrap; gap: .55rem; }
.plan-actions button, .plan-row button { min-height: 3.25rem; }
.plan-row h2 { overflow-wrap: anywhere; }
.plan-more summary { padding: .65rem 0; cursor: pointer; }
@media (max-width: 750px) {
  .plan-row { grid-template-columns: auto minmax(0, 1fr); }
  .plan-row > .plan-actions, .plan-row > button { grid-column: 1 / -1; }
}
</style>
