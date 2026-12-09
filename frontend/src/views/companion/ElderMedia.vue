<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { errorMessage } from '../../api'
import { experience } from '../../api/experience'
import { personal } from '../../api/personalMemory'
import { onMemoryInvalidation } from '../../composables/memoryEvents'
import { useSpeech } from '../../composables/speech'
import { useStreamSpeech } from '../../composables/streamSpeech'
import { photoInvalidationKey } from '../../domain/photoInvalidation'
import type { Account } from '../../types'
import { useSession } from '../../stores/session'

const props = defineProps<{ embedded?: boolean; familyPhotoId?: string; conversationId?: string }>()
const session = useSession()
const source = ref('')
const result = ref<Awaited<ReturnType<typeof experience.image>>>()
const error = ref('')
const busy = ref(false)
const selectedImage = ref<File>()
const question = ref('')
const observation = ref<{ status: string; answer: string }>()
let imageConversation: string | undefined
const vision = ref('')
const voices = ref<Awaited<ReturnType<typeof experience.voices>>>([])
const choice = ref('')
const audioUrl = ref('')
const player = ref<HTMLAudioElement>()
const audioError = ref('')
const previewing = ref(false)
const ordinaryPreview = ref(false)
const localSpeech = ref(false)
const { speak, stop: stopSpeech } = useSpeech()
const { play: playStream, stop: stopStream } = useStreamSpeech()
let audioRequest: AbortController | undefined
let active: AbortController | undefined
let authorizationCheck: ReturnType<typeof setTimeout> | undefined
let authorizationRequest: AbortController | undefined
const allowed = ['image/jpeg', 'image/png', 'image/webp']

function stopPreview() {
  audioRequest?.abort()
  audioRequest = undefined
  previewing.value = false
  ordinaryPreview.value = false
  stopStream()
  stopSpeech()
  player.value?.pause()
  if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
  audioUrl.value = ''
}

function previewOrdinaryVoice(fallback = false) {
  const account = session.account
  if (!account?.elderId) return
  stopPreview()
  audioError.value = fallback ? '亲情音色暂不可用，正在使用普通合成语音。' : ''
  ordinaryPreview.value = true
  const text = '您好，我是栖护 AI 陪伴助手。您正在听的是普通合成语音。'
  const events = {
    onStart() {},
    onEnd() { ordinaryPreview.value = false },
    onError(message: string) { ordinaryPreview.value = false; audioError.value = message },
  }
  const device = () => speak(text, 'ordinary-preview', '温和女声', events)
  if (localSpeech.value) void playStream(account, text, events, {}, device)
  else device()
}

async function loadVoices() {
  const account = session.account
  if (!account?.elderId) return
  try { voices.value = await experience.voices(account) }
  catch (reason) { audioError.value = errorMessage(reason) }
}

async function preview() {
  const account = session.account
  if (!account?.elderId || !choice.value) return
  stopPreview()
  audioError.value = ''
  const request = new AbortController()
  audioRequest = request
  previewing.value = true
  try {
    const clip = await experience.previewVoice(account, choice.value, request.signal)
    if (audioRequest === request) audioUrl.value = URL.createObjectURL(clip)
  } catch (reason) {
    if (audioRequest === request) {
      audioError.value = errorMessage(reason)
      previewOrdinaryVoice(true)
      await loadVoices()
    }
  } finally { if (audioRequest === request) { audioRequest = undefined; previewing.value = false } }
}

function clear() {
  invalidateObservation()
  active?.abort()
  active = undefined
  if (source.value) URL.revokeObjectURL(source.value)
  source.value = ''
  result.value = undefined
  selectedImage.value = undefined
  question.value = ''
  observation.value = undefined
  imageConversation = undefined
  busy.value = false
  error.value = ''
}

function invalidateObservation() {
  clearTimeout(authorizationCheck)
  authorizationRequest?.abort()
  authorizationRequest = undefined
  observation.value = undefined
  if (!selectedImage.value) { active?.abort(); active = undefined; busy.value = false }
}

onMemoryInvalidation((online) => {
  if (!selectedImage.value) invalidateObservation()
  if (!ordinaryPreview.value) stopPreview()
  voices.value = []
  choice.value = ''
  if (online) void loadVoices()
})

function continueObservation(account: Account, photoId: string, revision: string) {
  authorizationCheck = setTimeout(async () => {
    const request = new AbortController()
    authorizationRequest = request
    const deadline = setTimeout(invalidateObservation, 2000)
    try {
      const current = await experience.photoVersion(account, photoId, request.signal)
      if (authorizationRequest !== request) return
      if (current === revision && !document.hidden) continueObservation(account, photoId, revision)
      else invalidateObservation()
    } catch {
      if (authorizationRequest === request) invalidateObservation()
    } finally { clearTimeout(deadline) }
  }, 1800)
}

function observeStorage(event: StorageEvent) { if (event.key === photoInvalidationKey && !selectedImage.value) invalidateObservation() }
function hideObservation() { if (document.hidden && !selectedImage.value) invalidateObservation() }
async function selectImage(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  clear()
  const account = session.account
  if (!account?.elderId) return
  if (!allowed.includes(file.type) || file.size > 4 * 1024 * 1024) {
    error.value = '请选择 4 MB 以内的 JPEG、PNG 或 WebP 照片。'
    return
  }
  const request = new AbortController()
  active = request
  busy.value = true
  try {
    const inspected = await experience.image(account, file, request.signal)
    if (active === request) {
      result.value = inspected
      selectedImage.value = file
      source.value = URL.createObjectURL(file)
    }
  } catch (reason) { if (active === request) error.value = errorMessage(reason) }
  finally { if (active === request) { active = undefined; busy.value = false } }
}
async function askAboutImage() {
  const account = session.account
  const file = selectedImage.value
  const photoId = props.familyPhotoId
  if (!account?.elderId || (!file && !photoId) || !question.value.trim() || busy.value) return
  invalidateObservation()
  const request = new AbortController()
  active = request
  busy.value = true
  error.value = ''
  try {
    const conversation = props.conversationId || imageConversation || await personal.open(account, request.signal)
    request.signal.throwIfAborted()
    imageConversation = conversation
    const answer = file
      ? await experience.imageQuestion(account, file, question.value.trim(), request.signal, conversation)
      : await experience.observePhoto(account, photoId!, question.value.trim(), request.signal, conversation)
    if (active === request) {
      observation.value = answer
      if (!file && photoId && 'photo_version' in answer && typeof answer.photo_version === 'string') {
        continueObservation(account, photoId, answer.photo_version)
      }
    }
  } catch (reason) { if (active === request) error.value = errorMessage(reason) }
  finally { if (active === request) { active = undefined; busy.value = false } }
}
onMounted(() => {
  window.addEventListener('storage', observeStorage)
  window.addEventListener(photoInvalidationKey, hideOrInvalidate)
  document.addEventListener('visibilitychange', hideObservation)
  void loadVoices()
  if (session.account?.elderId) void experience.media(session.account).then((data) => {
    vision.value = data.vision ?? ''
    localSpeech.value = data.speech === 'local_stream'
  }).catch(() => {})
})
function hideOrInvalidate() { if (!selectedImage.value) invalidateObservation() }
watch(() => props.familyPhotoId, hideOrInvalidate)
watch(() => session.epoch, clear)
onBeforeUnmount(() => {
  clear(); stopPreview()
  window.removeEventListener('storage', observeStorage)
  window.removeEventListener(photoInvalidationKey, hideOrInvalidate)
  document.removeEventListener('visibilitychange', hideObservation)
})
</script>

<template>
  <component :is="embedded ? 'div' : 'main'" :id="embedded ? undefined : 'main-content'"
    :class="embedded ? 'elder-media elder-media-embedded' : 'elder-shell elder-main elder-media'">
    <template v-if="!embedded">
      <RouterLink :to="{ name: 'elder-companion' }" class="elder-secondary">返回聊天</RouterLink>
      <h1 class="elder-title">图片与视频陪伴</h1>
      <p>这里是栖护 AI 陪伴助手。</p>
    </template>
    <section class="elder-media-section">
      <h2>亲情音色试听</h2>
      <p>试听的是 AI 合成语音。</p>
      <p v-if="audioError" role="alert">{{ audioError }}</p>
      <p v-if="!voices.length">目前没有可试听的授权音色。</p>
      <template v-else>
        <label>选择已授权的声音<select v-model="choice" @change="stopPreview"><option value="">请选择</option><option v-for="voice in voices" :key="voice.id" :value="voice.id">{{ voice.speaker }}</option></select></label>
        <button type="button" class="elder-secondary" :disabled="!choice || previewing" @click="preview">准备试听</button>
        <button v-if="previewing" type="button" class="elder-secondary" @click="stopPreview">取消试听</button>
        <audio v-if="audioUrl" ref="player" controls :src="audioUrl" aria-label="已授权的 AI 合成试听" @ended="stopPreview" @error="previewOrdinaryVoice(true)" />
        <button v-if="audioUrl" type="button" class="elder-secondary" @click="stopPreview">停止试听</button>
      </template>
      <button type="button" class="elder-secondary" @click="ordinaryPreview ? stopPreview() : previewOrdinaryVoice()">{{ ordinaryPreview ? '停止普通朗读' : '试听普通朗读' }}</button>
    </section>
    <section class="elder-media-section">
      <h2>看看一张照片</h2>
      <p>可以问画面里的物品或颜色。新选择的图片由栖护处理，不加入相册或长期记忆。</p>
      <label class="elder-secondary">选择一张照片<input type="file" accept="image/jpeg,image/png,image/webp" aria-label="选择一张照片" @change="selectImage" /></label>
      <label class="elder-secondary">用设备拍一张照<input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" aria-label="用设备拍一张照" @change="selectImage" /></label>
      <p>设备支持时会打开相机。只有您确认的照片会发送。</p>
      <p v-if="busy" role="status">正在检查照片… <button class="elder-secondary" @click="clear">取消</button></p>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="result">
        <img :src="source" alt="您刚才选择的照片" />
        <p>{{ result.format }} · {{ result.orientation }} · {{ result.width }} × {{ result.height }} 像素</p>
        <button class="elder-secondary" @click="clear">移除预览</button>
      </div>
      <form v-if="vision && (result || familyPhotoId)" class="form" @submit.prevent="askAboutImage">
        <label>{{ result ? '想问这张照片什么？' : '想问家庭合照什么？' }}<input v-model="question" maxlength="300" required /></label>
        <button class="elder-secondary" :disabled="busy">{{ busy ? '正在看看照片…' : '发送图片问题' }}</button>
        <p v-if="observation" role="status">{{ observation.status === 'test_provider' ? '测试输出 · ' : observation.status === 'observed' ? 'AI 画面观察 · ' : '' }}{{ observation.answer }}</p>
      </form>
      <p v-if="!vision">图片问答暂不可用。您可以继续看看照片。</p>
      <RouterLink :to="{ name: 'elder-home' }" class="elder-text">回首页看家人确认的照片故事</RouterLink>
    </section>
    <section v-if="!embedded" class="elder-media-section">
      <h2>AI 视频陪伴</h2>
      <p>视频服务尚未开放。您可以继续用语音或文字聊天。</p>
      <RouterLink :to="{ name: 'elder-companion' }" class="elder-secondary">回到语音和文字聊天</RouterLink>
    </section>
  </component>
</template>

<style scoped>
.elder-media { padding-block: 32px; line-height: 1.65; }
.elder-media-embedded { padding-block: 0; }
.elder-media-section {
  display: grid;
  justify-items: start;
  gap: 14px;
  margin-top: 20px;
  padding: 24px;
  border: 1px solid var(--elder-glass-rim, var(--glass-border));
  border-radius: 24px;
  background: var(--elder-glass-strong, var(--surface-high));
  backdrop-filter: blur(22px);
  box-shadow: var(--elder-shadow-soft, var(--shadow-soft));
}
.elder-media-section h2 { font-size: 20px; font-weight: 720; letter-spacing: -.015em; }
.elder-media-section label { display: grid; max-width: 100%; gap: 6px; }
.elder-media-section :is(input, audio) { max-width: 100%; }
.elder-media-section img { width: min(100%, 560px); max-height: 460px; object-fit: contain; border-radius: 18px; border: 1px solid var(--elder-line, var(--line)); }
</style>
