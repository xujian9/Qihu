<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { errorMessage } from '../../api'
import { experience, type ImageTurn, type PhotoSpeech, type UploadedImageMeta } from '../../api/experience'
import PerceptionSummary from '../../components/common/PerceptionSummary.vue'
import { personal, type PersonalRecord } from '../../api/personalMemory'
import { onMemoryInvalidation } from '../../composables/memoryEvents'
import { useSpeech } from '../../composables/speech'
import { useStreamSpeech } from '../../composables/streamSpeech'
import { useStreamAsr } from '../../composables/streamAsr'
import { useCameraCapture } from '../../composables/cameraCapture'
import { photoInvalidationKey } from '../../domain/photoInvalidation'
import type { Account } from '../../types'
import { useSession } from '../../stores/session'

interface ImageChatTurn {
  id: number
  question: string
  response: ImageTurn
  viaVoice: boolean
}

const props = defineProps<{ embedded?: boolean; familyPhotoId?: string; conversationId?: string }>()
const session = useSession()

const source = ref('')
const result = ref<UploadedImageMeta>()
const uploadedImageId = ref('')
const uploadStatus = ref<'idle' | 'uploading' | 'ready' | 'error'>('idle')
const error = ref('')
const uploading = ref(false)
const asking = ref(false)
const busy = computed(() => uploading.value || asking.value)
const selectedImage = ref<File>()
const fileInput = ref<HTMLInputElement | null>(null)
const scrollContainer = ref<HTMLElement | null>(null)

// Captured camera photo awaiting explicit elder confirmation (NEVER auto-uploaded).
const pendingCaptureFile = ref<File>()
const pendingCaptureUrl = ref('')

const question = ref('')
const observation = ref<ImageTurn>()
const turns = ref<ImageChatTurn[]>([])
let nextTurnId = 1
let imageConversation: string | undefined
const vision = ref('')
const photoLanguage = ref<PhotoSpeech['language']>()
const voiceBusy = ref(false)
const photoSpeech = ref<PhotoSpeech>()
const readingTurnId = ref<number | null>(null)
const storyDraft = ref('')
const storyBusy = ref(false)
const storyNotice = ref('')
const storyCandidate = ref<PersonalRecord>()
const storyConfirmed = ref(false)
let voiceRound = 0
let voiceRequest: AbortController | undefined
let voiceEndpoint = ''

const allowed = ['image/jpeg', 'image/png', 'image/webp']
const maxBytes = 4 * 1024 * 1024

function formatBytes(bytes: number | undefined): string {
  if (!bytes || bytes <= 0) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

const uploadStatusLabel = computed(() => {
  if (uploadStatus.value === 'uploading') return '上传中…'
  if (uploadStatus.value === 'ready') return '已上传就绪'
  if (uploadStatus.value === 'error') return '处理失败'
  return ''
})

const canAsk = computed(() => Boolean(
  vision.value
  && (uploadedImageId.value || selectedImage.value || props.familyPhotoId)
  && !pendingCaptureFile.value,
))

const quickPrompts = ['你看看这张照片。', '这是什么颜色？', '你觉得这是什么东西？']

const photoAsr = useStreamAsr({
  partialTranscript() {},
  speechEnded() {},
  finalTranscript(round, original, dialect, token) {
    if (round !== voiceRound) return
    voiceBusy.value = false
    if (!token || !original.trim() || !photoLanguage.value) {
      error.value = '这次没有可核对的转写，请重新说一次或改用文字输入。'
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

const camera = useCameraCapture()
const cameraVideo = ref<HTMLVideoElement | null>(null)
watch(cameraVideo, (el) => { camera.attach(el) })

function stopPreview() {
  audioRequest?.abort()
  audioRequest = undefined
  previewing.value = false
  ordinaryPreview.value = false
  readingTurnId.value = null
  stopStream()
  stopSpeech()
  player.value?.pause()
  if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
  audioUrl.value = ''
}

function speakAnswer(turnId: number, text: string) {
  const account = session.account
  const clean = text.trim()
  if (!account?.elderId || !clean) return
  if (readingTurnId.value === turnId) {
    stopPreview()
    return
  }
  stopPreview()
  readingTurnId.value = turnId
  const events = {
    onStart() { readingTurnId.value = turnId },
    onEnd() { if (readingTurnId.value === turnId) readingTurnId.value = null },
    onError() { if (readingTurnId.value === turnId) readingTurnId.value = null },
  }
  const device = () => speak(clean, `image-turn-${turnId}`, '温和女声', events)
  if (localSpeech.value) void playStream(account, clean, events, {}, device)
  else device()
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

function clearPendingCapture() {
  if (pendingCaptureUrl.value) URL.revokeObjectURL(pendingCaptureUrl.value)
  pendingCaptureUrl.value = ''
  pendingCaptureFile.value = undefined
}

function clear() {
  const previousId = uploadedImageId.value
  const account = session.account
  if (previousId && account?.elderId) {
    void experience.deleteImage(account, previousId).catch(() => {})
  }
  camera.stop()
  clearPendingCapture()
  cancelPhotoVoice()
  stopPreview()
  invalidateObservation()
  active?.abort()
  active = undefined
  if (source.value) URL.revokeObjectURL(source.value)
  source.value = ''
  result.value = undefined
  uploadedImageId.value = ''
  uploadStatus.value = 'idle'
  selectedImage.value = undefined
  question.value = ''
  observation.value = undefined
  turns.value = []
  storyDraft.value = ''
  storyNotice.value = ''
  storyCandidate.value = undefined
  storyConfirmed.value = false
  imageConversation = undefined
  uploading.value = false
  asking.value = false
  error.value = ''
}

function invalidateObservation() {
  clearTimeout(authorizationCheck)
  authorizationRequest?.abort()
  authorizationRequest = undefined
  observation.value = undefined
  if (!selectedImage.value) { active?.abort(); active = undefined; uploading.value = false; asking.value = false }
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

async function scrollThreadToBottom() {
  await nextTick()
  if (scrollContainer.value) {
    scrollContainer.value.scrollTop = scrollContainer.value.scrollHeight
  }
}

async function inspectFile(file: File) {
  clear()
  const account = session.account
  if (!account?.elderId) return
  if (!allowed.includes(file.type)) {
    uploadStatus.value = 'error'
    error.value = `不支持的图片格式（${file.type || '未知格式'}），请选择 JPEG、PNG 或 WebP 照片。`
    return
  }
  if (file.size > maxBytes) {
    uploadStatus.value = 'error'
    error.value = `当前图片大小为 ${formatBytes(file.size)}，超过 4 MB 限制，请换一张较小的照片。`
    return
  }
  const request = new AbortController()
  active = request
  uploading.value = true
  uploadStatus.value = 'uploading'
  selectedImage.value = file
  source.value = URL.createObjectURL(file)
  error.value = ''
  try {
    const conversation = props.conversationId || imageConversation
    const inspected = await experience.image(account, file, request.signal, {
      keepSession: true,
      conversationId: conversation,
    })
    if (active === request) {
      result.value = inspected
      uploadedImageId.value = inspected.image_id || ''
      uploadStatus.value = 'ready'
      void scrollThreadToBottom()
    }
  } catch (reason) {
    if (active === request) {
      uploadStatus.value = 'error'
      error.value = errorMessage(reason)
      if (source.value) URL.revokeObjectURL(source.value)
      source.value = ''
      selectedImage.value = undefined
    }
  } finally {
    if (active === request) { active = undefined; uploading.value = false }
  }
}

function triggerReselect() {
  if (busy.value) return
  fileInput.value?.click()
}

async function selectImage(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  await inspectFile(file)
}

async function openCameraPreview() {
  if (busy.value) return
  error.value = ''
  clearPendingCapture()
  await camera.start()
}

async function captureCameraPhoto() {
  const file = await camera.capture()
  if (!file) return
  clearPendingCapture()
  // Show captured photo preview first; NEVER upload until elder explicitly confirms!
  pendingCaptureFile.value = file
  pendingCaptureUrl.value = URL.createObjectURL(file)
  void scrollThreadToBottom()
}

async function confirmCapturedPhoto() {
  const file = pendingCaptureFile.value
  if (!file || busy.value) return
  clearPendingCapture()
  await inspectFile(file)
}

async function retakeCameraPhoto() {
  clearPendingCapture()
  await camera.start()
}

function fillQuickPrompt(text: string) {
  if (busy.value || voiceBusy.value) return
  question.value = text
  void askAboutImage()
}

function turnBadgeLabel(res: ImageTurn): string {
  if (res.status === 'needs_clinician') return '安全规则优先提醒'
  if (res.status === 'llm_error' || res.status === 'unavailable' || res.error_reason) return '模型推理异常'
  if (res.vision_model && res.llm_model) return `${res.vision_model} + ${res.llm_model}`
  if (res.status === 'observed') return 'SmolVLM 画面观察'
  if (res.status === 'test_provider') return '测试模式输出'
  return '画面说明'
}

function isErrorTurn(res: ImageTurn): boolean {
  return res.status === 'llm_error' || res.status === 'unavailable' || Boolean(res.error_reason)
}

function timingLabel(res: ImageTurn): string {
  const parts: string[] = []
  if (typeof res.timing?.vision_ms === 'number') parts.push(`视觉 ${(res.timing.vision_ms / 1000).toFixed(1)}s`)
  if (typeof res.timing?.llm_ms === 'number') parts.push(`生成 ${(res.timing.llm_ms / 1000).toFixed(1)}s`)
  return parts.join(' · ')
}

async function askAboutImage() {
  const account = session.account
  const file = selectedImage.value
  const imgId = uploadedImageId.value
  const photoId = props.familyPhotoId
  const trimmed = question.value.trim()
  if (!account?.elderId || (!imgId && !file && !photoId) || !trimmed || busy.value || voiceBusy.value) return
  const spoken = photoSpeech.value
  const request = new AbortController()
  active = request
  asking.value = true
  error.value = ''
  try {
    const conversation = props.conversationId || imageConversation || await personal.open(account, request.signal)
    request.signal.throwIfAborted()
    imageConversation = conversation
    const answer = (imgId || file)
      ? await experience.imageQuestion(
          account,
          imgId ? { imageId: imgId } : { file },
          trimmed,
          request.signal,
          conversation,
          spoken,
        )
      : await experience.observePhoto(account, photoId!, trimmed, request.signal, conversation, spoken)
    if (active === request) {
      if (spoken) cancelPhotoVoice()
      if (answer.image_id) uploadedImageId.value = answer.image_id
      observation.value = answer
      const turnId = nextTurnId++
      turns.value.push({ id: turnId, question: trimmed, response: answer, viaVoice: Boolean(spoken) })
      if (answer.memory_suggestion) {
        storyDraft.value = storyDraft.value ? `${storyDraft.value} ${trimmed}` : trimmed
      }
      question.value = ''
      if (isErrorTurn(answer)) {
        error.value = answer.answer
      } else {
        speakAnswer(turnId, answer.answer)
      }
      if (!file && !imgId && photoId && 'photo_version' in answer && typeof answer.photo_version === 'string') {
        continueObservation(account, photoId, answer.photo_version)
      }
      void scrollThreadToBottom()
    }
  } catch (reason) {
    if (active === request) {
      error.value = errorMessage(reason)
    }
  } finally {
    if (active === request) { active = undefined; asking.value = false }
  }
}

async function proposeStoryMemory() {
  const account = session.account
  const imgId = uploadedImageId.value
  const text = storyDraft.value.trim()
  if (!account?.elderId || !imgId || !text || storyBusy.value) return
  storyBusy.value = true
  storyNotice.value = ''
  error.value = ''
  try {
    const res = await experience.proposePhotoMemory(account, imgId, { story: text, title: '照片回忆', category: '家庭故事' })
    storyCandidate.value = res.candidate as PersonalRecord
    storyConfirmed.value = false
    storyNotice.value = '已生成待确认回忆，需您点击「确认记住」后才会保存。'
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    storyBusy.value = false
  }
}

async function confirmStoryMemory() {
  const account = session.account
  const cand = storyCandidate.value
  if (!account?.elderId || !cand || storyBusy.value) return
  storyBusy.value = true
  storyNotice.value = ''
  error.value = ''
  try {
    await personal.confirm(account, cand.id)
    storyConfirmed.value = true
    storyNotice.value = '这段照片回忆已由您确认并保存，以后聊天可以一起回忆。'
  } catch (reason) {
    error.value = errorMessage(reason)
  } finally {
    storyBusy.value = false
  }
}

async function discardStoryMemory() {
  const account = session.account
  const cand = storyCandidate.value
  storyCandidate.value = undefined
  storyConfirmed.value = false
  storyNotice.value = '已取消保存这段照片回忆。'
  if (account?.elderId && cand) {
    await personal.remove(account, cand).catch(() => {})
  }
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
  <component
    :is="embedded ? 'div' : 'main'"
    :id="embedded ? undefined : 'main-content'"
    :class="embedded ? 'elder-media elder-media-embedded' : 'elder-shell elder-main elder-media'"
  >
    <div ref="scrollContainer" class="elder-media-scroll">
      <template v-if="!embedded">
        <RouterLink :to="{ name: 'elder-companion' }" class="elder-secondary">返回聊天</RouterLink>
        <h1 class="elder-title">图片与音色</h1>
        <p class="elder-media-subtitle">这里是栖护 AI 陪伴助手。</p>
      </template>

      <!-- Compact Voice Preview Section -->
      <section class="elder-media-section elder-media-voice-card">
        <div class="elder-media-card-head">
          <div>
            <h2>亲情音色试听</h2>
            <p class="elder-media-hint">试听的是 AI 合成语音。{{ voices.length ? '' : '目前没有可试听的授权音色。' }}</p>
          </div>
          <button type="button" class="elder-secondary elder-media-compact-btn" @click="ordinaryPreview ? stopPreview() : previewOrdinaryVoice()">
            {{ ordinaryPreview ? '停止普通朗读' : '试听普通朗读' }}
          </button>
        </div>
        <p v-if="audioError" role="alert" class="elder-media-alert">{{ audioError }}</p>
        <div v-if="voices.length" class="elder-media-inline-row">
          <label class="elder-media-inline-label">
            选择已授权的声音
            <select v-model="choice" @change="stopPreview">
              <option value="">请选择</option>
              <option v-for="voice in voices" :key="voice.id" :value="voice.id">{{ voice.speaker }}</option>
            </select>
          </label>
          <button type="button" class="elder-secondary elder-media-compact-btn" :disabled="!choice || previewing" @click="preview">准备试听</button>
          <button v-if="previewing" type="button" class="elder-secondary elder-media-compact-btn" @click="stopPreview">取消试听</button>
          <audio v-if="audioUrl" ref="player" controls :src="audioUrl" aria-label="已授权的 AI 合成试听" @ended="stopPreview" @error="previewOrdinaryVoice(true)" />
          <button v-if="audioUrl" type="button" class="elder-secondary elder-media-compact-btn" @click="stopPreview">停止试听</button>
        </div>
      </section>

      <!-- Photo Selection, Live Camera & Multi-Turn Vision Conversation -->
      <section class="elder-media-section">
        <div class="elder-media-card-head">
          <div>
            <h2>看看一张照片</h2>
            <p class="elder-media-hint">可连续提问画面内容、颜色或物品。照片仅用于本次对话，不自动加入相册或长期记忆。</p>
          </div>
          <RouterLink :to="{ name: 'elder-home' }" class="elder-text elder-media-story-link">家庭照片故事</RouterLink>
        </div>

        <!-- Source Picker Toolbar -->
        <div class="elder-media-picker-row">
          <label class="elder-secondary elder-media-picker-btn" :class="{ disabled: busy }">
            选择一张照片
            <input ref="fileInput" type="file" accept="image/jpeg,image/png,image/webp" aria-label="选择一张照片" :disabled="busy" @change="selectImage" />
          </label>
          <label class="elder-secondary elder-media-picker-btn" :class="{ disabled: busy }">
            用设备拍一张照
            <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" aria-label="用设备拍一张照" :disabled="busy" @change="selectImage" />
          </label>
          <button
            v-if="camera.state.value === 'idle'"
            type="button"
            class="elder-secondary elder-media-picker-btn"
            :disabled="busy"
            @click="openCameraPreview"
          >
            打开实时取景拍照
          </button>
        </div>

        <!-- Live Camera Preview -->
        <div v-if="camera.state.value !== 'idle'" class="elder-camera-box">
          <p role="status" class="elder-media-hint">摄像头仅用于当前取景拍照，不会自动录像，拍完或离开窗口后立即关闭。</p>
          <video ref="cameraVideo" class="elder-camera-video" autoplay playsinline muted aria-label="实时摄像头取景画面" />
          <div class="elder-camera-actions">
            <button type="button" class="elder-secondary" :disabled="camera.state.value !== 'live' || busy" @click="captureCameraPhoto">拍这一张</button>
            <button type="button" class="elder-text" @click="camera.stop">关闭摄像头</button>
          </div>
        </div>
        <p v-if="camera.error.value" role="alert" class="elder-media-alert">{{ camera.error.value }}</p>

        <!-- Captured Photo Pending Explicit Confirmation (NEVER auto-uploaded) -->
        <div v-if="pendingCaptureFile && pendingCaptureUrl" class="elder-media-preview-card pending">
          <img :src="pendingCaptureUrl" alt="刚拍摄的照片预览" class="elder-media-thumb" />
          <div class="elder-media-meta">
            <div class="elder-media-meta-top">
              <strong class="elder-media-filename">{{ pendingCaptureFile.name }}</strong>
              <span class="elder-media-badge warn">待确认上传</span>
            </div>
            <p class="elder-media-hint">{{ formatBytes(pendingCaptureFile.size) }} · 只有您点击确认后才会上传给栖护识别。</p>
            <div class="elder-media-meta-actions">
              <button type="button" class="elder-primary-btn" :disabled="busy" @click="confirmCapturedPhoto">确认使用这张照片</button>
              <button type="button" class="elder-secondary elder-media-compact-btn" :disabled="busy" @click="retakeCameraPhoto">重拍</button>
              <button type="button" class="elder-text" :disabled="busy" @click="clearPendingCapture">取消</button>
            </div>
          </div>
        </div>

        <!-- Selected / Uploaded Photo Preview Card -->
        <div v-if="source && selectedImage" class="elder-media-preview-card">
          <img :src="source" alt="您刚才选择的照片" class="elder-media-thumb" />
          <div class="elder-media-meta">
            <div class="elder-media-meta-top">
              <strong class="elder-media-filename">{{ result?.filename || selectedImage.name }}</strong>
              <span class="elder-media-badge" :class="uploadStatus">{{ uploadStatusLabel }}</span>
            </div>
            <p class="elder-media-hint">
              {{ formatBytes(result?.size_bytes || selectedImage.size) }}
              <template v-if="result"> · {{ result.format }} · {{ result.orientation }} · {{ result.width }} × {{ result.height }}</template>
            </p>
            <div class="elder-media-meta-actions">
              <button type="button" class="elder-secondary elder-media-compact-btn" :disabled="busy" @click="triggerReselect">重新选择</button>
              <button type="button" class="elder-text" :disabled="busy" @click="clear">取消照片</button>
            </div>
          </div>
        </div>

        <!-- Upload / Inference Status & Errors -->
        <div v-if="uploading" role="status" class="elder-media-status-banner">
          <span>正在校验并上传照片…</span>
          <button type="button" class="elder-text" @click="clear">取消</button>
        </div>
        <div v-if="asking" role="status" class="elder-media-status-banner">
          <span>正在通过 SmolVLM 观察照片，并由 Qwen3-4B 生成回答，请稍候…</span>
        </div>
        <p v-if="error" role="alert" class="elder-media-alert">{{ error }}</p>
        <p v-if="!vision" class="elder-media-hint">视觉识别服务暂未启用，您仍可先查看照片或返回文字聊天。</p>

        <!-- Multi-Turn Image Conversation History -->
        <div v-if="turns.length" class="elder-media-thread" aria-label="照片多轮对话记录">
          <article v-for="turn in turns" :key="turn.id" class="elder-media-turn">
            <div class="elder-media-bubble user">
              <span class="elder-media-speaker">您{{ turn.viaVoice ? '（语音）' : '' }}</span>
              <p>{{ turn.question }}</p>
            </div>
            <div class="elder-media-bubble assistant" :class="{ error: isErrorTurn(turn.response) }">
              <div class="elder-media-bubble-head">
                <span class="elder-media-speaker">栖护</span>
                <span class="elder-media-model-tag" :class="{ error: isErrorTurn(turn.response) }">
                  {{ turnBadgeLabel(turn.response) }}
                </span>
                <span v-if="timingLabel(turn.response)" class="elder-media-timing">{{ timingLabel(turn.response) }}</span>
                <button
                  v-if="!isErrorTurn(turn.response)"
                  type="button"
                  class="elder-media-speak-btn"
                  @click="speakAnswer(turn.id, turn.response.answer)"
                >
                  {{ readingTurnId === turn.id ? '停止朗读' : '朗读回答' }}
                </button>
              </div>
              <p class="elder-media-answer-text">{{ turn.response.answer }}</p>
              <p v-if="turn.response.memory_suggestion" class="elder-media-memory-note">
                温馨提示：这段回忆仅在本次对话中聊起，未经您确认不会自动保存为长期记忆。
              </p>
              <details v-if="turn.response.vision_observation" class="elder-media-trace">
                <summary>查看视觉模型原始观察与追踪信息</summary>
                <p>{{ turn.response.vision_observation }}</p>
                <p v-if="turn.response.request_id">请求 ID：<code>{{ turn.response.request_id }}</code></p>
              </details>
              <PerceptionSummary v-if="turn.response.context" :context="turn.response.context" />
            </div>
          </article>

          <!-- Photo Story -> Pending Memory Candidate -> Explicit Elder Confirmation -->
          <div v-if="uploadedImageId && (storyDraft || storyCandidate)" class="elder-media-story-box">
            <strong>把照片故事整理为待确认回忆（可选）</strong>
            <p class="elder-media-hint">原始照片不会自动写入长期记忆；只有您主动确认后的文字回忆才会保存。</p>
            <template v-if="!storyCandidate">
              <textarea v-model="storyDraft" rows="2" maxlength="300" class="elder-media-story-input" aria-label="照片回忆内容" placeholder="可以补充拍摄地点或想记住的故事…" />
              <div class="elder-media-meta-actions">
                <button type="button" class="elder-secondary elder-media-compact-btn" :disabled="storyBusy || !storyDraft.trim()" @click="proposeStoryMemory">
                  {{ storyBusy ? '正在整理…' : '整理为待确认回忆' }}
                </button>
              </div>
            </template>
            <template v-else>
              <p class="elder-media-story-preview">{{ storyCandidate.content }}</p>
              <div v-if="!storyConfirmed" class="elder-media-meta-actions">
                <button type="button" class="elder-primary-btn" :disabled="storyBusy" @click="confirmStoryMemory">确认记住</button>
                <button type="button" class="elder-text" :disabled="storyBusy" @click="discardStoryMemory">暂不保存</button>
              </div>
              <div v-else class="elder-media-meta-actions">
                <RouterLink :to="{ name: 'elder-home', query: { view: 'memory' } }" class="elder-secondary elder-media-compact-btn">去「我的记忆」查看或管理</RouterLink>
              </div>
            </template>
            <p v-if="storyNotice" role="status" class="elder-media-hint">{{ storyNotice }}</p>
          </div>
        </div>
      </section>

      <section v-if="!embedded" class="elder-media-section">
        <h2>AI 视频陪伴</h2>
        <p>视频服务尚未开放。您可以继续用语音或文字聊天。</p>
        <RouterLink :to="{ name: 'elder-companion' }" class="elder-secondary">回到语音和文字聊天</RouterLink>
      </section>
    </div>

    <!-- Sticky Bottom Composer: Always Visible & Reachable -->
    <footer class="elder-media-footer" aria-label="图片提问操作区">
      <div v-if="canAsk && turns.length === 0" class="elder-media-quick-row">
        <button
          v-for="prompt in quickPrompts"
          :key="prompt"
          type="button"
          class="elder-media-quick-chip"
          :disabled="busy || voiceBusy"
          @click="fillQuickPrompt(prompt)"
        >
          {{ prompt }}
        </button>
      </div>

      <div v-if="canAsk" class="elder-media-voice-row">
        <template v-if="photoLanguage && photoAsr.supported">
          <button
            v-if="!voiceBusy"
            type="button"
            class="elder-secondary elder-media-compact-btn"
            :disabled="busy"
            @click="startPhotoVoice"
          >
            语音问这张照片（{{ photoLanguage === 'zh-HK' ? '粤语' : '普通话' }}）
          </button>
          <template v-else>
            <small role="status">{{ photoAsr.capturing.value ? '正在听您说话…' : '正在连接或转写…' }}</small>
            <button type="button" class="elder-secondary elder-media-compact-btn" :disabled="!photoAsr.canStop.value" @click="photoAsr.stop">停止并转写</button>
            <button type="button" class="elder-text" @click="cancelPhotoVoice">取消语音</button>
          </template>
          <template v-if="photoSpeech">
            <span class="elder-media-hint">已转写，可修改后再发送</span>
            <button type="button" class="elder-text" :disabled="busy" @click="cancelPhotoVoice">放弃转写</button>
          </template>
        </template>
        <span v-else class="elder-media-hint">语音输入暂不可用时，可直接输入文字向照片提问。</span>
      </div>

      <form class="elder-media-composer" @submit.prevent="askAboutImage">
        <input
          v-model="question"
          class="elder-media-input"
          type="text"
          maxlength="300"
          :disabled="!canAsk || busy || voiceBusy"
          :aria-label="result ? '想问这张照片什么？' : '想问照片什么？'"
          :placeholder="canAsk ? (turns.length ? '继续追问这张照片，例如：这是什么颜色？' : '想问这张照片什么？例如：你看看这张照片') : '请先选择或拍摄并确认一张照片'"
        />
        <button
          type="submit"
          class="elder-primary-btn elder-media-send-btn"
          :disabled="!canAsk || !question.trim() || busy || voiceBusy"
        >
          {{ asking ? '正在回复…' : photoSpeech ? '确认转写并发送' : '发送图片问题' }}
        </button>
      </form>
    </footer>
  </component>
</template>

<style scoped>
.elder-media {
  display: flex;
  flex-direction: column;
  padding-block: 24px;
  line-height: 1.6;
}
.elder-media-embedded {
  height: 100%;
  min-height: 0;
  padding-block: 0;
}
.elder-media-scroll {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 2px 4px 12px 2px;
}
.elder-media-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px 18px;
  border: 1px solid var(--elder-glass-rim, var(--glass-border, rgba(160, 130, 100, 0.22)));
  border-radius: 20px;
  background: var(--elder-glass-strong, var(--surface-high, #fffdf9));
  box-shadow: var(--elder-shadow-soft, 0 6px 20px rgba(80, 56, 36, 0.06));
}
.elder-media-voice-card {
  padding: 12px 16px;
}
.elder-media-card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.elder-media-section h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  letter-spacing: -.015em;
}
.elder-media-hint {
  margin: 2px 0 0;
  font-size: 13.5px;
  color: var(--chat-muted, #6f6256);
}
.elder-media-story-link {
  font-size: 13.5px;
  white-space: nowrap;
}
.elder-media-inline-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.elder-media-inline-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
}
.elder-media-picker-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.elder-media-picker-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 40px;
  padding: 6px 14px;
  font-size: 14.5px;
  cursor: pointer;
}
.elder-media-picker-btn.disabled {
  opacity: 0.55;
  pointer-events: none;
}
.elder-media-picker-btn input[type="file"] {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  overflow: hidden;
  pointer-events: none;
}
.elder-media-compact-btn {
  min-height: 36px;
  padding: 4px 12px;
  font-size: 13.5px;
}
.elder-primary-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 42px;
  padding: 8px 18px;
  border-radius: 999px;
  border: 1px solid transparent;
  background: var(--chat-brand, #8c5a3c);
  color: #ffffff;
  font-size: 15px;
  font-weight: 650;
  cursor: pointer;
  transition: opacity 160ms ease, transform 160ms ease;
}
.elder-primary-btn:hover:not(:disabled) {
  opacity: 0.92;
  transform: translateY(-1px);
}
.elder-primary-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.elder-media-preview-card {
  display: flex;
  gap: 14px;
  align-items: flex-start;
  padding: 12px;
  border-radius: 16px;
  border: 1px solid var(--elder-line, rgba(160, 130, 100, 0.25));
  background: rgba(250, 245, 238, 0.65);
}
.elder-media-preview-card.pending {
  border-color: rgba(185, 118, 42, 0.5);
  background: rgba(255, 248, 235, 0.9);
}
.elder-media-thumb {
  width: 108px;
  height: 108px;
  object-fit: cover;
  border-radius: 12px;
  border: 1px solid var(--elder-line, rgba(160, 130, 100, 0.25));
  flex-shrink: 0;
}
.elder-media-meta {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.elder-media-meta-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.elder-media-filename {
  font-size: 14.5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 260px;
}
.elder-media-badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 650;
  background: rgba(140, 90, 60, 0.12);
  color: #6b4228;
}
.elder-media-badge.ready {
  background: rgba(45, 135, 86, 0.14);
  color: #1f6b43;
}
.elder-media-badge.uploading,
.elder-media-badge.warn {
  background: rgba(196, 127, 23, 0.16);
  color: #8a5407;
}
.elder-media-badge.error {
  background: rgba(198, 56, 56, 0.14);
  color: #a62626;
}
.elder-media-meta-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
}
.elder-media-status-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 14px;
  background: rgba(196, 127, 23, 0.1);
  color: #6b460d;
  font-size: 14px;
  font-weight: 550;
}
.elder-media-alert {
  margin: 0;
  padding: 10px 14px;
  border-radius: 14px;
  background: rgba(198, 56, 56, 0.1);
  border: 1px solid rgba(198, 56, 56, 0.28);
  color: #962222;
  font-size: 14px;
}
.elder-camera-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.elder-camera-video {
  width: 100%;
  max-height: 240px;
  border-radius: 14px;
  background: #141414;
  object-fit: cover;
  border: 1px solid var(--elder-line, rgba(160, 130, 100, 0.25));
}
.elder-camera-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.elder-media-thread {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-top: 6px;
  border-top: 1px solid var(--elder-line, rgba(160, 130, 100, 0.18));
}
.elder-media-turn {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.elder-media-bubble {
  padding: 10px 14px;
  border-radius: 16px;
  font-size: 15px;
}
.elder-media-bubble.user {
  align-self: flex-end;
  max-width: 86%;
  background: rgba(140, 90, 60, 0.12);
}
.elder-media-bubble.assistant {
  align-self: stretch;
  background: rgba(250, 245, 238, 0.9);
  border: 1px solid var(--elder-line, rgba(160, 130, 100, 0.22));
}
.elder-media-bubble.assistant.error {
  background: rgba(198, 56, 56, 0.08);
  border-color: rgba(198, 56, 56, 0.3);
}
.elder-media-bubble p {
  margin: 4px 0 0;
}
.elder-media-bubble-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.elder-media-speaker {
  font-size: 13px;
  font-weight: 700;
  color: var(--chat-brand, #7c4d32);
}
.elder-media-model-tag {
  font-size: 11.5px;
  padding: 1px 8px;
  border-radius: 999px;
  background: rgba(45, 135, 86, 0.12);
  color: #1f6b43;
}
.elder-media-model-tag.error {
  background: rgba(198, 56, 56, 0.14);
  color: #a62626;
}
.elder-media-timing {
  font-size: 12px;
  color: var(--chat-muted, #7a6d61);
}
.elder-media-speak-btn {
  margin-left: auto;
  padding: 3px 10px;
  border-radius: 999px;
  border: 1px solid var(--elder-line, rgba(160, 130, 100, 0.3));
  background: #ffffff;
  color: inherit;
  font-size: 12.5px;
  cursor: pointer;
}
.elder-media-answer-text {
  line-height: 1.7;
  white-space: pre-wrap;
}
.elder-media-memory-note {
  margin-top: 6px;
  padding: 6px 10px;
  border-radius: 10px;
  background: rgba(196, 127, 23, 0.1);
  color: #6b460d;
  font-size: 13px;
}
.elder-media-story-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  border-radius: 16px;
  border: 1px dashed rgba(140, 90, 60, 0.4);
  background: rgba(255, 249, 240, 0.9);
}
.elder-media-story-input {
  width: 100%;
  padding: 8px 12px;
  border-radius: 12px;
  border: 1px solid var(--elder-line, rgba(160, 130, 100, 0.35));
  font: inherit;
  font-size: 14.5px;
  background: #ffffff;
}
.elder-media-story-preview {
  margin: 0;
  padding: 8px 12px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.85);
  font-size: 14.5px;
}
.elder-media-trace {
  margin-top: 6px;
  font-size: 12.5px;
  color: var(--chat-muted, #6f6256);
}
.elder-media-trace summary {
  cursor: pointer;
}

/* Sticky Bottom Action Area */
.elder-media-footer {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 4px 4px;
  border-top: 1px solid var(--elder-line, rgba(160, 130, 100, 0.22));
  background: var(--elder-glass-strong, var(--surface-high, #fffdf9));
}
.elder-media-quick-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.elder-media-quick-chip {
  padding: 4px 11px;
  border-radius: 999px;
  border: 1px solid var(--elder-line, rgba(160, 130, 100, 0.3));
  background: rgba(250, 245, 238, 0.85);
  color: inherit;
  font-size: 13px;
  cursor: pointer;
}
.elder-media-quick-chip:hover:not(:disabled) {
  background: rgba(140, 90, 60, 0.14);
}
.elder-media-voice-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.elder-media-composer {
  display: flex;
  gap: 8px;
  align-items: center;
}
.elder-media-input {
  flex: 1 1 auto;
  min-width: 0;
  min-height: 44px;
  padding: 8px 14px;
  border-radius: 14px;
  border: 1px solid var(--elder-line, rgba(160, 130, 100, 0.35));
  background: #ffffff;
  color: inherit;
  font: inherit;
  font-size: 15px;
}
.elder-media-send-btn {
  flex: 0 0 auto;
  white-space: nowrap;
}

@media (max-width: 600px) {
  .elder-media-preview-card {
    flex-direction: column;
  }
  .elder-media-thumb {
    width: 100%;
    max-height: 180px;
  }
  .elder-media-composer {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
