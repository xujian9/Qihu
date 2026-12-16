import { elderPath } from './care'
import { transport } from './transport'
import type { Account } from '../types'
import type { ManagedRtcCredentials } from '../composables/managedVideoRtc'
import type { TurnPerception } from '../domain/perception'

export interface ImageTurn {
  status: string
  answer: string
  source?: string
  model?: string
  vision_model?: string
  llm_model?: string
  vision_observation?: string
  image_id?: string
  request_id?: string
  error_reason?: string
  reason?: string
  memory_suggestion?: boolean
  memory_saved?: boolean
  timing?: Record<string, number>
  context?: TurnPerception
  photo_version?: string
}

export interface UploadedImageMeta {
  source?: string
  width: number
  height: number
  format: string
  orientation: string
  image_id?: string
  size_bytes?: number
  filename?: string
}

export interface PhotoSpeech {
  token: string
  original: string
  language: 'zh-CN' | 'zh-HK'
  confirmed: true
}

export const moodLabels = { calm: '平静', happy: '开心', sad: '难过', worried: '担心', lonely: '孤单' } as const
export type Mood = keyof typeof moodLabels
export interface EmotionCue { mood: Mood; source: 'expressed' | 'corrected'; observed_at: number }
export type VoiceProfile = 'qihu_family' | 'warm_female' | 'calm_male'

export interface CompanionPreferences {
  ai_name: string
  elder_title: string
  form_of_address: 'respectful' | 'friendly'
  tone: 'warm' | 'direct' | 'gentle_patient'
  pace: 'normal' | 'slow'
  length: 'brief' | 'standard'
  voice_profile: VoiceProfile
  auto_read: boolean
  familiar_topic: string
  avoided_topic: string
  language: 'zh-CN' | 'zh-HK' | 'en-US'
  family_contact: 'on_request' | 'when_missed'
  activity: string
}

export interface SpeechCapabilities {
  engine: string
  breeze_available: boolean
  fallback_available: boolean
  sample_rate: number
  saved_voices: { id: string; seconds?: number; saved?: boolean }[]
  profiles: { id: VoiceProfile; label: string; mode: string; available: boolean }[]
  supported_languages: string[]
  cantonese_supported: boolean
  voice_blending_supported: boolean
  native_speed_control: boolean
  speed_mechanism: string
}
interface PreferencesResult {
  preferences: CompanionPreferences
  emotion_enabled?: boolean
  family_editor_id?: string | null
}
interface Episode {
  id: string
  title: string
  category?: string
  description: string
  source_kind?: string
  status?: string
  observed_at: string | null
  confirmed_at: string
  updated_at?: string | null
  revision: number
}
export const experience = {
  async preferences(account: Account) {
    return (await transport.get<PreferencesResult>(elderPath(account) + '/companion-preferences')).data
  },
  async save(account: Account, preferences: CompanionPreferences) {
    return (await transport.put<PreferencesResult>(elderPath(account) + '/companion-preferences', preferences)).data
  },
  async delegate(account: Account, relation_id: string | null) {
    return (await transport.put<PreferencesResult>(elderPath(account) + '/companion-preferences/delegate', { relation_id })).data
  },
  async emotion(account: Account, enabled: boolean) {
    return (await transport.put<PreferencesResult>(elderPath(account) + '/companion-preferences/emotion', { enabled })).data
  },
  async reset(account: Account) {
    await transport.delete(elderPath(account) + '/companion-preferences')
  },
  async correct(account: Account, id: string, mood: Mood) {
    return (await transport.put<EmotionCue>(elderPath(account) + '/conversations/' + id + '/emotion', { mood })).data
  },
  async forget(account: Account, id: string) {
    await transport.delete(elderPath(account) + '/conversations/' + id + '/emotion')
  },
  async timeline(account: Account, signal?: AbortSignal) {
    return (await transport.get<{ items: Episode[] }>(elderPath(account) + '/memory-timeline', { signal })).data.items
  },
  async episodes(account: Account, query: string, signal: AbortSignal) {
    return (await transport.get<{ status: 'empty' | 'pending' | 'ready'; items: {
      title: string; summary: string; sources: (Omit<Episode, 'description'> & { excerpt: string })[]
    }[] }>(elderPath(account) + '/memory-episodes', { params: { query }, signal })).data
  },
  async image(account: Account, image: File, signal: AbortSignal, options?: { keepSession?: boolean; conversationId?: string }) {
    const form = new FormData()
    form.append('file', image)
    if (options?.keepSession) form.append('keep_session', 'true')
    if (options?.conversationId) form.append('conversation_id', options.conversationId)
    return (await transport.post<UploadedImageMeta>(
      elderPath(account) + '/companion-image', form, { signal },
    )).data
  },
  async deleteImage(account: Account, imageId: string) {
    await transport.delete(elderPath(account) + '/companion-image/' + encodeURIComponent(imageId))
  },
  async proposePhotoMemory(
    account: Account,
    imageId: string,
    payload: { story: string; title?: string; category?: string },
  ) {
    return (await transport.post<{
      status: string
      image_ref: string
      memory_saved: boolean
      candidate: { id: string; title: string; category: string; content: string; status: string }
    }>(
      elderPath(account) + '/companion-image/' + encodeURIComponent(imageId) + '/propose-memory',
      payload,
    )).data
  },
  async imageQuestion(
    account: Account,
    image: File | { file?: File; imageId?: string },
    question: string,
    signal: AbortSignal,
    conversationId?: string,
    speech?: PhotoSpeech,
  ) {
    const form = new FormData()
    if (image instanceof File) {
      form.append('file', image)
    } else {
      if (image.imageId) form.append('image_id', image.imageId)
      if (image.file && !image.imageId) form.append('file', image.file)
    }
    form.append('question', question)
    if (conversationId) form.append('conversation_id', conversationId)
    if (speech) form.append('speech', JSON.stringify(speech))
    return (await transport.post<ImageTurn>(
      elderPath(account) + '/companion-image/question', form, { signal, timeout: 60_000 },
    )).data
  },
  async observePhoto(account: Account, id: string, text: string, signal: AbortSignal, conversationId?: string, speech?: PhotoSpeech) {
    return (await transport.post<ImageTurn>(
      elderPath(account) + '/companion-media/photos/' + encodeURIComponent(id) + '/observe',
      { text, speech }, { signal, timeout: 60_000, params: { conversation_id: conversationId } },
    )).data
  },
  async photoVersion(account: Account, id: string, signal: AbortSignal) {
    const result = await transport.get<{ imageUrl: string }>(elderPath(account) + '/photos/' + encodeURIComponent(id), { signal })
    return new URL(result.data.imageUrl, window.location.origin).searchParams.get('v')
  },
  async photoStory(account: Account, id: string, signal: AbortSignal) {
    return (await transport.post<{ status: string; answer: string; photo_version?: string; facts?: { id: string; revision: number }[] }>(
      elderPath(account) + '/companion-media/photos/' + encodeURIComponent(id) + '/question',
      { text: '请说说这张照片的故事。' }, { signal },
    )).data
  },
  async media(account: Account) {
    return (await transport.get<{ video: string; authorized_voice: string; image: string; speech: string; vision?: string; asr?: string; asr_languages?: string[] }>(elderPath(account) + '/companion-media')).data
  },
  async speechCapabilities(account: Account) {
    return (await transport.get<SpeechCapabilities>(elderPath(account) + '/companion-media/speech-capabilities')).data
  },
  async dialectQuality(account: Account) {
    return (await transport.get<{ available: boolean; recognized: number; empty: number; unavailable: number }>(
      elderPath(account) + '/companion-media/dialect-quality',
    )).data
  },
  async startVideo(account: Account, signal?: AbortSignal) {
    return (await transport.post<{ session_id: string; mode: 'test_provider' | 'live'; playback_url?: string; transport?: 'rtc' | 'managed_rtc' }>(
      elderPath(account) + '/companion-media/video-sessions', undefined, { signal },
    )).data
  },
  async videoOffer(account: Account, id: string, sdp: string, signal: AbortSignal) {
    return (await transport.post<RTCSessionDescriptionInit>(
      elderPath(account) + '/companion-media/video-sessions/' + encodeURIComponent(id) + '/rtc', { sdp }, { signal },
    )).data
  },
  async joinManagedVideo(account: Account, id: string, signal: AbortSignal) {
    return (await transport.post<ManagedRtcCredentials>(
      elderPath(account) + '/companion-media/video-sessions/' + encodeURIComponent(id) + '/managed-rtc',
      undefined, { signal, timeout: 50_000 },
    )).data
  },
  async managedVideoStatus(account: Account, id: string, signal: AbortSignal) {
    return (await transport.get<{ phase: string; turn?: number; audio_started?: boolean }>(
      elderPath(account) + '/companion-media/video-sessions/' + encodeURIComponent(id) + '/managed-rtc', { signal },
    )).data
  },
  async stopVideo(account: Account, id: string) {
    await transport.delete(elderPath(account) + '/companion-media/video-sessions/' + encodeURIComponent(id))
  },
  async interruptVideo(account: Account, id: string) {
    await transport.post(elderPath(account) + '/companion-media/video-sessions/' + encodeURIComponent(id) + '/interrupt')
  },
  async voices(account: Account) {
    return (await transport.get<{ id: string; speaker: string }[]>(elderPath(account) + '/companion-media/voices')).data
  },
  async voiceRequests(account: Account) {
    return (await transport.get<{ id: string; scope: string; status: string; expires: string }[]>(
      elderPath(account) + '/companion-media/my-voice-requests',
    )).data
  },
  async enrollVoice(account: Account, id: string, voice_id: string) {
    await transport.put(elderPath(account) + '/voice-consents/' + id + '/voice-id', { voice_id, agreed_to_ai_preview: true })
  },
  async previewVoice(account: Account, id: string, signal: AbortSignal) {
    return (await transport.post<Blob>(elderPath(account) + '/voice-consents/' + id + '/preview', undefined, {
      responseType: 'blob', signal,
    })).data
  },
}
