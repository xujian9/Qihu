<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { errorMessage } from '../../api'
import { experience, type ImageTurn, type PhotoSpeech } from '../../api/experience'
import PerceptionSummary from '../../components/common/PerceptionSummary.vue'
import { personal } from '../../api/personalMemory'
import { onMemoryInvalidation } from '../../composables/memoryEvents'
import { useSpeech } from '../../composables/speech'
import { useStreamSpeech } from '../../composables/streamSpeech'
import { useStreamAsr } from '../../composables/streamAsr'
import { useCameraCapture } from '../../composables/cameraCapture'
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
const observation = ref<ImageTurn>()
let imageConversation: string | undefined
const vision = ref('')
const photoLanguage = ref<PhotoSpeech['language']>()
const voiceBusy = ref(false)
const photoSpeech = ref<PhotoSpeech>()
let voiceRound = 0
let voiceRequest: AbortController | undefined
let voiceEndpoint = ''
const photoAsr = useStreamAsr({
  partialTranscript() {},
  speechEnded() {},
  finalTranscript(round, original, dialect, token) {
    if (round !== voiceRound) return
    voiceBusy.value = false
    if (!token || !original.trim() || !photoLanguage.value) {
      error.value = '这次没有可核对的转写，请重新说一次或打字。'
      return
    }
    if (dialect?.safetyNotice) error.value = dialect.safetyNotice
    photoSpeech.value = { token, original, language: photoLanguage.value, confirmed: true }
    question.value = (dialect?.normalized || original).slice(0, 300)
  },
  error(round, message) {
    if (round !== voiceRound) return
    voiceBusy.value = false
    error.value = message
  },
}, () => voiceEndpoint)

function cancelPhotoVoice() {
  voiceRound++
  voiceRequest?.abort()
  voiceRequest = undefined
  photoAsr.cancel()
  voiceBusy.value = false
  if (photoSpeech.value) question.value = ''
  photoSpeech.value = undefined
}

async function startPhotoVoice() {
  const account = session.account
  const language = photoLanguage.value
  if (!account?.elderId || !language || voiceBusy.value || busy.value || !photoAsr.supported) return
  cancelPhotoVoice()
  const request = new AbortController()
  voiceRequest = request
  voiceBusy.value = true
  error.value = ''
  try {
    const conversation = props.conversationId || imageConversation || await personal.open(account, request.signal)
    request.signal.throwIfAborted()
    imageConversation = conversation
    const prefix = import.meta.env.VITE_API_BASE_URL || '/api/v1'
    const params = new URLSearchParams({ language, photo_conversation_id: conversation })
    voiceEndpoint = `${prefix}/elders/${encodeURIComponent(account.elderId)}/companion-media/asr-stream?${params}`
    photoAsr.start(voiceRound)
  } catch (reason) {
    if (!request.signal.aborted) {
      voiceBusy.value = false
      error.value = errorMessage(reason)
    }
  } finally {
    if (voiceRequest === request) voiceRequest = undefined
  }
}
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
const camera = useCameraCapture()
const cameraVideo = ref<HTMLVideoElement | null>(null)
watch(cameraVideo, (el) => { camera.attach(el) })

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
  camera.stop()
  cancelPhotoVoice()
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
  if (!selectedImage.value) { cancelPhotoVoice(); invalidateObservation() }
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
function hideObservation() {
  if (document.hidden) {
    camera.stop()
    cancelPhotoVoice()
    if (!selectedImage.value) invalidateObservation()
  }
}
async function inspectFile(file: File) {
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
async function selectImage(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  await inspectFile(file)
}
async function captureCameraPhoto() {
  const file = await camera.capture()
  if (file) await inspectFile(file)
}
async function askAboutImage() {
  const account = session.account
  const file = selectedImage.value
  const photoId = props.familyPhotoId
  if (!account?.elderId || (!file && !photoId) || !question.value.trim() || busy.value || voiceBusy.value) return
  const spoken = photoSpeech.value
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
      ? await experience.imageQuestion(account, file, question.value.trim(), request.signal, conversation, spoken)
      : await experience.observePhoto(account, photoId!, question.value.trim(), request.signal, conversation, spoken)
    if (active === request) {
      if (spoken) cancelPhotoVoice()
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
    const languages = data.asr_languages ?? []
    photoLanguage.value = session.data?.preferences.speechDialect === '粤语' && languages.includes('zh-HK')
      ? 'zh-HK' : languages.includes('zh-CN') ? 'zh-CN' : languages.includes('zh-HK') ? 'zh-HK' : undefined
  }).catch(() => {})
})
function hideOrInvalidate() {
  if (!selectedImage.value) { cancelPhotoVoice(); invalidateObservation() }
}
watch(() => props.familyPhotoId, hideOrInvalidate)
watch(() => props.conversationId, clear)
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
      <button v-if="camera.supported && camera.state.value === 'idle'" type="button" class="elder-secondary" :disabled="busy" @click="camera.start">打开实时取景拍照</button>
      <div v-if="camera.state.value !== 'idle'" class="elder-camera-box">
        <p role="status">摄像头仅用于当前取景拍照，不会自动录像，拍完或离开页面后立即关闭。</p>
        <video ref="cameraVideo" class="elder-camera-video" autoplay playsinline muted aria-label="实时摄像头取景画面" />
        <div class="elder-camera-actions">
          <button type="button" class="elder-secondary" :disabled="camera.state.value !== 'live' || busy" @click="captureCameraPhoto">拍这一张</button>
          <button type="button" class="elder-text" @click="camera.stop">关闭摄像头</button>
        </div>
      </div>
      <p v-if="camera.error.value" role="alert">{{ camera.error.value }}</p>
      <p>设备支持时会打开相机。只有您确认的照片会发送。</p>
      <p v-if="busy" role="status">正在检查照片… <button class="elder-secondary" @click="clear">取消</button></p>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-if="result">
        <img :src="source" alt="您刚才选择的照片" />
        <p>{{ result.format }} · {{ result.orientation }} · {{ result.width }} × {{ result.height }} 像素</p>
        <button class="elder-secondary" @click="clear">移除预览</button>
      </div>
      <form v-if="vision && (result || familyPhotoId)" class="form" @submit.prevent="askAboutImage">
        <template v-if="photoLanguage && photoAsr.supported">
          <button v-if="!voiceBusy" type="button" class="elder-secondary" :disabled="busy" @click="startPhotoVoice">
            语音问这张照片（{{ photoLanguage === 'zh-HK' ? '粤语' : '普通话' }}）
          </button>
          <template v-else>
            <small role="status">{{ photoAsr.capturing.value ? '正在听您说话…' : '正在连接或转写…' }}</small>
            <button type="button" class="elder-secondary" :disabled="!photoAsr.canStop.value" @click="photoAsr.stop">停止并转写</button>
            <button type="button" class="elder-secondary" @click="cancelPhotoVoice">取消语音</button>
          </template>
          <p v-if="photoSpeech">请核对下方的转写。确认发送前可以改字，也可以放弃这段转写。</p>
          <button v-if="photoSpeech" type="button" class="elder-text" :disabled="busy" @click="cancelPhotoVoice">放弃转写，改用打字</button>
        </template>
        <label>{{ result ? '想问这张照片什么？' : '想问家庭合照什么？' }}<input v-model="question" maxlength="300" required /></label>
        <button class="elder-secondary" :disabled="busy || voiceBusy">{{ busy ? '正在看看照片…' : photoSpeech ? '确认转写并发送' : '发送图片问题' }}</button>
        <p v-if="observation" role="status">{{ observation.status === 'test_provider' ? '测试输出 · ' : observation.status === 'observed' ? 'AI 画面观察 · ' : '' }}{{ observation.answer }}</p>
        <PerceptionSummary v-if="observation" :context="observation.context" />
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
.elder-camera-box { display: grid; gap: 10px; width: min(100%, 520px); }
.elder-camera-video { width: 100%; max-height: 360px; border-radius: 18px; background: #141414; object-fit: cover; border: 1px solid var(--elder-line, var(--line)); }
.elder-camera-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
</style>
