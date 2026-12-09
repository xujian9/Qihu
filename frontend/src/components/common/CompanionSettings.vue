<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { errorMessage } from '../../api'
import { experience } from '../../api/experience'
import { personal } from '../../api/personalMemory'
import { useSession } from '../../stores/session'

const props = defineProps<{ elder?: boolean }>()
const session = useSession()
const record = ref<Awaited<ReturnType<typeof experience.preferences>>>()
const people = ref<Awaited<ReturnType<typeof personal.relatives>>>([])
const relation = ref('')
const busy = ref(false)
const status = ref('')
const error = ref('')
const dialect = ref<Awaited<ReturnType<typeof experience.dialectQuality>>>()
const topics = { none: '不指定', family: '家人', music: '音乐', garden: '花草', daily: '日常生活' }

function run(task: (account: NonNullable<typeof session.account>) => Promise<void>) {
  const account = session.account
  if (!account?.elderId || busy.value) return
  busy.value = true
  error.value = status.value = ''
  void task(account).catch((reason) => { error.value = errorMessage(reason) }).finally(() => { busy.value = false })
}

async function read(account: NonNullable<typeof session.account>) {
  record.value = await experience.preferences(account)
  relation.value = record.value.family_editor_id || ''
  if (props.elder) people.value = await personal.relatives(account)
  else dialect.value = await experience.dialectQuality(account).catch(() => undefined)
}
function load() { run(read) }
function reset() {
  run(async (account) => {
    await experience.reset(account)
    await read(account)
    status.value = '已恢复默认风格，并收回家属授权。'
  })
}
function save() {
  const preferences = record.value?.preferences
  if (!preferences) return
  run(async (account) => {
    record.value = await experience.save(account, preferences)
    status.value = '陪伴偏好已保存。'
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
onMounted(load)
</script>

<template>
  <section class="companion-settings" aria-label="陪伴风格">
    <p v-if="error" class="inline-notice warn" role="alert">{{ error }} <button type="button" class="btn secondary" :disabled="busy" @click="load">重新读取</button></p>
    <p v-if="!record && busy" role="status">正在读取陪伴设置…</p>
    <template v-if="record">
      <form class="form" @submit.prevent="save">
        <fieldset :disabled="busy" class="companion-fields">
          <label>怎么称呼我<select v-model="record.preferences.form_of_address"><option value="respectful">用「您」</option><option value="friendly">用「你」</option></select></label>
          <label>说话风格<select v-model="record.preferences.tone"><option value="warm">温和</option><option value="direct">直接明了</option></select></label>
          <label>朗读速度<select v-model="record.preferences.pace"><option value="normal">正常</option><option value="slow">慢一点</option></select></label>
          <label>回复长短<select v-model="record.preferences.length"><option value="standard">适中</option><option value="brief">短一点</option></select></label>
          <label>愿意聊的话题<select v-model="record.preferences.familiar_topic"><option v-for="(name, id) in topics" :key="id" :value="id">{{ name }}</option></select></label>
          <label>少主动聊的话题<select v-model="record.preferences.avoided_topic"><option v-for="(name, id) in topics" :key="id" :value="id">{{ name }}</option></select></label>
          <label>希望聊的活动<select v-model="record.preferences.activity"><option value="none">不指定</option><option value="story">聊故事</option><option value="music">聊音乐</option><option value="garden">聊花草</option></select></label>
          <label>联系家人建议<select v-model="record.preferences.family_contact"><option value="when_missed">想家时可提醒</option><option value="on_request">我主动提出时</option></select></label>
          <label>语言偏好<select v-model="record.preferences.language"><option value="zh-CN">普通话</option><option value="zh-HK">粤语</option><option value="en-US">英语</option></select></label>
          <p v-if="!elder && dialect">本机粤语{{ dialect.available ? '可用' : '暂不可用' }}。有转写 {{ dialect.recognized }} 次，空结果 {{ dialect.empty }} 次，服务失败 {{ dialect.unavailable }} 次。</p>
        </fieldset>
        <p class="muted">语言偏好会保存。语音识别与朗读取决于浏览器及设备支持。</p>
        <button :class="elder ? 'elder-secondary' : 'btn primary'" :disabled="busy">保存陪伴风格</button>
      </form>
      <div v-if="elder" class="form mt-4">
        <button type="button" class="elder-secondary" :aria-pressed="record.emotion_enabled" :disabled="busy" @click="setEmotion(!record.emotion_enabled)">
          {{ record.emotion_enabled ? '关闭短时心情反馈' : '开启短时心情反馈' }}
        </button>
        <p>开启后，栖护只在这次聊天短时参考您明确说出的心情。您可以随时更正、清除或关闭。</p>
        <label>允许家属帮我调整风格<select v-model="relation" :disabled="busy"><option value="">仅我自己</option><option v-for="person in people" :key="person.id" :value="person.id">{{ person.name }}</option></select></label>
        <button type="button" class="elder-secondary" :disabled="busy" @click="delegate">保存家属授权</button>
        <p>这项授权只允许调整陪伴风格。</p>
        <details>
          <summary>恢复默认设置</summary>
          <p>将恢复默认风格、关闭短时心情反馈，并收回家属协助权限。</p>
          <button type="button" class="elder-secondary" :disabled="busy" @click="reset">确认恢复默认设置</button>
        </details>
      </div>
    </template>
    <p v-if="status" class="inline-notice" role="status">{{ status }}</p>
  </section>
</template>

<style scoped>
.companion-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 180px), 1fr)); gap: 16px; padding: 0; border: 0; margin: 0; }
.companion-settings :is(select, button) { min-height: 44px; }
.companion-settings p { line-height: 1.6; }
</style>
