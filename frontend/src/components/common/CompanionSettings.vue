<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { errorMessage } from '../../api'
import { experience, type SpeechCapabilities } from '../../api/experience'
import { personal } from '../../api/personalMemory'
import { useSpeech } from '../../composables/speech'
import { useStreamSpeech } from '../../composables/streamSpeech'
import { useSession } from '../../stores/session'

const props = defineProps<{ elder?: boolean }>()
const session = useSession()
const record = ref<Awaited<ReturnType<typeof experience.preferences>>>()
const speechCaps = ref<SpeechCapabilities>()
const people = ref<Awaited<ReturnType<typeof personal.relatives>>>([])
const relation = ref('')
const busy = ref(false)
const previewing = ref(false)
const previewNote = ref('')
const status = ref('')
const error = ref('')
const dialect = ref<Awaited<ReturnType<typeof experience.dialectQuality>>>()
const topics = { none: '不指定', family: '家人', music: '音乐', garden: '花草', daily: '日常生活' }

const { speak, stop: stopDeviceSpeech } = useSpeech()
const { play: playStream, stop: stopStream, lastEngine } = useStreamSpeech()

function stopPreview() {
  stopStream()
  stopDeviceSpeech()
  previewing.value = false
}

function run(task: (account: NonNullable<typeof session.account>) => Promise<void>) {
  const account = session.account
  if (!account?.elderId || busy.value) return
  busy.value = true
  error.value = status.value = ''
  void task(account).catch((reason) => { error.value = errorMessage(reason) }).finally(() => { busy.value = false })
}

async function read(account: NonNullable<typeof session.account>) {
  const [prefRes, capRes] = await Promise.all([
    experience.preferences(account),
    experience.speechCapabilities(account).catch(() => undefined),
  ])
  record.value = prefRes
  speechCaps.value = capRes
  relation.value = record.value.family_editor_id || ''
  if (props.elder) people.value = await personal.relatives(account)
  else dialect.value = await experience.dialectQuality(account).catch(() => undefined)
}

function load() { run(read) }

function reset() {
  stopPreview()
  run(async (account) => {
    await experience.reset(account)
    await read(account)
    status.value = '已恢复默认角色与陪伴风格，并收回家属授权。'
  })
}

function save() {
  const preferences = record.value?.preferences
  if (!preferences) return
  run(async (account) => {
    record.value = await experience.save(account, preferences)
    status.value = 'AI 角色与陪伴偏好已保存。'
  })
}

function setEmotion(enabled: boolean) {
  run(async (account) => {
    record.value = await experience.emotion(account, enabled)
    status.value = enabled ? '已开启短时心情反馈。' : '已关闭，之前的心情线索不再使用。'
  })
}

function delegate() {
  run(async (account) => {
    record.value = await experience.delegate(account, relation.value || null)
    status.value = relation.value ? '已允许该家属协助设置陪伴偏好。' : '已收回家属设置权限。'
  })
}

function previewVoice() {
  const account = session.account
  const prefs = record.value?.preferences
  if (!account?.elderId || !prefs) return
  if (previewing.value) {
    stopPreview()
    previewNote.value = '已停止试听。'
    return
  }
  stopPreview()
  previewing.value = true
  previewNote.value = '正在通过本地 Breeze-TTS 合成试听语音…'
  const elderCall = prefs.elder_title ? `${prefs.elder_title}，` : ''
  const pronoun = prefs.form_of_address === 'respectful' ? '您' : '你'
  const sampleText = `${elderCall}您好，我是${prefs.ai_name || '栖护'}，今天外面天气不错，我陪${pronoun}慢慢聊聊天。`
  const slow = prefs.pace === 'slow'
  const events = {
    onStart() {
      const eng = lastEngine.value === 'breeze-tts-2'
        ? 'Breeze-TTS 2 真实合成'
        : lastEngine.value === 'windows-sapi-fallback'
          ? 'Windows SAPI 回退'
          : '设备朗读'
      previewNote.value = `正在播放（${eng} · ${slow ? '慢速 0.85x' : '正常语速 1.0x'}）：${sampleText}`
    },
    onEnd() {
      previewing.value = false
    },
    onError(message: string) {
      previewing.value = false
      previewNote.value = `试听提示：${message}`
    },
  }
  const fallback = () => speak(sampleText, 'p63-settings-preview', '温和女声', events, { language: prefs.language, slow })
  void playStream(account, sampleText, events, { language: prefs.language, slow, voiceProfile: prefs.voice_profile }, fallback)
}

onMounted(load)
onBeforeUnmount(stopPreview)
</script>

<template>
  <section class="companion-settings" aria-label="陪伴角色与风格">
    <p v-if="error" class="inline-notice warn" role="alert">
      {{ error }} <button type="button" class="btn secondary" :disabled="busy" @click="load">重新读取</button>
    </p>
    <p v-if="!record && busy" role="status">正在读取陪伴设置…</p>
    <template v-if="record">
      <form class="form" @submit.prevent="save">
        <fieldset :disabled="busy" class="companion-fields">
          <label>AI 助手称呼<input v-model="record.preferences.ai_name" maxlength="16" placeholder="默认：栖护" required /></label>
          <label>对老人的称呼<input v-model="record.preferences.elder_title" maxlength="12" placeholder="选填，如：奶奶、爷爷" /></label>
          <label>人称称呼
            <select v-model="record.preferences.form_of_address">
              <option value="respectful">用「您」</option>
              <option value="friendly">用「你」</option>
            </select>
          </label>
          <label>说话风格
            <select v-model="record.preferences.tone">
              <option value="warm">温和亲切</option>
              <option value="gentle_patient">耐心慢聊（认知障碍友好）</option>
              <option value="direct">直接明了</option>
            </select>
          </label>
          <label>回复长短
            <select v-model="record.preferences.length">
              <option value="standard">适中（2~3 句）</option>
              <option value="brief">短一点（1~2 句）</option>
            </select>
          </label>
          <label>朗读语速
            <select v-model="record.preferences.pace">
              <option value="normal">正常（1.0x）</option>
              <option value="slow">慢一点（0.85x 适老化）</option>
            </select>
          </label>
          <label>Breeze-TTS 音色
            <select v-model="record.preferences.voice_profile">
              <option
                v-for="p in (speechCaps?.profiles?.length ? speechCaps.profiles : [
                  { id: 'qihu_family', label: '亲情参考音色（qihu_family）', available: true },
                  { id: 'warm_female', label: '温和女声（指令设计）', available: true },
                  { id: 'calm_male', label: '沉稳男声（指令设计）', available: true },
                ])"
                :key="p.id"
                :value="p.id"
              >
                {{ p.label }}{{ speechCaps && !p.available ? '（当前不可用）' : '' }}
              </option>
            </select>
          </label>
          <label>语言偏好
            <select v-model="record.preferences.language">
              <option value="zh-CN">普通话</option>
              <option value="zh-HK">粤语（仅识别与文本，朗读走普通话/设备）</option>
              <option value="en-US">英语</option>
            </select>
          </label>
          <label>愿意聊的话题
            <select v-model="record.preferences.familiar_topic">
              <option v-for="(name, id) in topics" :key="id" :value="id">{{ name }}</option>
            </select>
          </label>
          <label>少主动聊的话题
            <select v-model="record.preferences.avoided_topic">
              <option v-for="(name, id) in topics" :key="id" :value="id">{{ name }}</option>
            </select>
          </label>
          <label>希望聊的活动
            <select v-model="record.preferences.activity">
              <option value="none">不指定</option>
              <option value="story">聊故事</option>
              <option value="music">聊音乐</option>
              <option value="garden">聊花草</option>
            </select>
          </label>
          <label>联系家人建议
            <select v-model="record.preferences.family_contact">
              <option value="when_missed">想家时可提醒</option>
              <option value="on_request">我主动提出时</option>
            </select>
          </label>
        </fieldset>

        <label class="companion-check-row">
          <input v-model="record.preferences.auto_read" type="checkbox" :disabled="busy" />
          收到回复后自动朗读（适老化语音陪伴）
        </label>

        <div v-if="speechCaps" class="companion-tts-info" role="status">
          <p>
            <strong>当前语音引擎：</strong>
            {{ speechCaps.breeze_available ? `Breeze-TTS 2 已连接（${speechCaps.sample_rate} Hz）` : speechCaps.fallback_available ? 'Breeze-TTS 2 未连接，当前将自动回退 Windows SAPI' : '仅浏览器设备朗读' }}
          </p>
          <p class="muted">
            能力说明：Breeze-TTS 2 支持中文普通话与英语；不支持粤语语音合成与多音色混合；模型无原生 speed 数值参数，慢速通过指令引导与浏览器 0.85x 等音高播放实现。
          </p>
        </div>

        <p v-if="!elder && dialect">
          本机粤语识别{{ dialect.available ? '可用' : '暂不可用' }}。有转写 {{ dialect.recognized }} 次，空结果 {{ dialect.empty }} 次，服务失败 {{ dialect.unavailable }} 次。
        </p>

        <div class="companion-btn-row">
          <button :class="elder ? 'elder-secondary fill' : 'btn primary'" :disabled="busy">保存陪伴风格</button>
          <button
            v-if="elder"
            type="button"
            class="elder-secondary"
            :disabled="busy"
            @click="previewVoice"
          >
            {{ previewing ? '停止试听' : '用当前设置试听 Breeze-TTS' }}
          </button>
        </div>
        <p v-if="previewNote" role="status" class="inline-notice">{{ previewNote }}</p>
      </form>

      <div v-if="elder" class="form mt-4">
        <button type="button" class="elder-secondary" :aria-pressed="record.emotion_enabled" :disabled="busy" @click="setEmotion(!record.emotion_enabled)">
          {{ record.emotion_enabled ? '关闭短时心情反馈' : '开启短时心情反馈' }}
        </button>
        <p>开启后，栖护只在这次聊天短时参考您明确说出的心情。您可以随时更正、清除或关闭。</p>
        <label>允许家属帮我调整风格
          <select v-model="relation" :disabled="busy">
            <option value="">仅我自己</option>
            <option v-for="person in people" :key="person.id" :value="person.id">{{ person.name }}</option>
          </select>
        </label>
        <button type="button" class="elder-secondary" :disabled="busy" @click="delegate">保存家属授权</button>
        <p>这项授权只允许调整陪伴风格，绝不会开放私人记忆确认或修改权限。</p>
        <details>
          <summary>恢复默认设置</summary>
          <p>将恢复默认角色与风格、关闭短时心情反馈，并收回家属协助权限。</p>
          <button type="button" class="elder-secondary" :disabled="busy" @click="reset">确认恢复默认设置</button>
        </details>
      </div>
    </template>
    <p v-if="status" class="inline-notice" role="status">{{ status }}</p>
  </section>
</template>

<style scoped>
.companion-fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr));
  gap: 14px;
  padding: 0;
  border: 0;
  margin: 0;
}
.companion-settings :is(select, input:not([type="checkbox"]), button) { min-height: 44px; }
.companion-settings input:not([type="checkbox"]) {
  padding: 6px 12px;
  border-radius: 10px;
  border: 1px solid var(--elder-line, var(--line, rgba(140, 110, 80, 0.3)));
  font: inherit;
}
.companion-settings p { line-height: 1.6; }
.companion-check-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14.5px;
  margin-top: 6px;
}
.companion-tts-info {
  padding: 10px 14px;
  border-radius: 14px;
  background: rgba(250, 245, 238, 0.85);
  border: 1px solid rgba(160, 130, 100, 0.25);
  font-size: 13.5px;
}
.companion-tts-info p { margin: 2px 0; }
.companion-btn-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-top: 6px;
}
</style>
