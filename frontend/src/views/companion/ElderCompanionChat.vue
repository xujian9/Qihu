<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElDialog } from 'element-plus'
import { ArrowDown, ArrowLeft, ArrowUp, BookHeart, BookOpen, CalendarDays, Camera, Check, ChevronDown, ImagePlus, Keyboard, MessageCircle, Mic, Moon, Music, Phone, ShieldAlert, Square, Sun, Video, Volume2, X } from 'lucide-vue-next'
import Brand from '../../components/common/Brand.vue'
import LiquidOrb from '../../components/common/LiquidOrb.vue'
import SafeChatMarkdown from '../../components/common/SafeChatMarkdown.vue'
import TextTurnEvidence from '../../components/common/TextTurnEvidence.vue'
import CompanionSettings from '../../components/common/CompanionSettings.vue'
import ElderMedia from './ElderMedia.vue'
import { api, errorMessage, mockMode } from '../../api'
import { localTest, personal, type PersonalRecord, type SpeechOrigin } from '../../api/personalMemory'
import { experience, moodLabels, type CompanionPreferences, type EmotionCue, type ImageTurn, type Mood, type UploadedImageMeta } from '../../api/experience'
import { familyAlbumApi, fetchAlbum } from '../../api/familyAlbum'
import type { FamilyPhoto } from '../../types/album'
import { createMessageId, useElderChat } from '../../stores/elderChat'
import { useSession } from '../../stores/session'
import { elderScaleLabels, useUi } from '../../stores/ui'
import { useSpeech } from '../../composables/speech'
import { useStreamSpeech } from '../../composables/streamSpeech'
import { usePhotoMemory } from '../../composables/photoMemory'
import { onMemoryInvalidation } from '../../composables/memoryEvents'
import { characterErrorRate } from '../../composables/voiceAccuracy'
import { prefetchManagedVideoSdk, useVideoCompanion } from '../../composables/useVideoCompanion'
import { useChatScroll } from '../../composables/useChatScroll'
import { supportsStreamAsr, useStreamAsr } from '../../composables/streamAsr'
import { useVoiceInput } from '../../composables/voiceInput'
import { mustEditTranscript, useRealtimeVoice } from '../../composables/realtimeVoice'
import { useCareToday } from '../../composables/careToday'
import { useCameraCapture } from '../../composables/cameraCapture'

const session = useSession()
const ui = useUi()
const route = useRoute()
const router = useRouter()
const { items: careItems } = useCareToday()
const dueCareCount = computed(() => careItems.value.filter(({ due }) => due).length)
const chat = useElderChat()
const page = ref<HTMLElement>()
const { log, nearBottom, hasNewMessage, trackScroll, scrollToLatest, onMessageAdded } = useChatScroll()
const editor = ref<HTMLTextAreaElement>()
const voicePanel = ref<HTMLElement>()
const input = ref('')
watch(() => route.query.prompt, (value) => {
  if (typeof value !== 'string' || !value.trim()) return
  input.value = value.trim().slice(0, 300)
  void router.replace({ name: 'elder-companion', query: { ...route.query, prompt: undefined } })
}, { immediate: true })
const pending = ref('')
const error = ref('')

// Inline photo & multi-turn image chat right inside the conversation stream
const photoInput = ref<HTMLInputElement | null>(null)
const attachedImageId = ref('')
const attachedImageUrl = ref('')
const attachedImageMeta = ref<UploadedImageMeta>()
const attachedImageSentOnce = ref(false)
const photoUploading = ref(false)
const inlineCamera = useCameraCapture()
const inlineCameraVideo = ref<HTMLVideoElement | null>(null)
watch(inlineCameraVideo, (el) => { inlineCamera.attach(el) })
const pendingCaptureFile = ref<File>()
const pendingCaptureUrl = ref('')
const storyDraft = ref('')
const storyBusy = ref(false)
const storyNotice = ref('')
const storyCandidate = ref<PersonalRecord>()
const storyConfirmed = ref(false)
const allowedPhotoTypes = ['image/jpeg', 'image/png', 'image/webp']
const maxPhotoBytes = 4 * 1024 * 1024

function formatPhotoBytes(bytes?: number) {
  if (!bytes || bytes <= 0) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function clearPendingCapture() {
  if (pendingCaptureUrl.value) URL.revokeObjectURL(pendingCaptureUrl.value)
  pendingCaptureUrl.value = ''
  pendingCaptureFile.value = undefined
}

function clearAttachedPhoto() {
  const prevId = attachedImageId.value
  const account = session.account
  if (prevId && account?.elderId) {
    void experience.deleteImage(account, prevId).catch(() => {})
  }
  inlineCamera.stop()
  clearPendingCapture()
  attachedImageId.value = ''
  attachedImageMeta.value = undefined
  attachedImageSentOnce.value = false
  photoUploading.value = false
  storyDraft.value = ''
  storyNotice.value = ''
  storyCandidate.value = undefined
  storyConfirmed.value = false
  // Note: keep any object URLs already rendered in chat.messages until restart/unmount.
  attachedImageUrl.value = ''
}

async function uploadInlinePhoto(file: File) {
  const account = session.account
  if (!account?.elderId || mockMode) return
  error.value = ''
  if (!allowedPhotoTypes.includes(file.type)) {
    error.value = `不支持的图片格式（${file.type || '未知格式'}），请选择 JPEG、PNG 或 WebP 照片。`
    return
  }
  if (file.size > maxPhotoBytes) {
    error.value = `当前图片大小为 ${formatPhotoBytes(file.size)}，超过 4 MB 限制，请换一张较小的照片。`
    return
  }
  clearAttachedPhoto()
  photoUploading.value = true
  const previewUrl = URL.createObjectURL(file)
  attachedImageUrl.value = previewUrl
  const controller = new AbortController()
  try {
    const inspected = await experience.image(account, file, controller.signal, {
      keepSession: true,
      conversationId: chat.conversation || undefined,
    })
    attachedImageId.value = inspected.image_id || ''
    attachedImageMeta.value = { ...inspected, filename: inspected.filename || file.name, size_bytes: inspected.size_bytes || file.size }
    attachedImageSentOnce.value = false
    void nextTick(() => editor.value?.focus({ preventScroll: true }))
  } catch (reason) {
    URL.revokeObjectURL(previewUrl)
    attachedImageUrl.value = ''
    error.value = errorMessage(reason)
  } finally {
    photoUploading.value = false
  }
}

async function onInlinePhotoSelected(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  target.value = ''
  if (!file) return
  await uploadInlinePhoto(file)
}

async function openInlineCamera() {
  if (pending.value || photoUploading.value) return
  error.value = ''
  clearPendingCapture()
  await inlineCamera.start()
}

async function captureInlinePhoto() {
  const file = await inlineCamera.capture()
  if (!file) return
  clearPendingCapture()
  pendingCaptureFile.value = file
  pendingCaptureUrl.value = URL.createObjectURL(file)
}

async function confirmInlineCapture() {
  const file = pendingCaptureFile.value
  if (!file || photoUploading.value) return
  clearPendingCapture()
  await uploadInlinePhoto(file)
}

async function proposeInlinePhotoMemory() {
  const account = session.account
  const imgId = attachedImageId.value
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

async function confirmInlinePhotoMemory() {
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

async function discardInlinePhotoMemory() {
  const account = session.account
  const cand = storyCandidate.value
  storyCandidate.value = undefined
  storyConfirmed.value = false
  storyNotice.value = '已取消保存这段照片回忆。'
  if (account?.elderId && cand) {
    await personal.remove(account, cand).catch(() => {})
  }
}
const remember = ref(false)
const modelConsent = ref(false)
const localFirst = ref(false)
const cloudAvailable = ref(false)
const cancelled = ref(false)
const voiceDraft = ref(false)
const voiceOriginal = ref<string>()
type VoiceOrigin = Pick<SpeechOrigin, 'language' | 'source'>
let draftVoiceOrigin: VoiceOrigin | undefined
let realtimeVoiceOrigin: VoiceOrigin | undefined
const dialectDraft = ref<string>()
const dialectDraftToEdit = ref<string>()
const preferences = ref<CompanionPreferences>()
const settingsOpen = ref(false)
const mediaOpen = ref(false)
const familyPhoto = ref<FamilyPhoto>()
const photoFailed = ref(false)
const { answer: photoStory, busy: photoStoryBusy, failed: photoStoryFailed, load: loadPhotoStory, clear: clearPhotoStory } = usePhotoMemory()
const sampleStory = ref('')

function readPhotoStory() {
  const account = session.account
  const photo = familyPhoto.value
  if (!account?.elderId || !photo || photoStoryBusy.value) return
  if (mockMode) { sampleStory.value = photo.story; return }
  const epoch = session.epoch
  void loadPhotoStory(account, photo.id, () => session.epoch === epoch && familyPhoto.value?.id === photo.id && !document.hidden)
}

const {
  video, videoConnecting, videoNote, videoCaption, videoReadyMs, managedAutoplay,
  videoPlayer, managedTarget, startVideo, finishVideo, videoReady, syncVideoCaption,
  resumeManagedVideo, interruptVideoOutput, hasActiveManagedCaption, applyTurnVideoDelivery,
} = useVideoCompanion({
  getAccount: () => session.account,
  getEpoch: () => session.epoch,
  onBeforeStart() {
    releaseVoice()
    clearPhotoStory()
  },
  onFallbackSpeak(account, text, key) {
    const fallback = () => speak(text, key, session.data?.preferences.voice ?? '温和女声')
    if (serverSpeech.value) {
      void streamingSpeech.play(account, text, {
        onStart() {}, onEnd() {}, onError(message) { speechError.value = message },
      }, speechOptions.value, fallback)
    } else {
      fallback()
    }
  },
})

function stopVideoReply() {
  if (activeRequest) stopRequest()
  if (realtimeState.value === 'THINKING') stopRealtime()
  stopSpeaking()
  void interruptVideoOutput()
}
const cue = ref<EmotionCue>()
const correction = ref<Mood>('calm')
const cueBusy = ref(false)
let cueTimer: ReturnType<typeof setTimeout> | undefined
const languageChoice = ref<'zh-CN' | 'zh-HK'>()
const proofLanguage = () => languageChoice.value || preferences.value?.language || 'zh-CN'
const speechOptions = computed(() => ({
  language: proofLanguage() === 'zh-HK' ? 'zh-CN' : proofLanguage(),
  slow: preferences.value?.pace === 'slow',
  voiceProfile: preferences.value?.voice_profile,
}))
const { reading, speechError, speak, stop: stopDeviceSpeech } = useSpeech()
const streamingSpeech = useStreamSpeech()
const serverSpeech = ref(false)
const asrLanguages = ref<string[]>([])
const serverAsr = computed(() => asrLanguages.value.includes(proofLanguage()) && supportsStreamAsr())
const videoAvailable = ref(false)
const streamReading = ref<string>()
function stopSpeaking() { streamReading.value = undefined; streamingSpeech.stop(); stopDeviceSpeech() }
const {
  supported: voiceSupported, state: voiceState, busy: voiceBusy, notice: voiceNotice,
  outcome: voiceOutcome, code: voiceCode, events: voiceEvents, permission: micPermission,
  checkPermission: checkMicPermission,
  start: startVoice, stop: stopVoice, cancel: cancelVoice,
} = useVoiceInput((text) => {
  draftVoiceOrigin = { language: proofLanguage(), source: 'browser' }
  voiceOriginal.value = text.slice(0, 300)
  const joined = [input.value.trim(), text].filter(Boolean).join(' ')
  input.value = joined.slice(0, 300)
  remember.value = false
  modelConsent.value = false
  voiceDraft.value = true
  if (joined.length > 300) cancelVoice('输入框最多可留 300 字，已截短，请核对。')
}, undefined, proofLanguage)
const voiceButton = computed(() => ({
  idle: '按键说话', requesting: '正在打开麦克风', recording: '停止并转写', processing: '正在转写',
})[voiceState.value])
const micPermissionLabel = { granted: '允许', denied: '拒绝', prompt: '尚待询问', unknown: '未读取或浏览器不提供' }
let activeRequest: AbortController | undefined
let cancelActiveTurn: (() => Promise<void>) | undefined
const realInput = ref(false)
const micReference = ref('')
let roundReference = ''
const voiceRounds = ref<{
  at: string; event: string; timing: Record<string, number>; error?: string; capture?: object
  asr?: { reference: string; recognized: string; cer: ReturnType<typeof characterErrorRate> }
}[]>([])
function exportVoiceRounds() {
  const url = URL.createObjectURL(new Blob([JSON.stringify(voiceRounds.value, null, 2)], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'qihu-voice-metrics.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
const {
  active: realtimeActive, state: realtimeState, capturing: realtimeCapturing,
  canStop: realtimeCanStop, playbackStarted: realtimePlaying,
  online: realtimeOnline,
  partial: realtimePartial, final: realtimeFinal, dialect: realtimeDialect, review: dialectReview, confirm: confirmDialect,
  error: realtimeError, errorCode: realtimeErrorCode, metrics: realtimeMetrics,
  start: startRealtime, stop: stopRealtime, stopListening, interrupt, networkLost, networkRestored,
} = useRealtimeVoice({
  request: askVoice,
  confirmAll: true,
  playbackStartTimeoutMs: 25_000,
  play: ({ text, key }, events) => {
    const account = session.account
    const reveal = () => flushPendingReveal()
    const syncedEvents = {
      onStart() { reveal(); events.onStart() },
      onEnd() { reveal(); events.onEnd() },
      onError(...args: Parameters<typeof events.onError>) { reveal(); events.onError(...args) },
    }
    const fallback = () => { reveal(); speak(text, key, session.data?.preferences.voice ?? '温和女声', events, speechOptions.value) }
    if (account && serverSpeech.value) void streamingSpeech.play(account, text, syncedEvents, speechOptions.value, fallback)
    else fallback()
  },
  language: proofLanguage,
  stopPlayback: stopSpeaking,
  keepDraft(text, original, requiresEdit) {
    draftVoiceOrigin = realtimeVoiceOrigin
    voiceOriginal.value = (original || text).slice(0, 300)
    if (original && realtimeVoiceOrigin?.language === 'zh-HK') {
      input.value = text
      dialectDraft.value = original
      dialectDraftToEdit.value = requiresEdit ? text.trim() : undefined
      voiceDraft.value = true
      remember.value = modelConsent.value = false
      return
    }
    const draft = input.value.trim()
    const recovered = draft && draft !== text ? `${draft}\n${text}` : text
    if (recovered.length > 300 && draft !== text) {
      deferredVoiceDraft.value ||= text
    } else input.value = recovered
    voiceDraft.value = true
    remember.value = modelConsent.value = false
  },
  errorMessage: (reason) => errorMessage(reason),
  report(event, values, code, transcript, capture) {
    if (!localTest) return
    const asr = roundReference && (transcript !== undefined || code === 'empty-transcript') ? {
      reference: roundReference, recognized: transcript ?? '', cer: characterErrorRate(roundReference, transcript ?? ''),
    } : undefined
    voiceRounds.value = [...voiceRounds.value.slice(-99), {
      at: new Date().toISOString(), event, timing: values, error: code, asr, capture,
    }]
  },
}, (events) => {
  const browser = useVoiceInput(() => {}, events, proofLanguage)
  const server = useStreamAsr(events, () =>
    (import.meta.env.VITE_API_BASE_URL || '/api/v1') + '/elders/' + session.account?.elderId
    + '/companion-media/asr-stream?language=' + proofLanguage(),
  )
  const selected = () => proofLanguage() === 'zh-HK' || (serverAsr.value && server.supported) ? server : browser
  let activeProvider: ReturnType<typeof selected> | undefined
  watch(server.receivingAudio, (value) => { realInput.value = value })
  return {
    get supported() { return selected().supported },
    capturing: computed(() => browser.capturing.value || server.capturing.value),
    canStop: computed(() => browser.canStop.value || server.canStop.value),
    start(round) {
      activeProvider = selected()
      realtimeVoiceOrigin = { language: proofLanguage(), source: activeProvider === server ? 'server' : 'browser' }
      activeProvider.start(round)
    },
    stop() { activeProvider?.stop() },
    cancel() { activeProvider?.cancel(); activeProvider = undefined },
  }
})
const realtimeSupported = computed(() => proofLanguage() === 'zh-HK' ? serverAsr.value : voiceSupported || serverAsr.value)
const conversationReady = computed(() => realtimeOnline.value && (mockMode || session.memoryOnline))
const deferredVoiceDraft = ref('')
function useRecoveredDraft() {
  input.value = deferredVoiceDraft.value
  deferredVoiceDraft.value = ''
  void nextTick(() => editor.value?.focus({ preventScroll: true }))
}
const liveStatus = computed(() => ({
  IDLE: '麦克风已关闭。您可以开始下一轮。',
  LISTENING: realtimeCapturing.value ? '正在收音，请说话。' : '正在打开麦克风。如有提示，请选择允许。',
  TRANSCRIBING: '正在整理您说的话。',
  CONFIRMING: '请核对这句话，可以改好再发送。',
  THINKING: '正在准备回复，麦克风已关闭。',
  SPEAKING: realtimePlaying.value ? '正在朗读回复，麦克风已关闭。' : '正在准备朗读，麦克风已关闭。',
  INTERRUPTED: '已停止朗读。您可以接着说。',
  ERROR: realtimeError.value,
})[realtimeState.value])
const latencyRows = computed(() => [
  ['说完到转写', realtimeMetrics.value.speechEndToFinalMs],
  ['转写到回复', realtimeMetrics.value.finalToReplyMs],
  ['回复到朗读开始', realtimeMetrics.value.replyToPlaybackStartMs],
  ['整轮', realtimeMetrics.value.roundMs],
  ['打断到发出取消指令', realtimeMetrics.value.interruptToCancelCommandMs],
  ['视频到播放开始', videoReadyMs.value],
].filter(([, value]) => value !== undefined))

const home = { name: 'elder-home' }
const memoryPage = { ...home, query: { view: 'memory' } }
const familyPage = { ...home, query: { view: 'family' } }
const todayPage = { ...home, query: { view: 'today' } }
const prompts = [
  { label: '我以前喜欢什么？', text: '我以前喜欢什么？', icon: BookHeart },
  { label: '和我聊聊天', text: '和我聊聊天。', icon: MessageCircle },
  { label: '今天星期几，几点了？', text: '今天星期几，现在几点了？', icon: BookOpen },
]
const launchable = computed(() => Boolean(session.account?.elderId))
const status = computed(() => {
  if (session.error || error.value) return '连接需要检查'
  if (mockMode) return '本机演示'
  if (localFirst.value) return '本地陪伴'
  return '可以聊天，也可以查找照护资料'
})

watch(() => [session.account, session.epoch] as const, async ([account, epoch], old, onCleanup) => {
  let current = true
  onCleanup(() => { current = false })
  if (old && epoch !== old[1]) {
    voiceRounds.value = []
    micReference.value = roundReference = ''
    finishVideo()
    mediaOpen.value = false
    activeRequest?.abort()
    stopRealtime()
    cancelVoice()
    stopSpeaking()
    speechError.value = ''
    input.value = ''
    deferredVoiceDraft.value = ''
    voiceDraft.value = false
    voiceOriginal.value = undefined
    dialectDraft.value = undefined
    remember.value = false
    modelConsent.value = false
    languageChoice.value = undefined
    displayCue()
    preferences.value = undefined
  }
  if (account) chat.bind(account, epoch)
  clearPhotoStory()
  sampleStory.value = ''
  familyPhoto.value = undefined
  photoFailed.value = false
  if (account?.elderId) {
    if (mockMode) familyPhoto.value = familyAlbumApi.homepage(account)
    else void fetchAlbum(account).then((album) => {
      if (current) familyPhoto.value = album.photos.find((item) => item.id === album.homepageId)
    }).catch(() => { if (current) photoFailed.value = true })
  }
  localFirst.value = cloudAvailable.value = false
  serverSpeech.value = false
  asrLanguages.value = []
  videoAvailable.value = false
  if (!mockMode && account?.elderId) {
    void experience.media(account).then((data) => {
      if (current) {
        serverSpeech.value = data.speech === 'local_stream'
        asrLanguages.value = data.asr === 'configured' ? data.asr_languages ?? [] : []
        videoAvailable.value = data.video === 'live'
        if (videoAvailable.value) prefetchManagedVideoSdk()
      }
    }).catch(() => {})
    void experience.preferences(account).then((result) => { if (current) preferences.value = result.preferences }).catch(() => {})
    try {
      const state = await personal.modelStatus(account)
      if (current) {
        localFirst.value = Boolean(state.local_default)
        cloudAvailable.value = state.cloud_available ?? state.enabled
      }
    } catch { /* evidence remains available without checking model status */ }
  }
}, { immediate: true })

function displayCue(value?: EmotionCue) {
  clearTimeout(cueTimer)
  cue.value = value
  if (value) cueTimer = setTimeout(() => { cue.value = undefined }, Math.max(0, 900_000 - (Date.now() - value.observed_at * 1000)))
}
async function closeSettings() {
  const account = session.account
  const epoch = session.epoch
  settingsOpen.value = false
  if (!account?.elderId) return
  try {
    const result = await experience.preferences(account)
    if (epoch === session.epoch) {
      preferences.value = result.preferences
      if (!result.emotion_enabled) displayCue()
    }
  } catch (reason) { if (epoch === session.epoch) error.value = errorMessage(reason) }
}

async function updateCue(remove: boolean) {
  const account = session.account
  const id = chat.conversation
  const epoch = session.epoch
  if (!account?.elderId || !id || cueBusy.value || pending.value || realtimeActive.value) return
  cueBusy.value = true
  try {
    if (remove) await experience.forget(account, id)
    const result = remove ? undefined : await experience.correct(account, id, correction.value)
    if (epoch === session.epoch && id === chat.conversation) displayCue(result)
  } catch (reason) { if (epoch === session.epoch) error.value = errorMessage(reason) }
  finally { cueBusy.value = false }
}

function stopRequest() {
  const request = activeRequest
  if (!request || cancelled.value) return
  cancelled.value = true
  if (cancelActiveTurn) void cancelActiveTurn().catch(() => request.abort())
  else request.abort()
}

function toggleVoice() {
  if (voiceState.value === 'recording') stopVoice()
  else if (!voiceBusy.value) {
    stopSpeaking()
    startVoice()
  }
}

function refreshVoiceDiagnostics(event: Event) {
  if ((event.currentTarget as HTMLDetailsElement).open) void checkMicPermission()
}

function speakReply(event: MouseEvent, key: string) {
  if (realtimeActive.value) return
  if (reading.value === key || streamReading.value === key) {
    stopSpeaking()
    return
  }
  if (voiceBusy.value) return
  if (hasActiveManagedCaption()) return
  const button = event.currentTarget as HTMLButtonElement
  const reply = button.closest('.companion-bubble')?.querySelector<HTMLElement>('.chat-markdown')?.innerText.trim()
  if (!reply) return
  stopSpeaking()
  const account = session.account
  const fallback = () => {
    streamReading.value = undefined
    speak(reply, key, session.data?.preferences.voice ?? '温和女声', undefined, speechOptions.value)
  }
  if (!account || !serverSpeech.value) return fallback()
  streamReading.value = key
  void streamingSpeech.play(account, reply, {
    onStart() {},
    onEnd() { streamReading.value = undefined },
    onError(message) { streamReading.value = undefined; speechError.value = message },
  }, speechOptions.value, fallback)
}

function stopVoiceWhenHidden() {
  if (document.hidden) { releaseVoice(); clearPhotoStory() }
}

function releaseVoice(preserveDraft = false) {
  if (realtimeActive.value) stopRealtime(preserveDraft)
  if (voiceBusy.value) cancelVoice('已离开聊天页面，本次录音已取消。')
  stopSpeaking()
}

onMemoryInvalidation(() => {
  activeRequest?.abort()
  releaseVoice(true)
})

function releaseCompanion() {
  releaseVoice()
  if (video.value || videoConnecting.value) finishVideo()
}

function onOffline() {
  if (video.value || videoConnecting.value) finishVideo('连接中断。您可以继续打字。')
  networkLost()
  if (voiceBusy.value) cancelVoice('网络已断开，录音已取消。您可以先打字。')
}

function syncViewport() {
  const viewport = window.visualViewport
  if (!page.value || !viewport) return
  // Safari can resize the visual viewport without resizing the layout viewport.
  if (viewport.scale === 1) {
    page.value.style.setProperty('--chat-height', Math.floor(viewport.height) + 'px')
    page.value.style.setProperty('--chat-offset', Math.round(viewport.offsetTop) + 'px')
  } else {
    page.value.style.removeProperty('--chat-height')
    page.value.style.removeProperty('--chat-offset')
  }
}

onMounted(() => {
  syncViewport()
  window.visualViewport?.addEventListener('resize', syncViewport)
  window.visualViewport?.addEventListener('scroll', syncViewport)
  document.addEventListener('visibilitychange', stopVoiceWhenHidden)
  window.addEventListener('offline', onOffline)
  window.addEventListener('online', networkRestored)
  window.addEventListener('pagehide', releaseCompanion)
})
onUnmounted(() => {
  finishVideo()
  clearPhotoStory()
  clearAttachedPhoto()
  clearTimeout(cueTimer)
  activeRequest?.abort()
  window.visualViewport?.removeEventListener('resize', syncViewport)
  window.visualViewport?.removeEventListener('scroll', syncViewport)
  document.removeEventListener('visibilitychange', stopVoiceWhenHidden)
  window.removeEventListener('offline', onOffline)
  window.removeEventListener('online', networkRestored)
  window.removeEventListener('pagehide', releaseCompanion)
})

function fillPrompt(text: string) {
  if (voiceBusy.value || realtimeActive.value) return
  cancelVoice()
  voiceDraft.value = false
  dialectDraft.value = undefined
  input.value = text
  voiceOriginal.value = undefined
  editor.value?.focus({ preventScroll: true })
}

watch(input, async () => {
  await nextTick()
  const field = editor.value
  if (!field) return
  field.style.height = 'auto'
  field.style.height = Math.min(field.scrollHeight, 144) + 'px'
})

function onEnter(event: KeyboardEvent) {
  if (event.shiftKey || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  if (!voiceDraft.value) void send()
}

function restart() {
  displayCue()
  stopRealtime()
  cancelVoice()
  stopSpeaking()
  clearAttachedPhoto()
  speechError.value = ''
  voiceDraft.value = false
  dialectDraft.value = undefined
  chat.setConversation('')
  chat.messages = []
  chat.restored = false
  error.value = ''
  input.value = ''
  remember.value = false
  modelConsent.value = false
  void scrollToLatest()
  void nextTick(() => editor.value?.focus({ preventScroll: true }))
}

let pendingReveal: (() => void) | undefined
function flushPendingReveal() {
  const fn = pendingReveal
  pendingReveal = undefined
  fn?.()
}

async function ask(question: string, signal: AbortSignal, saveMemory: boolean, allowModel: boolean,
  original?: string, origin?: VoiceOrigin, onCancel?: (cancel: () => Promise<void>) => void,
  cancelOnAbort = false, syncWithSpeech = false, deferReveal = false) {
  const account = session.account
  const epoch = session.epoch
  if (!account?.elderId) throw new Error('请先登录并绑定老人档案。')
  const check = () => {
    signal.throwIfAborted()
    if (epoch !== session.epoch) throw new DOMException('账号已切换', 'AbortError')
  }
  const id = chat.conversation || await personal.open(account, signal)
  check()
  if (!chat.conversation) chat.setConversation(id)
  const previous = chat.messages.at(-1)
  const previousStatus = previous?.turn?.status
  const dialectOriginal = origin?.language === 'zh-HK' ? original : undefined
  const speech: SpeechOrigin | undefined = origin ? {
    ...origin, original: original || question, confirmed: true,
  } : undefined
  const videoId = saveMemory || origin?.language === 'zh-HK' ||
    videoReadyMs.value === undefined ? undefined : video.value?.id
  const turnId = onCancel || cancelOnAbort ? crypto.randomUUID().replaceAll('-', '') : undefined
  const cancel = turnId ? () => personal.cancelTurn(account, id, turnId) : undefined
  if (cancel) onCancel?.(cancel)
  // Retain the transport until the server releases the turn lease.
  const transport = cancelOnAbort ? new AbortController() : undefined
  const abort = () => { void cancel?.().catch(() => transport?.abort()) }
  if (transport) signal.addEventListener('abort', abort, { once: true })
  const result = await personal.turn(account, id, question, saveMemory, allowModel,
    previousStatus && ['candidate_pending', 'no_candidate', 'private_content'].includes(previousStatus)
      ? '' : previous?.question, 'companion', transport?.signal ?? signal, videoId, dialectOriginal, speech, turnId)
    .finally(() => signal.removeEventListener('abort', abort))
  check()
  if (!session.memoryOnline && (result.private_context || result.evidence.some(({ kind }) => kind === 'personal'))) {
    throw new Error('记忆访问需要重新核验，请稍后再试。')
  }
  const messageId = createMessageId()
  const key = 'reply-' + messageId
  applyTurnVideoDelivery(videoId, result, key)
  if (result.emotion_cue) displayCue(result.emotion_cue)
  const redacted = result.status === 'private_content'
  const appendMessage = () => {
    chat.append({
      id: messageId,
      question: redacted ? '这条消息包含敏感内容。' : question,
      dialectOriginal: redacted ? undefined : dialectOriginal,
      answer: result.answer,
      turn: result,
    })
    onMessageAdded()
  }
  const deliveredInVideo = Boolean(videoId && result.video_delivery === 'live')
  const urgentOrPrivate = redacted || result.status === 'needs_clinician' || deliveredInVideo || !result.answer.trim()
  if (deferReveal && !urgentOrPrivate) {
    pendingReveal = appendMessage
  } else if (syncWithSpeech && serverSpeech.value && preferences.value?.auto_read !== false && !urgentOrPrivate) {
    await new Promise<void>((resolve) => {
      let revealed = false
      const reveal = () => {
        if (revealed) return
        revealed = true
        appendMessage()
        resolve()
      }
      const guard = setTimeout(reveal, 15000)
      const revealClean = () => { clearTimeout(guard); reveal() }
      signal.addEventListener('abort', revealClean, { once: true })
      const fallback = () => {
        revealClean()
        speak(result.answer, key, session.data?.preferences.voice ?? '温和女声', undefined, speechOptions.value)
      }
      void streamingSpeech.play(account, result.answer, {
        onStart() { revealClean(); reading.value = key },
        onEnd() { if (reading.value === key) reading.value = '' },
        onError(message) { revealClean(); speechError.value = message; if (reading.value === key) reading.value = '' },
      }, speechOptions.value, fallback)
    })
  } else {
    appendMessage()
  }
  // The provider may already have queued audio even if the player closed before this response arrived.
  return { key, text: result.answer, deliveredInVideo }
}

async function askVoice(question: string, signal: AbortSignal, original?: string) {
  pending.value = question
  if (nearBottom.value) void scrollToLatest()
  try {
    const account = session.account
    if (account && attachedImageId.value && !mockMode) {
      const conversation = chat.conversation || await personal.open(account, signal)
      signal.throwIfAborted()
      chat.setConversation(conversation)
      const imgResult = await experience.imageQuestion(
        account,
        { imageId: attachedImageId.value },
        question,
        signal,
        conversation,
      )
      signal.throwIfAborted()
      if (imgResult.image_id) attachedImageId.value = imgResult.image_id
      const showThumb = !attachedImageSentOnce.value && Boolean(attachedImageUrl.value)
      const thumbUrl = showThumb ? attachedImageUrl.value : undefined
      const thumbName = showThumb ? attachedImageMeta.value?.filename : undefined
      attachedImageSentOnce.value = true
      if (imgResult.memory_suggestion) {
        storyDraft.value = storyDraft.value ? `${storyDraft.value} ${question}` : question
      }
      const messageId = createMessageId()
      const key = 'reply-' + messageId
      const appendImg = () => {
        chat.append({
          id: messageId,
          question,
          dialectOriginal: original,
          answer: imgResult.answer,
          imageTurn: imgResult,
          imageUrl: thumbUrl,
          imageName: thumbName,
        })
        onMessageAdded()
      }
      if (imgResult.status === 'needs_clinician' || !imgResult.answer.trim()) {
        appendImg()
      } else {
        pendingReveal = appendImg
      }
      return { key, text: imgResult.answer.trim(), deliveredInVideo: false }
    }
    const { key, text, deliveredInVideo } = await ask(question, signal, false, false, original, realtimeVoiceOrigin,
      undefined, true, false, true)
    signal.throwIfAborted()
    return { key, text: text.trim(), deliveredInVideo }
  } catch (err) {
    flushPendingReveal()
    throw err
  } finally { pending.value = '' }
}

function beginVoiceSession() {
  if (mockMode || !conversationReady.value || pending.value || voiceBusy.value || !launchable.value || !realtimeSupported.value) return
  const opening = !realtimeActive.value
  remember.value = modelConsent.value = false
  error.value = ''
  cancelled.value = false
  speechError.value = ''
  if (video.value) void interruptVideoOutput()
  if (realtimeState.value === 'SPEAKING') interrupt()
  roundReference = localTest ? micReference.value.trim() : ''
  startRealtime()
  if (opening) void nextTick(() => voicePanel.value?.focus())
}

function returnToTyping(preservePending = false) {
  stopRealtime(preservePending)
  void nextTick(() => editor.value?.focus({ preventScroll: true }))
}

function correctTranscript() {
  const text = realtimeFinal.value
  if (!text) return
  returnToTyping()
  input.value = text
  voiceOriginal.value = text
  draftVoiceOrigin = realtimeVoiceOrigin
  voiceDraft.value = true
  remember.value = modelConsent.value = false
}

async function send() {
  const account = session.account
  const rawInput = input.value.trim()
  const hasPhoto = Boolean(attachedImageId.value && !mockMode)
  const question = rawInput || (hasPhoto ? '你看看这张照片。' : '')
  if (pending.value || photoUploading.value || voiceBusy.value || realtimeActive.value || !conversationReady.value || !launchable.value || !question || !account) return
  if (dialectDraft.value && question === dialectDraftToEdit.value) return
  const request = new AbortController()
  const epoch = session.epoch
  activeRequest = request
  error.value = ''
  cancelled.value = false
  pending.value = question
  if (nearBottom.value) void scrollToLatest()
  try {
    if (mockMode) {
      const { conversation, workspace } = await api.chat(question, account)
      if (request.signal.aborted || epoch !== session.epoch) return
      session.data = workspace
      chat.append({ question, answer: conversation.answer, topic: conversation.topic })
    } else if (hasPhoto) {
      if (hasActiveManagedCaption()) await interruptVideoOutput()
      const conversation = chat.conversation || await personal.open(account, request.signal)
      request.signal.throwIfAborted()
      chat.setConversation(conversation)
      const imgResult: ImageTurn = await experience.imageQuestion(
        account,
        { imageId: attachedImageId.value },
        question,
        request.signal,
        conversation,
      )
      if (request.signal.aborted || epoch !== session.epoch) return
      if (imgResult.image_id) attachedImageId.value = imgResult.image_id
      const showThumb = !attachedImageSentOnce.value && Boolean(attachedImageUrl.value)
      const thumbUrl = showThumb ? attachedImageUrl.value : undefined
      const thumbName = showThumb ? attachedImageMeta.value?.filename : undefined
      attachedImageSentOnce.value = true
      if (imgResult.memory_suggestion) {
        storyDraft.value = storyDraft.value ? `${storyDraft.value} ${question}` : question
      }
      const messageId = createMessageId()
      const key = 'reply-' + messageId
      const appendImgMessage = () => {
        chat.append({
          id: messageId,
          question,
          answer: imgResult.answer,
          imageTurn: imgResult,
          imageUrl: thumbUrl,
          imageName: thumbName,
        })
        onMessageAdded()
      }
      const isErr = imgResult.status === 'llm_error' || imgResult.status === 'unavailable' || Boolean(imgResult.error_reason)
      const shouldSpeak = serverSpeech.value && preferences.value?.auto_read !== false && !isErr && imgResult.status !== 'needs_clinician' && Boolean(imgResult.answer.trim())
      if (shouldSpeak) {
        await new Promise<void>((resolve) => {
          let revealed = false
          const reveal = () => {
            if (revealed) return
            revealed = true
            appendImgMessage()
            resolve()
          }
          const guard = setTimeout(reveal, 15000)
          const revealClean = () => { clearTimeout(guard); reveal() }
          request.signal.addEventListener('abort', revealClean, { once: true })
          const fallback = () => {
            revealClean()
            speak(imgResult.answer, key, session.data?.preferences.voice ?? '温和女声', undefined, speechOptions.value)
          }
          void streamingSpeech.play(account, imgResult.answer, {
            onStart() { revealClean(); reading.value = key },
            onEnd() { if (reading.value === key) reading.value = '' },
            onError(message) { revealClean(); speechError.value = message; if (reading.value === key) reading.value = '' },
          }, speechOptions.value, fallback)
        })
      } else {
        appendImgMessage()
      }
    } else {
      if (hasActiveManagedCaption()) await interruptVideoOutput()
      await ask(question, request.signal, !voiceDraft.value && remember.value,
        !voiceDraft.value && cloudAvailable.value && !remember.value && modelConsent.value,
        voiceDraft.value ? dialectDraft.value || voiceOriginal.value : undefined,
        voiceDraft.value ? draftVoiceOrigin ?? { language: proofLanguage(), source: 'unspecified' } : undefined,
        remember.value ? undefined : (cancel) => { cancelActiveTurn = cancel },
        false, !remember.value)
    }
    input.value = ''
    dialectDraft.value = undefined
    voiceDraft.value = false
    voiceOriginal.value = undefined
    cancelVoice()
    remember.value = false
    if (mockMode) onMessageAdded()
  } catch (reason) {
    if (!request.signal.aborted && !cancelled.value && epoch === session.epoch) error.value = errorMessage(reason)
  } finally {
    pending.value = ''
    activeRequest = undefined
    cancelActiveTurn = undefined
  }
}
</script>

<template>
  <section ref="page" class="elder-app companion-page" aria-labelledby="companion-title">
    <header class="companion-top">
      <div class="companion-width companion-top-inner">
        <RouterLink :to="home" class="companion-back" aria-label="返回首页">
          <Brand compact />
          <span><ArrowLeft :size="17" aria-hidden="true" /> 返回首页</span>
        </RouterLink>
        <div class="companion-identity">
          <div>
            <h1 id="companion-title">栖护 AI 陪伴助手</h1>
            <p role="status"><span class="companion-dot" :class="{ attention: error || session.error }" />{{ status }}</p>
          </div>
        </div>
        <div class="companion-top-right">
          <button type="button" class="companion-scale-btn" :aria-label="'切换字号，当前：' + elderScaleLabels[ui.elderScale]" @click="ui.cycleElderScale()">
            {{ elderScaleLabels[ui.elderScale] }}
          </button>
          <button type="button" class="companion-theme-btn" :aria-label="ui.dark ? '切换到日间明亮模式' : '切换到夜间护眼模式'" @click="ui.theme()">
            <Sun v-if="ui.dark" :size="18" aria-hidden="true" />
            <Moon v-else :size="18" aria-hidden="true" />
          </button>
          <RouterLink :to="familyPage" class="companion-contact">
            <Phone :size="20" aria-hidden="true" /> 联系家人
          </RouterLink>
        </div>
      </div>
    </header>

    <main id="main-content" ref="log" tabindex="0" class="companion-scroll" aria-label="陪伴与聊天记录" @scroll.passive="trackScroll">
      <div class="companion-width companion-content">
        <!-- Sleek Compact Glass Action Bar -->
        <div v-if="launchable" class="companion-toolbar" aria-label="陪伴快捷工具">
          <div class="companion-toolbar-group">
            <button v-if="!mockMode && realtimeSupported" type="button" class="companion-pill primary" :disabled="Boolean(pending) || voiceBusy || realtimeActive || !conversationReady" aria-describedby="companion-live-note" @click="beginVoiceSession">
              <Mic :size="17" aria-hidden="true" /> 开始语音会话
            </button>
            <button v-if="!mockMode" v-show="!video" type="button" class="companion-pill" :disabled="videoConnecting || !videoAvailable" @click="startVideo">
              <Video :size="17" aria-hidden="true" /> {{ videoAvailable ? '视频陪伴' : '视频暂未开放' }}
            </button>
            <button v-if="video || videoConnecting" type="button" class="companion-pill" @click="finishVideo('已恢复家庭合照。')">
              <Square :size="16" aria-hidden="true" /> {{ video ? '结束视频' : '取消连接' }}
            </button>
            <button v-if="video" type="button" class="companion-pill" @click="stopVideoReply">打断视频</button>
            <RouterLink to="/elder/chat?view=today" class="companion-pill">
              <CalendarDays :size="16" aria-hidden="true" /> 今日安排<span v-if="dueCareCount" class="companion-pill-badge">{{ dueCareCount }}</span>
            </RouterLink>
            <RouterLink :to="{ name: 'elder-finger-exercise' }" class="companion-pill">
              <Music :size="16" aria-hidden="true" /> 手指操游戏
            </RouterLink>
            <button type="button" class="companion-pill" @click="returnToTyping(true)">
              <Keyboard :size="16" aria-hidden="true" /> 打字
            </button>
          </div>
          <div v-if="!mockMode" class="companion-toolbar-group">
            <select class="companion-lang-select" aria-label="说话语言" :value="proofLanguage()" :disabled="Boolean(pending)" @change="releaseVoice(); languageChoice = ($event.target as HTMLSelectElement).value === 'zh-HK' ? 'zh-HK' : 'zh-CN'">
              <option value="zh-CN">普通话</option>
              <option value="zh-HK">粤语</option>
              <option v-if="proofLanguage() === 'en-US'" value="en-US">英语</option>
            </select>
            <button type="button" class="companion-pill ghost" @click="releaseVoice(); settingsOpen = true">设置</button>
            <button type="button" class="companion-pill ghost" @click="releaseVoice(); mediaOpen = true">亲情音色</button>
          </div>
        </div>

        <!-- Active Video Stage (shown only when video is live) -->
        <section v-if="launchable && video" class="companion-family-stage" aria-label="栖护 AI 视频陪伴">
          <figure>
            <div v-if="video.managed" ref="managedTarget" class="companion-managed-rtc" aria-label="栖护 AI 视频陪伴" />
            <video v-else ref="videoPlayer" :src="video.url" autoplay playsinline controls aria-label="栖护 AI 视频陪伴"
              @timeupdate="syncVideoCaption"
              @playing="videoReady" @error="finishVideo('视频连接中断。您可以继续说话或打字。')"
              @ended="finishVideo('视频陪伴已结束。')" />
            <figcaption>
              <span>栖护 AI 视频陪伴</span>
              <button v-if="managedAutoplay" type="button" class="companion-pill primary" @click="resumeManagedVideo">播放视频声音</button>
            </figcaption>
          </figure>
          <p v-if="videoCaption" class="companion-stage-note" aria-live="polite">{{ videoCaption }}</p>
        </section>

        <details v-if="launchable && localTest" class="companion-voice-diagnostics">
          <summary>实体麦克风验收</summary>
          <label>测试台词（选填，只填虚构文本）
            <input v-model="micReference" maxlength="120" placeholder="填好后开始下一轮语音" />
          </label>
          <p>填写台词后，下载结果会包含实际转写和字错误率。</p>
        </details>

        <p v-if="launchable && !mockMode && proofLanguage() === 'zh-HK' && !serverAsr" class="companion-stage-note" role="status">粤语转写暂不可用。您可以选普通话或打字。</p>
        <p v-if="launchable && videoNote" class="companion-stage-note" role="status">{{ videoNote }}</p>

        <section v-if="cue && !realtimeActive" class="companion-cue-bar" aria-label="短时心情反馈">
          <p>{{ cue.source === 'expressed' ? '您刚才提到的心情' : '您更正的心情' }} · <strong>{{ moodLabels[cue.mood] }}</strong></p>
          <div class="companion-experience-actions">
            <label>更正为 <select v-model="correction"><option v-for="(label, mood) in moodLabels" :key="mood" :value="mood">{{ label }}</option></select></label>
            <button type="button" class="companion-pill" :disabled="cueBusy || Boolean(pending)" @click="updateCue(false)">更正</button>
            <button type="button" class="companion-pill ghost" :disabled="cueBusy || Boolean(pending)" @click="updateCue(true)">清除</button>
          </div>
        </section>

        <p v-if="session.error" class="companion-notice" role="alert">
          {{ session.error }} <button type="button" class="elder-secondary" @click="session.load()">重新连接</button>
        </p>
        <p v-if="!launchable" class="companion-notice">
          请先在首页完成账号绑定。<RouterLink :to="home" class="elder-text">前往首页</RouterLink>
        </p>

        <!-- Serene Flagship Welcome State (only when conversation is empty) -->
        <section v-else-if="!chat.messages.length && !pending" class="companion-welcome">
          <div class="companion-welcome-hero">
            <div class="companion-welcome-copy">
              <div class="companion-welcome-head">
                <LiquidOrb :size="62" :active="Boolean(pending || realtimeActive)" />
                <span class="elder-acoustic-badge">
                  <span class="elder-eq" aria-hidden="true"><i /><i /><i /></span>
                  <span>语音与文字陪伴就绪</span>
                </span>
              </div>
              <div class="companion-intro">
                <h2>今天想聊些什么？</h2>
                <p>可以说话，也可以打字。聊聊以前的故事，或问问生活中的小事。</p>
                <p v-if="mockMode" class="companion-resumed">本机演示 · 样例资料</p>
                <p v-if="chat.restored" class="companion-resumed" role="status">已回到本次对话。刷新前的聊天文字未保留。</p>
              </div>
            </div>

            <figure v-if="!video && familyPhoto && !photoFailed" class="companion-welcome-photo">
              <img :src="familyPhoto.imageUrl" alt="家人分享的家庭合照" @error="photoFailed = true" />
              <figcaption>
                <span>{{ familyPhoto.title || '家庭合照' }}</span>
                <button type="button" class="companion-photo-story-btn" :disabled="photoStoryBusy" @click="readPhotoStory">{{ photoStoryBusy ? '正在打开…' : '看故事' }}</button>
              </figcaption>
            </figure>
          </div>

          <p v-if="!video && (photoStory || sampleStory || photoStoryFailed)" class="companion-story-banner" role="status">
            {{ photoStoryFailed ? '暂时无法核验这段回忆，请重试。' : photoStory || sampleStory }}
          </p>

          <section class="companion-starters" aria-label="快捷问题">
            <div class="companion-prompts">
              <button v-for="prompt in prompts" :key="prompt.label" type="button" :disabled="voiceBusy || realtimeActive" @click="fillPrompt(prompt.text)">
                <component :is="prompt.icon" :size="19" aria-hidden="true" /> {{ prompt.label }}
              </button>
              <RouterLink :to="todayPage">
                <CalendarDays :size="19" aria-hidden="true" /> 看今天的安排
              </RouterLink>
            </div>
          </section>

          <p v-if="!mockMode && realtimeSupported" id="companion-live-note" class="companion-subtle-footnote">
            {{ serverAsr ? '录音由栖护转写' : '浏览器可能联网转写' }} · 核对转写后再确认发送 · 栖护不保存录音
          </p>
        </section>

        <div class="companion-log" role="log" aria-label="对话消息" aria-relevant="additions">
          <template v-for="message in chat.messages" :key="message.id">
            <div class="companion-message user"><span class="companion-speaker">您</span><div class="companion-bubble">
              <img v-if="message.imageUrl" :src="message.imageUrl" :alt="message.imageName || '已发送的照片'" class="companion-msg-photo" />
              <div>{{ message.question }}</div>
              <details v-if="message.dialectOriginal && message.dialectOriginal !== message.question"><summary>粤语原始转写</summary>{{ message.dialectOriginal }}</details>
            </div></div>
            <div class="companion-message assistant" :class="{ urgent: (message.turn?.status || message.imageTurn?.status) === 'needs_clinician' }">
              <span class="companion-speaker">
                <span class="companion-mark companion-message-mark">
                  <ShieldAlert v-if="(message.turn?.status || message.imageTurn?.status) === 'needs_clinician'" :size="18" aria-hidden="true" />
                  <span v-else class="companion-orb companion-orb-small" aria-hidden="true"><span></span><span></span></span>
                </span>
                {{ (message.turn?.status || message.imageTurn?.status) === 'needs_clinician' ? '需要真人帮助' : '栖护 AI' }}
              </span>
              <div class="companion-bubble" :data-reply="'reply-' + message.id">
                <SafeChatMarkdown :text="message.answer" />
                <small v-if="message.imageTurn">
                  {{ message.imageTurn.vision_model && message.imageTurn.llm_model ? `${message.imageTurn.vision_model} + ${message.imageTurn.llm_model}` : message.imageTurn.status === 'needs_clinician' ? '安全规则优先提醒' : message.imageTurn.error_reason ? '模型推理异常' : '照片视觉观察' }}
                </small>
                <small v-else-if="message.turn?.generated">{{ message.turn.model_source === 'local' ? '由本地 AI 生成' : message.turn.model_source === 'cloud' ? '由云端 AI 生成' : '由 AI 生成' }}{{ message.turn.citation_status ? ' · 来源已核对' : '' }}</small>
                <small v-else-if="message.turn?.citation_status === 'verified'">由 AI 选取 · 来源已核对</small>
                <small v-else-if="['call_limit', 'token_budget'].includes(message.turn?.model_error ?? '')">今日模型用量已满 · 栖护提示</small>
                <small v-else-if="message.turn?.status === 'model_error'">{{ message.turn.model_attempt_source === 'local' ? '本地模型暂未返回可用回复' : message.turn.model_attempt_source === 'cloud' ? '云端模型暂未返回可用回复' : '文字模型暂未返回可用回复' }} · 栖护提示</small>
                <small v-else-if="message.turn?.status === 'model_unavailable'">{{ message.turn.model_error === 'not_authorized' ? '文字模型未开启 · 栖护提示' : '文字模型暂不可用 · 栖护提示' }}</small>
                <small v-else-if="message.turn && message.turn.status !== 'needs_clinician'">栖护提示{{ message.turn.evidence.length ? ' · 附核实资料' : '' }}</small>
                <details v-if="message.imageTurn?.vision_observation" class="companion-evidence">
                  <summary>查看视觉观察摘要 <ChevronDown :size="17" aria-hidden="true" /></summary>
                  <p>{{ message.imageTurn.vision_observation }}</p>
                  <p v-if="message.imageTurn.request_id"><small>请求 ID：<code>{{ message.imageTurn.request_id }}</code></small></p>
                </details>
                <div v-if="(message.turn || message.imageTurn) && message.answer && !realtimeActive" class="companion-playback">
                  <button type="button" class="elder-secondary companion-listen" :disabled="voiceBusy"
                    @click="speakReply($event, 'reply-' + message.id)">
                    <Square v-if="(streamReading || reading) === 'reply-' + message.id" :size="19" aria-hidden="true" />
                    <Volume2 v-else :size="20" aria-hidden="true" />
                    {{ (streamReading || reading) === 'reply-' + message.id ? '停止朗读' : '听这条回复' }}
                  </button>
                  <button
                    v-if="streamReading === 'reply-' + message.id"
                    type="button"
                    class="elder-secondary companion-listen"
                    @click="streamingSpeech.paused.value ? streamingSpeech.resume() : streamingSpeech.pause()"
                  >
                    {{ streamingSpeech.paused.value ? '继续播放' : '暂停' }}
                  </button>
                </div>
                <p v-for="entry in message.turn?.citation_status === 'verified' ? message.turn.evidence.filter(({ kind }) => kind === 'personal') : []" :key="entry.id" class="companion-memory">
                  <strong><BookHeart :size="16" aria-hidden="true" /> 已确认的记忆</strong>{{ entry.text || entry.title }}
                </p>
                <details v-if="message.turn?.evidence.length" class="companion-evidence">
                  <summary>查看依据 <span class="companion-evidence-count">{{ message.turn.evidence.length }}</span><ChevronDown :size="17" aria-hidden="true" /></summary>
                  <TextTurnEvidence :evidence="message.turn.evidence" :explanations="message.turn.professional_explanations" labeled reader-mode />
                </details>
                <RouterLink v-if="message.turn?.candidate" :to="memoryPage" class="elder-secondary companion-next">查看待确认的记忆</RouterLink>
                <RouterLink v-if="['needs_clinician', 'clarify_symptoms', 'clarify_transcript', 'contact_family'].includes(message.turn?.status || '') || message.topic === '联系家人'" :to="familyPage" class="elder-secondary companion-next">
                  <Phone :size="20" aria-hidden="true" /> 联系家人
                </RouterLink>
              </div>
            </div>
          </template>
          <template v-if="pending">
            <div class="companion-message user"><span class="companion-speaker">您</span><p class="companion-bubble">{{ pending }}</p></div>
            <div v-if="!realtimeActive" class="companion-message assistant" role="status">
              <span class="companion-speaker">
                <span class="companion-mark companion-message-mark">
                  <span class="companion-orb companion-orb-small" aria-hidden="true"><span></span><span></span></span>
                </span>
                栖护 AI
              </span>
              <div class="companion-bubble companion-pending-bubble">
                <span class="companion-typing-dots" aria-hidden="true"><i /><i /><i /></span>
                <span>{{ remember ? '正在检查这句话能否保存为记忆…' : modelConsent ? '正在查找资料并准备回复…' : localFirst ? '正在等待本机回复，您可以停止等待。' : '正在整理回复，请稍等…' }}</span>
              </div>
            </div>
          </template>
        </div>
      </div>
    </main>

    <footer class="companion-bottom">
      <div class="companion-width companion-controls">
        <button v-if="hasNewMessage" type="button" class="elder-secondary companion-latest" @click="scrollToLatest">
          <ArrowDown :size="21" aria-hidden="true" /> 查看新消息
        </button>
        <p v-if="error" class="companion-notice" role="alert">{{ error }} 文字已保留，可以再次发送。</p>
        <p v-if="cancelled" class="companion-notice" role="status">已停止等待回复。草稿仍在输入框。</p>
        <button v-if="pending && !remember && !realtimeActive && activeRequest && !cancelled" type="button" class="elder-secondary" @click="stopRequest">停止等待</button>
        <p v-if="speechError && !realtimeActive" class="companion-notice" role="status">{{ speechError }}</p>
        <section v-if="realtimeActive" ref="voicePanel" class="companion-live" aria-label="实时语音会话" tabindex="-1">
          <div class="companion-live-heading">
            <p role="status"><span class="companion-live-dot" :class="{ capturing: realtimeCapturing }" aria-hidden="true"></span>{{ liveStatus }}</p>
            <button type="button" class="elder-secondary" @click="returnToTyping(true)">切回文字</button>
          </div>
          <div v-if="attachedImageId" class="companion-inline-photo-bar">
            <img v-if="attachedImageUrl" :src="attachedImageUrl" :alt="attachedImageMeta?.filename || '当前照片'" class="companion-inline-thumb" />
            <div class="companion-inline-meta">
              <strong>正在语音聊照片：{{ attachedImageMeta?.filename || '当前照片' }}</strong>
              <span>直接说出关于照片的问题即可连续追问</span>
            </div>
            <button type="button" class="companion-pill ghost" @click="clearAttachedPhoto">结束看图</button>
          </div>
          <p v-if="realtimePartial || realtimeFinal" class="companion-live-transcript">
            <strong>{{ realtimeDialect ? '粤语原始转写' : realtimeFinal ? '识别结果' : '实时转写' }}</strong> {{ realtimeFinal || realtimePartial }}
          </p>
          <p v-if="realtimeDialect?.safetyNotice" class="companion-notice" role="alert">{{ realtimeDialect.safetyNotice }}</p>
          <label v-if="realtimeState === 'CONFIRMING'" class="companion-dialect-review">发送用文字
            <textarea v-model="dialectReview" maxlength="300" rows="3" />
          </label>
          <p v-if="realtimeDialect && ['CONFIRMING', 'ERROR'].includes(realtimeState) && !realtimeDialect.safetyNotice" class="companion-option-note">
            请先核对转写。遇到紧急情况，请直接联系身边的人或当地急救，别等转写。
          </p>
          <div v-if="realtimeDialect && ['CONFIRMING', 'ERROR'].includes(realtimeState) && (realtimeDialect.safetyNotice || realtimeDialect.needsClarification)" class="companion-live-actions">
            <p v-if="!realtimeDialect.safetyNotice" role="status">刚才没听清。请改一下文字，或重新说一遍。</p>
            <RouterLink :to="familyPage" class="elder-secondary">联系家人</RouterLink>
            <a href="tel:120" class="elder-secondary">打开急救拨号（中国大陆 120）</a>
          </div>
          <details v-else-if="proofLanguage() === 'zh-HK' && ['CONFIRMING', 'ERROR'].includes(realtimeState)" class="companion-voice-diagnostics">
            <summary>需要帮助</summary>
            <div class="companion-live-actions">
              <RouterLink :to="familyPage" class="elder-secondary">联系家人</RouterLink>
              <a href="tel:120" class="elder-secondary">打开急救拨号（中国大陆 120）</a>
            </div>
          </details>
          <p v-if="realtimeCapturing && serverAsr">{{ realInput ? '检测到声音' : '等待您开口' }}</p>
          <div class="companion-live-actions">
            <button v-if="realtimeCanStop && realtimeState === 'LISTENING'" type="button" class="companion-mic companion-live-start" @click="stopListening">说完了</button>
            <button v-if="['IDLE', 'SPEAKING', 'INTERRUPTED', 'ERROR'].includes(realtimeState)" type="button"
              class="companion-mic companion-live-start" :disabled="Boolean(pending) || !conversationReady" @click="beginVoiceSession">
              <Mic :size="21" aria-hidden="true" />
              {{ realtimeState === 'SPEAKING' ? '打断并说话' : realtimeState === 'ERROR' ? '重试语音' : '继续说话' }}
            </button>
            <button v-if="realtimeState === 'SPEAKING'" type="button" class="elder-secondary" @click="interrupt">停止朗读</button>
            <button v-if="realtimeState === 'CONFIRMING'" type="button" class="elder-secondary"
              :disabled="!dialectReview.trim() || mustEditTranscript(realtimeDialect, dialectReview)"
              @click="confirmDialect">确认并发送</button>
            <button v-if="realtimeState === 'CONFIRMING'" type="button" class="elder-secondary"
              @click="stopRealtime(); beginVoiceSession()">重新说一遍</button>
            <button v-if="realtimeFinal && !realtimeDialect" type="button" class="elder-secondary" @click="correctTranscript">更正识别文字</button>
          </div>
          <details v-if="localTest && (latencyRows.length || realtimeErrorCode)" class="companion-voice-diagnostics">
            <summary>{{ realtimeErrorCode ? '语音诊断' : '语音耗时' }}</summary>
            <div v-if="realtimeErrorCode">错误码 {{ realtimeErrorCode }}</div>
            <div v-for="[label, value] in latencyRows" :key="label">{{ label }} {{ value }} ms</div>
          </details>
          <button v-if="localTest && voiceRounds.length" type="button" class="elder-text" @click="exportVoiceRounds">导出语音验收指标</button>
        </section>
        <form v-else class="companion-form" @submit.prevent="send">
          <p v-if="!realtimeOnline" class="companion-notice" role="status">网络已断开。您可以先写好文字。</p>
          <p v-else-if="!conversationReady" class="companion-notice" role="status">正在重新核对访问权限。文字已保留，稍后可以发送。</p>
          <div v-if="deferredVoiceDraft" class="companion-notice">
            <p>另一段转写已保留。发送或清空当前草稿后可以查看。</p>
            <button type="button" class="elder-secondary" :disabled="Boolean(input.trim() || pending) || voiceBusy" @click="useRecoveredDraft">查看另一段转写</button>
          </div>
          <div v-if="voiceBusy || voiceNotice || (dialectDraft && input.trim() === dialectDraftToEdit) || (voiceDraft && !voiceBusy) || !voiceSupported" class="companion-voice-bar">
            <button v-if="voiceBusy" type="button" class="elder-secondary companion-cancel"
              @click="cancelVoice('本次录音已取消，可以直接打字。')">取消录音</button>
            <p id="companion-voice-status" role="status">
              <span v-if="voiceNotice">{{ voiceNotice }} </span>
              <span v-if="dialectDraft && input.trim() === dialectDraftToEdit">刚才没听清，请先修改文字。</span>
              <span v-else-if="voiceDraft && !voiceBusy">请核对下面的文字，再点发送。</span>
              <span v-else-if="!voiceSupported">当前浏览器无法语音输入。您可以打字。</span>
            </p>
          </div>
          <details v-if="localTest && (voiceNotice || voiceDraft)" class="companion-voice-diagnostics" @toggle="refreshVoiceDiagnostics">
            <summary>语音诊断</summary>
            <div>
              <p>状态：{{ voiceOutcome }} · 错误码：<code>{{ voiceCode || '无' }}</code></p>
              <p>麦克风权限：{{ micPermissionLabel[micPermission] }}</p>
              <p>浏览器上报：采集 {{ voiceEvents.audio ? '有' : '无' }}、声音 {{ voiceEvents.sound ? '有' : '无' }}、语音 {{ voiceEvents.speech ? '有' : '无' }}、结果 {{ voiceEvents.result ? '有' : '无' }}</p>
              <p>这些是浏览器事件。有采集记录不代表已检测到声音。</p>
            </div>
          </details>
          <!-- Inline Live Camera Preview (above composer) -->
          <div v-if="inlineCamera.state.value !== 'idle'" class="companion-inline-camera">
            <p role="status">摄像头仅用于当前拍照，拍完或关闭后立即释放，未经您确认不会上传。</p>
            <video ref="inlineCameraVideo" autoplay playsinline muted aria-label="实时摄像头取景画面" />
            <div class="companion-inline-camera-actions">
              <button type="button" class="companion-pill primary" :disabled="inlineCamera.state.value !== 'live' || photoUploading" @click="captureInlinePhoto">拍这一张</button>
              <button type="button" class="companion-pill" @click="inlineCamera.stop">关闭摄像头</button>
            </div>
          </div>
          <p v-if="inlineCamera.error.value" class="companion-notice" role="alert">{{ inlineCamera.error.value }}</p>

          <!-- Inline Captured Photo Confirmation (NEVER auto-uploaded) -->
          <div v-if="pendingCaptureFile && pendingCaptureUrl" class="companion-inline-photo-bar pending">
            <img :src="pendingCaptureUrl" alt="刚拍摄的照片预览" class="companion-inline-thumb" />
            <div class="companion-inline-meta">
              <strong>{{ pendingCaptureFile.name }}（待确认上传）</strong>
              <span>{{ formatPhotoBytes(pendingCaptureFile.size) }} · 点击确认后才会发送给栖护识别</span>
            </div>
            <button type="button" class="companion-pill primary" :disabled="photoUploading" @click="confirmInlineCapture">确认使用</button>
            <button type="button" class="companion-pill" :disabled="photoUploading" @click="openInlineCamera">重拍</button>
            <button type="button" class="companion-pill ghost" @click="clearPendingCapture"><X :size="16" aria-hidden="true" /></button>
          </div>

          <!-- Inline Attached Photo Bar (stays active for multi-turn follow-up!) -->
          <div v-if="attachedImageUrl" class="companion-inline-photo-bar">
            <img :src="attachedImageUrl" :alt="attachedImageMeta?.filename || '已选照片'" class="companion-inline-thumb" />
            <div class="companion-inline-meta">
              <strong>{{ attachedImageMeta?.filename || '已选照片' }}</strong>
              <span v-if="photoUploading">正在校验并上传照片…</span>
              <span v-else>{{ formatPhotoBytes(attachedImageMeta?.size_bytes) }} · {{ attachedImageSentOnce ? '正在聊这张照片，可直接继续追问' : '已就绪，可直接点发送或输入问题' }}</span>
            </div>
            <button type="button" class="companion-pill" :disabled="Boolean(pending) || photoUploading" @click="photoInput?.click()">换一张</button>
            <button type="button" class="companion-pill ghost" :disabled="Boolean(pending)" aria-label="结束看图并移除照片" @click="clearAttachedPhoto">
              <X :size="16" aria-hidden="true" /> {{ attachedImageSentOnce ? '结束看图' : '取消' }}
            </button>
          </div>

          <!-- Inline Photo-Story -> Pending Memory Candidate Confirmation -->
          <div v-if="attachedImageId && (storyDraft || storyCandidate)" class="companion-inline-story">
            <div class="companion-inline-story-head">
              <strong>把照片故事整理为待确认回忆（可选）</strong>
              <span>原图不入长期记忆，仅保存您确认的文字回忆</span>
            </div>
            <template v-if="!storyCandidate">
              <div class="companion-inline-story-row">
                <input v-model="storyDraft" maxlength="300" aria-label="照片回忆内容" placeholder="补充地点或回忆…" />
                <button type="button" class="companion-pill primary" :disabled="storyBusy || !storyDraft.trim()" @click="proposeInlinePhotoMemory">
                  {{ storyBusy ? '整理中…' : '整理为待确认回忆' }}
                </button>
              </div>
            </template>
            <template v-else>
              <p>{{ storyCandidate.content }}</p>
              <div class="companion-inline-story-row">
                <template v-if="!storyConfirmed">
                  <button type="button" class="companion-pill primary" :disabled="storyBusy" @click="confirmInlinePhotoMemory">确认记住</button>
                  <button type="button" class="companion-pill" :disabled="storyBusy" @click="discardInlinePhotoMemory">暂不保存</button>
                </template>
                <RouterLink v-else :to="memoryPage" class="companion-pill">去「我的记忆」查看</RouterLink>
              </div>
            </template>
            <small v-if="storyNotice" role="status">{{ storyNotice }}</small>
          </div>

          <input ref="photoInput" type="file" accept="image/jpeg,image/png,image/webp" class="companion-hidden-file" aria-label="选择一张照片发送到对话" @change="onInlinePhotoSelected" />

          <div class="companion-composer" :class="{ 'is-recording': voiceState === 'recording' }">
            <button v-if="voiceSupported && proofLanguage() !== 'zh-HK'" type="button" class="companion-mic" :class="{ recording: voiceState === 'recording' }"
              :disabled="!launchable || Boolean(pending) || voiceState === 'requesting' || voiceState === 'processing'"
              aria-describedby="companion-voice-status" :aria-label="voiceButton" @click="toggleVoice">
              <Square v-if="voiceState === 'recording'" :size="18" aria-hidden="true" />
              <Mic v-else :size="20" aria-hidden="true" />
              <span>{{ voiceState === 'recording' ? '停止' : voiceState === 'processing' ? '转写中' : '说话' }}</span>
            </button>
            <button v-if="!mockMode" type="button" class="companion-photo-btn" :disabled="!launchable || Boolean(pending) || photoUploading || voiceBusy" aria-label="选择照片" @click="photoInput?.click()">
              <ImagePlus :size="19" aria-hidden="true" />
              <span>照片</span>
            </button>
            <button v-if="!mockMode" type="button" class="companion-photo-btn" :disabled="!launchable || Boolean(pending) || photoUploading || voiceBusy" aria-label="实时拍照" @click="openInlineCamera">
              <Camera :size="19" aria-hidden="true" />
              <span>拍照</span>
            </button>
            <textarea ref="editor" v-model="input" aria-label="输入想说的话" :placeholder="attachedImageId ? '想问这张照片什么？也可直接点发送…' : '今天想说些什么？可以直接打字、说话或发照片…'" rows="2"
              maxlength="300" :disabled="!launchable" :readonly="Boolean(pending) || voiceBusy" @keydown.enter="onEnter" />
            <span v-if="input.length >= 220" class="companion-char-count" aria-live="polite">{{ input.length }}/300</span>
            <button type="submit" class="companion-send" :disabled="!launchable || (!input.trim() && !attachedImageId) || Boolean(pending) || photoUploading || voiceBusy || !conversationReady || Boolean(dialectDraft && input.trim() === dialectDraftToEdit)">
              <ArrowUp :size="21" aria-hidden="true" /> {{ pending ? '发送中' : '发送' }}
            </button>
          </div>
          <div class="companion-options">
            <label v-if="!mockMode" class="companion-remember">
              <input v-model="remember" type="checkbox" :disabled="!launchable || Boolean(pending) || voiceBusy || Boolean(dialectDraft)" />
              <span class="companion-check" aria-hidden="true"><Check :size="15" /></span>
              请帮我记下这句话
            </label>
            <span v-if="remember" class="companion-option-note">可以保存的内容会等您确认。</span>
            <button v-if="chat.conversation || chat.messages.length" type="button" class="elder-text" :disabled="Boolean(pending)" @click="restart">开始新对话</button>
          </div>
          <label v-if="!mockMode && cloudAvailable && !remember && !dialectDraft" class="elder-chat-consent companion-model">
            <input v-model="modelConsent" type="checkbox" :disabled="!launchable || Boolean(pending) || voiceBusy" /> 使用云端文字模型，同意发送本轮文字、必要上文和获准资料
          </label>
        </form>
      </div>
    </footer>
    <ElDialog v-if="settingsOpen" v-model="settingsOpen" title="陪伴设置" top="5vh" width="min(680px, calc(100% - 32px))" @close="closeSettings">
      <div class="companion-settings-body"><CompanionSettings elder /></div>
    </ElDialog>
    <ElDialog v-if="mediaOpen" v-model="mediaOpen" title="图片与音色" top="4vh" width="min(720px, calc(100% - 24px))" class="companion-media-dialog">
      <div class="companion-media-body"><ElderMedia embedded :family-photo-id="photoFailed ? undefined : familyPhoto?.id" :conversation-id="chat.conversation || undefined" /></div>
    </ElDialog>
  </section>
</template>

<style scoped>
.companion-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 14px;
  margin-bottom: 12px;
  border-bottom: 1px solid var(--chat-line);
}
.companion-toolbar-group { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.companion-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 42px;
  padding: 6px 15px;
  border-radius: 999px;
  border: 1px solid var(--chat-line);
  background: var(--chat-surface);
  color: var(--chat-ink);
  font-size: 14.5px;
  font-weight: 640;
  transition: background 180ms, color 180ms, border-color 180ms, transform 180ms;
}
.companion-pill:hover:not(:disabled) { transform: translateY(-1px); }
.companion-pill.ghost { background: transparent; border-color: transparent; box-shadow: none; color: var(--chat-muted); }
.companion-pill.ghost:hover:not(:disabled) { background: var(--chat-soft); color: var(--chat-ink); }
.companion-pill-badge { padding: 1px 7px; border-radius: 999px; background: var(--chat-brand); color: var(--chat-surface); font-size: 11.5px; font-weight: 700; }
.companion-lang-select {
  min-height: 40px;
  padding: 4px 14px;
  border-radius: 999px;
  border: 1px solid var(--chat-line-strong);
  background: var(--chat-surface);
  color: var(--chat-ink);
  font-size: 14px;
  font-weight: 620;
}

.companion-welcome-hero {
  width: 100%;
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
  align-items: center;
  gap: 28px;
  text-align: left;
  padding: 30px 32px;
  border-radius: 28px;
  background: var(--chat-surface);
  border: 1px solid var(--chat-line);
  box-shadow: var(--chat-card-shadow);
}
.companion-welcome-hero:not(:has(.companion-welcome-photo)) {
  grid-template-columns: 1fr;
  text-align: center;
  justify-items: center;
  padding: 34px 28px;
}
.companion-welcome-copy { display: grid; gap: 18px; justify-items: inherit; }
.companion-welcome-head {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.companion-welcome-badge {
  width: 54px;
  height: 54px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  background: var(--chat-hardware);
  color: var(--chat-hardware-ink);
  box-shadow: var(--chat-hardware-shadow);
}
.companion-welcome-photo {
  position: relative;
  margin: 0;
  border-radius: 22px;
  overflow: hidden;
  border: 1px solid var(--chat-line);
  box-shadow: var(--chat-card-shadow);
  transition: transform 220ms var(--ease-ui), box-shadow 220ms var(--ease-ui);
}
.companion-welcome-photo:hover { transform: translateY(-2px); box-shadow: var(--chat-card-hover); }
.companion-welcome-photo img { display: block; width: 100%; height: 224px; object-fit: cover; }
.companion-welcome-photo figcaption {
  position: absolute;
  inset: auto 0 0 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 32px 16px 14px;
  background: linear-gradient(180deg, transparent, rgba(14, 14, 16, 0.78));
  color: #ffffff;
  font-size: 14.5px;
  font-weight: 660;
}
.companion-photo-story-btn {
  padding: 6px 14px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.35);
  background: rgba(255, 255, 255, 0.22);
  backdrop-filter: blur(12px);
  color: #ffffff;
  font-size: 12.5px;
  font-weight: 650;
  transition: background 180ms;
}
.companion-photo-story-btn:hover:not(:disabled) { background: rgba(255, 255, 255, 0.34); }
.companion-story-banner {
  width: 100%;
  padding: 14px 18px;
  border-radius: 18px;
  background: var(--chat-surface);
  border: 1px solid var(--chat-line);
  box-shadow: var(--chat-card-shadow);
  color: var(--chat-ink);
  font-size: 15.5px;
  line-height: 1.65;
  text-align: left;
}
.companion-subtle-footnote { font-size: 12.5px; color: var(--chat-muted); opacity: .88; text-align: center; }

.companion-cue-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 18px;
  margin-bottom: 12px;
  border-radius: 20px;
  background: var(--chat-surface);
  border: 1px solid var(--chat-line);
  box-shadow: var(--chat-card-shadow);
  font-size: 14.5px;
}
.companion-experience-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.companion-experience-actions select {
  min-height: 38px;
  padding: 4px 12px;
  border-radius: 999px;
  border: 1px solid var(--chat-line-strong);
  background: var(--chat-surface);
  color: var(--chat-ink);
}

.companion-family-stage { width: min(100%, 720px); margin-inline: auto; margin-bottom: 14px; }
.companion-family-stage figure {
  position: relative;
  margin: 0;
  border-radius: 26px;
  overflow: hidden;
  background: var(--chat-surface);
  border: 1px solid var(--chat-line);
  box-shadow: var(--chat-card-shadow);
}
.companion-family-stage video { display: block; width: 100%; height: clamp(190px, 30vh, 340px); object-fit: contain; background: #111113; }
.companion-managed-rtc { height: clamp(190px, 30vh, 340px); background: #111113; }
.companion-managed-rtc :deep(video) { width: 100%; height: 100%; object-fit: contain; }
.companion-family-stage figcaption {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 18px;
  font-size: 15.5px;
  font-weight: 660;
}
.companion-stage-note { text-align: center; margin: 6px 0; color: var(--chat-muted); font-size: 14.5px; }
.companion-dialect-review { display: grid; gap: .45rem; }
.companion-dialect-review textarea {
  width: 100%;
  min-height: 5rem;
  font: inherit;
  padding: 12px 14px;
  border: 1px solid var(--chat-line-strong);
  border-radius: 16px;
  background: var(--chat-surface);
  color: var(--chat-ink);
}
.companion-settings-body { overflow-y: auto; max-height: 75dvh; padding: 6px; }
.companion-media-body {
  display: flex;
  flex-direction: column;
  height: min(82dvh, 760px);
  max-height: min(82dvh, 760px);
  overflow: hidden;
  padding: 2px;
}
.companion-hidden-file {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  overflow: hidden;
  pointer-events: none;
}
.companion-photo-btn {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  min-width: 52px;
  min-height: 52px;
  padding: 6px 8px;
  border-radius: 16px;
  border: 1px solid var(--chat-line);
  background: var(--chat-surface);
  color: var(--chat-ink);
  font-size: 12px;
  font-weight: 640;
  flex-shrink: 0;
  cursor: pointer;
}
.companion-photo-btn:hover:not(:disabled) { background: var(--chat-soft); }
.companion-photo-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.companion-msg-photo {
  display: block;
  width: min(100%, 260px);
  max-height: 220px;
  object-fit: cover;
  border-radius: 14px;
  margin-bottom: 8px;
  border: 1px solid rgba(160, 130, 100, 0.25);
}
.companion-inline-photo-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  margin-bottom: 8px;
  border-radius: 16px;
  background: var(--chat-surface);
  border: 1px solid var(--chat-line);
}
.companion-inline-photo-bar.pending {
  border-color: rgba(196, 127, 23, 0.55);
  background: rgba(255, 248, 235, 0.92);
}
.companion-inline-thumb {
  width: 52px;
  height: 52px;
  border-radius: 10px;
  object-fit: cover;
  flex-shrink: 0;
  border: 1px solid var(--chat-line);
}
.companion-inline-meta {
  flex: 1 1 160px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
}
.companion-inline-meta strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.companion-inline-meta span { color: var(--chat-muted); }
.companion-inline-camera {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  margin-bottom: 8px;
  border-radius: 18px;
  background: var(--chat-surface);
  border: 1px solid var(--chat-line);
}
.companion-inline-camera video {
  width: 100%;
  max-height: 220px;
  border-radius: 12px;
  background: #111113;
  object-fit: cover;
}
.companion-inline-camera-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.companion-inline-story {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  margin-bottom: 8px;
  border-radius: 16px;
  border: 1px dashed rgba(140, 90, 60, 0.45);
  background: rgba(255, 249, 240, 0.92);
  font-size: 13.5px;
}
.companion-inline-story-head { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 6px; }
.companion-inline-story-head span { color: var(--chat-muted); font-size: 12.5px; }
.companion-inline-story-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.companion-inline-story-row input {
  flex: 1 1 200px;
  min-height: 38px;
  padding: 6px 12px;
  border-radius: 10px;
  border: 1px solid var(--chat-line-strong);
  background: #ffffff;
  font: inherit;
}

@media (max-width: 720px) {
  .companion-welcome-hero { grid-template-columns: 1fr; text-align: center; justify-items: center; padding: 20px 18px; }
  .companion-welcome-photo { width: 100%; }
  .companion-welcome-photo img { height: 180px; }
}
</style>

<style src="../../styles/elder-companion.css"></style>
