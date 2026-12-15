<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AudioLines, Check, ChevronRight, Headphones, LockKeyhole, MessageCircle, Pause, Phone, Plus, ShieldCheck, Volume2 } from 'lucide-vue-next'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Modal from '../../components/common/Modal.vue'
import Tag from '../../components/common/Tag.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import CompanionSettings from '../../components/common/CompanionSettings.vue'
import { useSession } from '../../stores/session'
import { useFeedback } from '../../stores/feedback'
import { useSpeech } from '../../composables/speech'
import { consentAvailable } from '../../mocks/service'
import { errorMessage, mockMode } from '../../api'
import { experience } from '../../api/experience'
import { personal } from '../../api/personalMemory'
import type { Command, Preferences } from '../../types'

const session = useSession()
const feedback = useFeedback()
const route = useRoute()
const router = useRouter()
const data = computed(() => session.data!)
const conversation = computed(() => data.value.chats.find((item) => item.id === route.query.conversation))
const conversationTask = computed(() => {
  const current = conversation.value
  if (!current) return undefined
  return data.value.traces.find((trace) => trace.source ? trace.source.kind === 'conversation' && trace.source.id === current.id : trace.id === current.id)
})
const { speechError, reading, paused, speak } = useSpeech()
const selectedVoice = ref<Preferences['voice']>(data.value.preferences.voice)
const consent = ref<{ speaker: string; scope: string; expires: string; relationId?: string }>()
const people = ref<Awaited<ReturnType<typeof personal.relatives>>>([])
const voiceRequests = ref<Awaited<ReturnType<typeof experience.voiceRequests>>>([])
const media = ref<Awaited<ReturnType<typeof experience.media>>>()
const mediaError = ref('')
const voiceId = ref('')
const voiceRequest = ref('')
const confirmingVoice = ref(false)
const enrolling = ref(false)
const consentFilter = ref('')
const consentRows = computed(() => data.value.consents.map((item) => ({
  ...item, effective: item.status === '已授权' && !consentAvailable(data.value, item.id) ? '已过期' as const : item.status,
})).filter((item) => !consentFilter.value || item.effective === consentFilter.value))
const consentTone = { 已授权: 'ok', 待授权: 'warn', 已撤销: 'neutral', 已过期: 'neutral' } as const
const recording = ref<{ title: string; file?: File }>()
const allowed = ref(false)
const uploading = ref(false)
const task = ref<{ title: string; prompt: string; action: Command }>()
const tones: Array<{ name: Preferences['voice']; desc: string }> = [
  { name: '温和女声', desc: '语速舒缓亲切，适合日常闲聊与生活提醒' },
  { name: '沉稳男声', desc: '吐字清晰沉稳，适合播报日程与安全提示' },
]
const sample = '您好，我是栖护陪伴助手。今天可以和我聊聊天，也可以看看家人设置的安排。'

async function applyConsent() {
  if (consent.value && await session.change({ type: 'consent.request', ...consent.value }, '授权申请已登记，等待声音本人确认')) {
    consent.value = undefined
    await refreshMedia()
  }
}

async function refreshMedia() {
  const account = session.account
  const epoch = session.epoch
  if (mockMode || account?.role !== 'family' || !account.elderId) return
  mediaError.value = ''
  try {
    const [current, requests, relatives] = await Promise.all([
      experience.media(account), experience.voiceRequests(account), personal.relatives(account),
    ])
    if (epoch === session.epoch) {
      media.value = current
      voiceRequests.value = requests
      people.value = relatives
    }
  } catch (reason) { if (epoch === session.epoch) mediaError.value = errorMessage(reason) }
}
watch(() => session.epoch, refreshMedia, { immediate: true })

async function enroll() {
  const account = session.account
  const epoch = session.epoch
  if (!account?.elderId || enrolling.value || !confirmingVoice.value || !voiceRequest.value) return
  enrolling.value = true
  mediaError.value = ''
  try {
    await experience.enrollVoice(account, voiceRequest.value, voiceId.value.trim())
    confirmingVoice.value = false
    voiceId.value = voiceRequest.value = ''
    await Promise.all([session.load(true), refreshMedia()])
  } catch (reason) { if (epoch === session.epoch) mediaError.value = errorMessage(reason) }
  finally { enrolling.value = false }
}

async function upload() {
  const entry = recording.value
  if (!entry?.file || !entry.file.type.startsWith('audio/') || entry.file.size > 1024 * 1024 || !allowed.value) {
    feedback.show({ kind: 'error', title: '无法添加录音', detail: '请确认分享许可，并选择 1 MB 以内的音频。' })
    return
  }
  uploading.value = true
  try {
    const file = entry.file
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = () => reject(new Error('无法读取音频。'))
      reader.readAsDataURL(file)
    })
    if (await session.change({ type: 'recording.add', value: { title: entry.title, filename: file.name, dataUrl } }, '录音已添加，可在老人端播放')) recording.value = undefined
  } catch { feedback.show({ kind: 'error', title: '无法读取录音', detail: '请更换音频文件。' }) }
  finally { uploading.value = false }
}

async function confirm() {
  if (task.value && await session.change(task.value.action, '操作已保存')) { task.value = undefined; await refreshMedia() }
}
</script>

<template>
  <div class="stack">
    <PageHeader title="亲属声音管理" description="管理 AI 陪伴音色、家人分享的真实问候录音与声音合规授权。">
      <RouterLink class="btn secondary" to="/family/elders/lin"><Phone :size="16" />真实亲属联系方式</RouterLink>
    </PageHeader>

    <Panel v-if="!mockMode && session.account?.elderId" title="陪伴风格与授权" description="仅老人本人指定的家属可以协助设置。">
      <CompanionSettings :key="session.epoch" />
    </Panel>

    <div class="two-col">
      <Panel title="普通 AI 声音" description="选择老人端默认播报音色，播放时持续显示 AI 合成标识。">
        <div class="voice-grid">
          <div
            v-for="tone in tones"
            :key="tone.name"
            class="voice-tile"
            :class="{ 'is-selected': selectedVoice === tone.name }"
            @click="selectedVoice = tone.name"
          >
            <div class="voice-tile-head">
              <span class="icon-box"><AudioLines :size="18" /></span>
              <div class="voice-tile-title">
                <strong>{{ tone.name }}</strong>
                <Tag v-if="data.preferences.voice === tone.name" tone="ok"><Check :size="11" /> 当前默认</Tag>
              </div>
              <button
                type="button"
                class="btn secondary small"
                @click.stop="speak(sample, tone.name, tone.name)"
              >
                <Pause v-if="reading === tone.name && !paused" :size="14" />
                <Volume2 v-else :size="14" />
                {{ reading === tone.name && !paused ? '暂停' : '试听' }}
              </button>
            </div>
            <p class="voice-tile-desc">{{ tone.desc }}</p>
          </div>
        </div>
        <div class="row mt-4">
          <button
            type="button"
            class="btn primary small"
            :disabled="session.saving || selectedVoice === data.preferences.voice"
            @click="session.change({ type: 'preferences', value: { voice: selectedVoice } }, '陪伴语音设置已更新')"
          >
            {{ selectedVoice === data.preferences.voice ? '已设为当前默认' : `将「${selectedVoice}」设为默认` }}
          </button>
        </div>
        <p v-if="speechError" class="inline-notice mt-3" role="status">{{ speechError }}</p>
      </Panel>

      <Panel title="亲属真实录音" description="已获许可的真实问候录音，可在老人端「联系家人」播放。">
        <template #actions>
          <button v-if="mockMode" class="btn primary small" @click="allowed = false; recording = { title: '' }"><Plus :size="15" /> 添加录音</button>
          <Tag v-else tone="neutral">录音服务待接入</Tag>
        </template>
        <EmptyState v-if="!data.recordings.length" title="还没有家庭录音" detail="可以添加一小段经亲属同意的真实问候，让老人随时听到熟悉的声音。" />
        <div v-else class="recording-list">
          <article v-for="item in data.recordings" :key="item.id" class="recording-card">
            <div class="recording-head">
              <span class="icon-box"><Headphones :size="17" /></span>
              <div class="record-main"><strong>{{ item.title }}</strong><p>{{ item.filename }}</p></div>
              <button class="link-text danger-link" @click="task = { title: '移除家庭录音', prompt: '录音将从本机和老人端播放列表移除。', action: { type: 'recording.remove', id: item.id } }">移除</button>
            </div>
            <audio class="recording-audio" controls preload="none" :src="item.dataUrl" :aria-label="item.title"></audio>
          </article>
        </div>
      </Panel>
    </div>

    <Panel title="声音合规授权" description="声音本人明确确认后，系统才可将已验证的音色用于合成试听。">
      <template #actions>
        <select v-model="consentFilter" class="select-sm" aria-label="筛选声音授权状态">
          <option value="">全部状态</option>
          <option v-for="state in Object.keys(consentTone)" :key="state">{{ state }}</option>
        </select>
        <button class="btn primary small" @click="consent = { speaker: '', scope: '', expires: '' }"><Plus :size="15" />登记授权申请</button>
      </template>

      <div v-if="consentRows.length" class="consent-list">
        <article v-for="item in consentRows" :key="item.id" class="consent-card">
          <span class="icon-box" :class="item.effective === '已授权' ? 'ok' : 'neutral'"><ShieldCheck v-if="item.effective === '已授权'" :size="18" /><LockKeyhole v-else :size="18" /></span>
          <div class="record-main">
            <div class="row">
              <strong>{{ item.speaker }}</strong>
              <Tag :tone="consentTone[item.effective]" dot>{{ item.effective }}</Tag>
            </div>
            <p>{{ item.scope }} · 有效期至 {{ item.expires }}</p>
            <small>{{ item.effective === '已授权' ? (mockMode ? '演示授权' : '已登记有效授权') : '此授权当前不可用于合成' }}</small>
          </div>
          <button
            v-if="item.status !== '已撤销'"
            class="btn secondary small danger-link"
            @click="task = { title: '撤销声音授权', prompt: '撤销后将拒绝新的试听，授权记录会保留供审计。', action: { type: 'consent.revoke', id: item.id } }"
          >
            撤销授权
          </button>
        </article>
      </div>
      <EmptyState v-else :title="consentFilter ? '没有符合状态的授权' : '还没有授权申请'" />

      <p v-if="!mockMode && media" class="inline-notice mt-3">亲属音色{{ media.authorized_voice === 'unconfigured' ? '服务尚未配置' : ' · 测试服务' }}。视频陪伴服务尚未配置。</p>
      <p v-if="mediaError" role="alert" class="inline-notice warn mt-3">{{ mediaError }}</p>
      <form v-if="media?.authorized_voice === 'test_provider' && voiceRequests.some((item) => item.status === 'pending')" class="form mt-4" @submit.prevent="enroll">
        <label>授权申请<select v-model="voiceRequest" required><option value="">请选择</option><option v-for="item in voiceRequests.filter((item) => item.status === 'pending')" :key="item.id" :value="item.id">{{ item.scope }} · 至 {{ item.expires }}</option></select></label>
        <label>已验证的音色 ID<input v-model="voiceId" required maxlength="100" /></label>
        <label class="check"><input v-model="confirmingVoice" type="checkbox" required />我同意在本申请的有效期内，用我的音色播放栖护 AI 标识试听。</label>
        <div><button class="btn primary" :disabled="enrolling">本人确认授权</button></div>
      </form>
    </Panel>

    <Panel id="conversation-records" title="陪伴对话记录" :description="`最近 ${Math.min(12, data.chats.length)} 条老人与 AI 陪伴助手的对话摘要`">
      <div v-if="data.chats.length" class="chat-feed">
        <article v-for="item in data.chats.slice(0, 12)" :key="item.id" class="chat-feed-card">
          <div class="chat-feed-head">
            <span class="icon-box"><MessageCircle :size="16" /></span>
            <div class="chat-feed-meta">
              <strong>{{ item.question }}</strong>
              <small>{{ item.time }} · {{ item.source || item.topic }}</small>
            </div>
            <Tag tone="info">AI 陪伴</Tag>
          </div>
          <p class="chat-feed-answer">{{ item.answer }}</p>
        </article>
      </div>
      <EmptyState v-else title="还没有陪伴对话" detail="老人与陪伴助手聊天后，对话摘要会显示在这里。" />
    </Panel>

    <Modal v-if="conversation" title="陪伴对话详情" @close="router.replace({ query: { ...route.query, conversation: undefined } })">
      <div class="row"><Tag tone="info">AI 陪伴助手</Tag><span class="muted">{{ conversation.time }} · {{ conversation.topic }}</span></div>
      <dl class="source-conversation"><div><dt>提问</dt><dd>{{ conversation.question }}</dd></div><div><dt>回复</dt><dd>{{ conversation.answer }}</dd></div></dl>
      <p v-if="conversation.source" class="muted">回答来源 · {{ conversation.source }}</p>
      <RouterLink v-if="conversationTask" class="link-text justify-self-start" :to="{ path: '/family/agents', query: { trace: conversationTask.id } }">打开关联协作任务 <ChevronRight :size="15" /></RouterLink>
    </Modal>
    <Modal v-if="recording" title="添加真实家庭录音" submit="保存录音" :busy="uploading || session.saving" @close="recording = undefined" @submit="upload"><label>录音标题<input v-model="recording.title" required maxlength="60" /></label><label>音频文件<input type="file" accept="audio/*" required @change="recording.file = ($event.target as HTMLInputElement).files?.[0]" /></label><label class="check"><input v-model="allowed" required type="checkbox" /> 已获得录音分享许可</label><p class="muted">文件上限 1 MB。本机演示请使用获准测试的录音。</p></Modal>
    <Modal v-if="consent" title="登记声音授权申请" submit="登记申请" :busy="session.saving" @close="consent = undefined" @submit="applyConsent"><label v-if="!mockMode">关联声音本人账号<select v-model="consent.relationId"><option :value="undefined">暂不关联</option><option v-for="person in people" :key="person.id" :value="person.id">{{ person.name }}</option></select></label><label>声音所属亲属<input v-model="consent.speaker" required maxlength="35" /></label><label>授权用途<input v-model="consent.scope" required maxlength="150" /></label><label>计划到期时间<input v-model="consent.expires" type="date" required /></label><p class="muted">登记后为待授权状态，此操作不视为声音本人同意。</p></Modal>
    <Modal v-if="task" :title="task.title" submit="确认" :busy="session.saving" @close="task = undefined" @submit="confirm"><p>{{ task.prompt }}</p></Modal>
  </div>
</template>

<style scoped>
.voice-grid { display: grid; gap: 12px; }
.voice-tile {
  display: grid;
  gap: 8px;
  padding: 15px 16px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1.5px solid var(--line);
  cursor: pointer;
  transition: border-color 160ms, background 160ms;
}
.voice-tile:hover { border-color: var(--line-strong); background: var(--surface); }
.voice-tile.is-selected { border-color: var(--ink); background: var(--surface); box-shadow: var(--shadow-soft); }
.voice-tile-head { display: flex; align-items: center; gap: 12px; }
.voice-tile-title { flex: 1; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.voice-tile-title strong { font-size: 15px; font-weight: 680; }
.voice-tile-desc { color: var(--muted); font-size: 12.5px; line-height: 1.5; padding-left: 50px; }

.recording-list, .consent-list { display: grid; gap: 12px; }
.recording-card, .consent-card {
  display: grid;
  gap: 10px;
  padding: 14px 16px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
}
.recording-head { display: flex; align-items: center; gap: 12px; }
.recording-audio { width: 100%; height: 38px; }
.consent-card { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; }

.chat-feed { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.chat-feed-card {
  display: grid;
  gap: 10px;
  padding: 16px 18px;
  border-radius: 18px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  transition: border-color 160ms var(--ease-ui), background 160ms var(--ease-ui), box-shadow 160ms var(--ease-ui);
}
.chat-feed-card:hover { border-color: var(--line-strong); background: var(--surface); box-shadow: var(--shadow-soft); }
.chat-feed-head { display: flex; align-items: flex-start; gap: 10px; }
.chat-feed-head .icon-box { width: 32px; height: 32px; border-radius: 10px; background: var(--surface); }
.chat-feed-meta { flex: 1; min-width: 0; display: grid; gap: 2px; }
.chat-feed-meta strong { font-size: 14.5px; font-weight: 680; overflow-wrap: anywhere; }
.chat-feed-meta small { color: var(--muted); font-size: 12px; }
.chat-feed-answer { color: var(--subtle); font-size: 13.5px; line-height: 1.6; padding: 10px 12px; border-radius: 12px; background: var(--surface); border: 1px solid var(--line); }

@media (max-width: 820px) {
  .chat-feed { grid-template-columns: 1fr; }
}
</style>
