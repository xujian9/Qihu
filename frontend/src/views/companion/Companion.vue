<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElDialog } from 'element-plus'
import {
  ArrowLeft, ArrowRight, AudioLines, BookHeart, CalendarDays, Check,
  ChevronRight, Coffee, Images, Mic, Moon, Music, Pause, Phone,
  Settings, Sparkles, Sun, Volume2,
} from 'lucide-vue-next'
import Brand from '../../components/common/Brand.vue'
import ElderSetup from '../../components/common/ElderSetup.vue'
import ElderCareToday from '../../components/common/ElderCareToday.vue'
import FamilyPhotoInformation from '../../components/common/FamilyPhotoInformation.vue'
import ElderMemory from './ElderMemory.vue'
import CompanionSettings from '../../components/common/CompanionSettings.vue'
import MemoryEpisodes from '../../components/common/MemoryEpisodes.vue'
import { errorMessage, mockMode } from '../../api'
import { albumStorageKey, familyAlbumApi, fetchAlbum } from '../../api/familyAlbum'
import { useSpeech } from '../../composables/speech'
import { useCareToday } from '../../composables/careToday'
import { usePhotoMemory } from '../../composables/photoMemory'
import { onMemoryInvalidation } from '../../composables/memoryEvents'
import { photoDate, photoIntroduction } from '../../domain/familyPhoto'
import { useSession } from '../../stores/session'
import { elderScaleLabels, useUi } from '../../stores/ui'
import type { Contact } from '../../types'
import type { FamilyPhoto } from '../../types/album'

const session = useSession()
const ui = useUi()
const route = useRoute()
const router = useRouter()
const data = computed(() => session.data)
const { items: careItems } = useCareToday()
const pendingCare = computed(() => careItems.value.filter(({ due }) => due).length)
const { speak, stop, reading, paused, speechError } = useSpeech()
onMemoryInvalidation(stop)
const view = ref<'home' | 'today' | 'family' | 'memory' | 'photo' | 'settings'>('home')
watch(() => route.query.view, (value) => {
  view.value = value === 'today' || value === 'family' || value === 'memory' || (value === 'settings' && !mockMode) ? value : 'home'
}, { immediate: true })

function returnHome() {
  view.value = 'home'
  if (route.query.view) void router.replace({ name: 'elder-home' })
}

const homepagePhoto = ref<FamilyPhoto>()
const photoLoading = ref(false)
const photoError = ref('')
const photoTrigger = ref<HTMLButtonElement>()
const showIntroduction = ref(false)
const { answer: storyAnswer, busy: storyLoading, failed: storyError, load: loadStory, clear: clearPhotoStory } = usePhotoMemory(stop)
const narration = computed(() => mockMode && homepagePhoto.value ? photoIntroduction(homepagePhoto.value) : storyAnswer.value)
const photoSpeechId = computed(() => 'family-photo:' + homepagePhoto.value?.id)
const viewTitle = ref<HTMLElement>()
const activeCall = ref<Contact>()

const now = ref(new Date())
let clockTimer: ReturnType<typeof setInterval> | undefined
const clockHour = computed(() => String(now.value.getHours()).padStart(2, '0'))
const clockMinute = computed(() => String(now.value.getMinutes()).padStart(2, '0'))
const hourAngle = computed(() => (now.value.getHours() % 12) * 30 + now.value.getMinutes() * 0.5)
const minuteAngle = computed(() => now.value.getMinutes() * 6)
const today = computed(() =>
  new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric' }).format(now.value)
  + ' · ' + new Intl.DateTimeFormat('zh-CN', { weekday: 'long' }).format(now.value),
)
const greeting = computed(() => {
  const hour = now.value.getHours()
  return hour < 11 ? '早上好' : hour < 14 ? '中午好' : hour < 19 ? '下午好' : '晚上好'
})
const dayPeriod = computed(() => {
  const hour = now.value.getHours()
  if (hour < 6) return { label: '凌晨', night: true }
  if (hour < 11) return { label: '上午', night: false }
  if (hour < 14) return { label: '中午', night: false }
  if (hour < 18) return { label: '下午', night: false }
  if (hour < 20) return { label: '傍晚', night: true }
  return { label: '夜间', night: true }
})

const reminders = computed(() => [...(data.value?.reminders || [])].sort((a, b) => a.time.localeCompare(b.time)))
const completedReminders = computed(() => reminders.value.filter((item) => item.done).length)
const nextReminder = computed(() => reminders.value.find((item) => !item.done))
const reminderPercent = computed(() => reminders.value.length ? Math.round(completedReminders.value / reminders.value.length * 100) : 0)

function readTodayBrief() {
  if (!data.value) return
  if (reading.value === 'elder-home-brief') { stop(); return }
  const parts = [
    `${greeting.value}，${data.value.person.name}。`,
    `现在是${today.value}${dayPeriod.value.label}${clockHour.value}点${clockMinute.value}分。`,
  ]
  if (nextReminder.value) {
    parts.push(`接下来在${nextReminder.value.time}，安排是：${nextReminder.value.title}。`)
  } else if (reminders.value.length) {
    parts.push('今天的安排都已经完成了，您可以安心休息。')
  }
  speak(parts.join(''), 'elder-home-brief', data.value.preferences.voice)
}
const previewReminders = computed(() => reminders.value.slice(0, 3))
const previewContacts = computed(() => (data.value?.contacts || []).slice(0, 2))
const verified = computed(() => data.value?.memories.filter((item) => item.status === '已核实') || [])
const featuredMemory = computed(() => verified.value[0])
const photoMemories = computed(() => mockMode ? verified.value.filter((item) => homepagePhoto.value?.memoryIds.includes(item.id)) : [])
const nav = [
  { id: 'today', title: '今日安排', caption: '查看日程与提醒', icon: CalendarDays },
  { id: 'family', title: '联系家人', caption: '打电话与听留言', icon: Phone },
  { id: 'memory', title: '认知辅助', caption: '看看熟悉的人与事', icon: BookHeart },
  ...(!mockMode ? [{ id: 'settings' as const, title: '陪伴风格', caption: '设置语速与朗读方式', icon: Settings }] : []),
] as const

async function loadPhoto() {
  const account = session.account
  const epoch = session.epoch
  if (reading.value === photoSpeechId.value) stop()
  clearPhotoStory()
  showIntroduction.value = false
  homepagePhoto.value = undefined
  photoError.value = ''
  photoLoading.value = Boolean(account?.role === 'elder' && account.elderId)
  if (account?.role === 'elder' && account.elderId) {
    try {
      const album = mockMode ? null : await fetchAlbum(account)
      if (session.epoch !== epoch) return
      homepagePhoto.value = album ? album.photos.find(({ id }) => id === album.homepageId) : familyAlbumApi.homepage(account)
    } catch (reason) {
      if (session.epoch === epoch) photoError.value = errorMessage(reason)
    } finally {
      if (session.epoch === epoch) photoLoading.value = false
    }
  }
  if (session.epoch !== epoch) return
  if (!homepagePhoto.value && view.value === 'photo') view.value = 'home'
}

function syncPhoto(event: StorageEvent) {
  if (session.account?.elderId && (event.key === null || event.key === albumStorageKey(session.account.elderId))) loadPhoto()
}

function readPhoto() {
  if (!data.value || !narration.value) return
  showIntroduction.value = true
  speak(narration.value, photoSpeechId.value, data.value.preferences.voice)
}

function readPhotoStory() {
  const account = session.account
  const photo = homepagePhoto.value
  if (!account?.elderId || !photo || storyLoading.value) return
  const epoch = session.epoch
  showIntroduction.value = false
  void loadStory(account, photo.id, () => session.epoch === epoch && homepagePhoto.value?.id === photo.id && view.value === 'photo' && !document.hidden)
}

function hideStory() { if (document.hidden) clearPhotoStory() }

watch(() => session.account, loadPhoto, { immediate: true })
onMounted(() => {
  clockTimer = setInterval(() => { now.value = new Date() }, 15_000)
  window.addEventListener('storage', syncPhoto)
  window.addEventListener('focus', loadPhoto)
  document.addEventListener('visibilitychange', hideStory)
})
onUnmounted(() => {
  clearInterval(clockTimer)
  clearPhotoStory()
  window.removeEventListener('storage', syncPhoto)
  window.removeEventListener('focus', loadPhoto)
  document.removeEventListener('visibilitychange', hideStory)
})
watch(view, async (current, previous) => {
  if (previous === 'photo') { stop(); showIntroduction.value = false; clearPhotoStory() }
  await nextTick()
  window.scrollTo({ top: 0 })
  const target = current === 'home' && previous === 'photo' ? photoTrigger.value ?? viewTitle.value : viewTitle.value
  target?.focus({ preventScroll: true })
})
</script>

<template>
  <div class="elder-app">
    <header class="elder-header">
      <div class="elder-shell elder-header-inner">
        <button aria-label="返回陪伴首页" @click="returnHome"><Brand /></button>
        <div class="elder-header-actions">
          <span class="elder-status-badge"><span class="elder-status-dot" aria-hidden="true" /> 栖护陪伴在线</span>
          <button type="button" class="elder-family-anchor" @click="view = 'family'">
            <Phone :size="16" aria-hidden="true" />
            <span>联系家人</span>
          </button>
          <button type="button" class="elder-theme-btn" :aria-label="'切换字号，当前：' + elderScaleLabels[ui.elderScale]" @click="ui.cycleElderScale()">
            <span>{{ elderScaleLabels[ui.elderScale] }}</span>
          </button>
          <button type="button" class="elder-theme-btn" :aria-label="ui.dark ? '切换到日间明亮模式' : '切换到夜间护眼模式'" @click="ui.theme()">
            <Sun v-if="ui.dark" :size="17" aria-hidden="true" />
            <Moon v-else :size="17" aria-hidden="true" />
            <span>{{ ui.dark ? '日间模式' : '夜间护眼' }}</span>
          </button>
          <RouterLink to="/login?role=family&switch=1" class="elder-switch-btn">
            {{ session.account?.demoSwitch ? '家属工作台' : '家属入口' }} <ChevronRight :size="16" />
          </RouterLink>
        </div>
      </div>
    </header>

    <main id="main-content" class="elder-shell elder-main" data-screen-label="老人 · 居家陪伴">
      <p v-if="session.error" class="elder-notice" role="alert">{{ session.error }} <button class="elder-text" @click="session.load()">重新打开</button></p>
      <p v-else-if="!data" class="elder-notice" role="status">正在打开陪伴助手…</p>
      <ElderSetup v-else-if="!mockMode && !session.account?.elderId" />

      <template v-else-if="view === 'home'">
        <!-- Row 1: 7:5 Flagship Bento (Precision Clock Hero & Cinema Photo) -->
        <section class="elder-row-top" aria-label="时钟、陪伴聊天与家庭相册">
          <div class="elder-widget elder-hero-widget">
            <div class="elder-hero-top">
              <div class="elder-hero-clock-row">
                <svg class="elder-analog-dial" viewBox="0 0 64 64" width="66" height="66" aria-hidden="true">
                  <circle cx="32" cy="32" r="30.5" class="dial-face" />
                  <g class="dial-ticks">
                    <line x1="32" y1="5.5" x2="32" y2="10.5" />
                    <line x1="58.5" y1="32" x2="53.5" y2="32" />
                    <line x1="32" y1="58.5" x2="32" y2="53.5" />
                    <line x1="5.5" y1="32" x2="10.5" y2="32" />
                  </g>
                  <g class="dial-dots">
                    <circle cx="44.5" cy="10.3" r="1.1" />
                    <circle cx="53.7" cy="19.5" r="1.1" />
                    <circle cx="53.7" cy="44.5" r="1.1" />
                    <circle cx="44.5" cy="53.7" r="1.1" />
                    <circle cx="19.5" cy="53.7" r="1.1" />
                    <circle cx="10.3" cy="44.5" r="1.1" />
                    <circle cx="10.3" cy="19.5" r="1.1" />
                    <circle cx="19.5" cy="10.3" r="1.1" />
                  </g>
                  <line x1="32" y1="32" x2="32" y2="17" class="dial-hour" :transform="`rotate(${hourAngle} 32 32)`" />
                  <line x1="32" y1="32" x2="32" y2="11" class="dial-min" :transform="`rotate(${minuteAngle} 32 32)`" />
                  <circle cx="32" cy="32" r="2.7" class="dial-pin" />
                </svg>
                <time class="elder-big-clock" :aria-label="clockHour + ':' + clockMinute">{{ clockHour }}<span class="elder-clock-colon" aria-hidden="true">:</span>{{ clockMinute }}</time>
                <div class="elder-big-date">
                  <span class="elder-period-pill" :class="{ 'is-night': dayPeriod.night }">
                    <Moon v-if="dayPeriod.night" :size="14" aria-hidden="true" />
                    <Sun v-else :size="14" aria-hidden="true" />
                    {{ dayPeriod.label }}
                  </span>
                  <span>{{ today }}</span>
                </div>
              </div>
              <button type="button" class="elder-read-brief" :class="{ 'is-reading': reading === 'elder-home-brief' }" @click="readTodayBrief">
                <Pause v-if="reading === 'elder-home-brief'" :size="16" aria-hidden="true" />
                <Volume2 v-else :size="16" aria-hidden="true" />
                <span>{{ reading === 'elder-home-brief' ? '停止朗读' : '读一下今天' }}</span>
              </button>
            </div>

            <div class="elder-hero-greeting">
              <h1 ref="viewTitle" tabindex="-1">{{ greeting }}，{{ data.person.name }}</h1>
              <p class="elder-orientation-note">
                您现在在{{ data.person.home || '家中' }}，一切安好 · {{ pendingCare ? `还有 ${pendingCare} 项照护安排待开始` : '有事随时可以说话或找家人' }}。
              </p>
            </div>

            <!-- Single-Step Next Action Focus Card for Cognitive Support -->
            <div v-if="nextReminder" class="elder-next-step" aria-label="下一步安排">
              <div class="elder-next-step-copy">
                <span class="elder-next-tag">接下来</span>
                <time>{{ nextReminder.time }}</time>
                <strong>{{ nextReminder.title }}</strong>
              </div>
              <button
                type="button"
                class="elder-next-done"
                :disabled="session.saving"
                @click="session.change({ type: 'reminder.toggle', id: nextReminder.id }, '已标为完成')"
              >
                <Check :size="16" aria-hidden="true" /> 我完成了
              </button>
            </div>

            <div class="elder-hero-bottom">
              <div class="elder-quick-chips" aria-label="快捷开场">
                <RouterLink :to="{ name: 'elder-companion', query: { prompt: '陪我聊聊天' } }" class="elder-quick-chip">“陪我聊聊天”</RouterLink>
                <RouterLink :to="{ name: 'elder-companion', query: { prompt: '今天有什么安排？' } }" class="elder-quick-chip">“今天有什么安排？”</RouterLink>
                <RouterLink :to="{ name: 'elder-companion', query: { prompt: '聊聊以前的事' } }" class="elder-quick-chip">“聊聊以前的事”</RouterLink>
              </div>
              <RouterLink :to="{ name: 'elder-companion' }" class="elder-talk">
                <span class="elder-mic"><Mic :size="25" aria-hidden="true" /></span>
                <span class="elder-talk-copy">
                  <strong>开始聊天</strong>
                  <small>支持普通话、粤语与打字</small>
                </span>
                <span class="elder-talk-arrow"><ArrowRight :size="21" aria-hidden="true" /></span>
              </RouterLink>
            </div>
          </div>

          <section class="elder-widget elder-photo-card" aria-labelledby="elder-photo-label">
            <div class="elder-photo-label">
              <h2 id="elder-photo-label"><Images :size="15" aria-hidden="true" /> 家庭温馨记忆</h2>
              <span v-if="homepagePhoto?.sample">样例</span>
            </div>
            <button v-if="homepagePhoto" ref="photoTrigger" type="button" class="elder-photo-open" @click="view = 'photo'">
              <img :src="homepagePhoto.imageUrl" fetchpriority="high" alt="" @error="photoError = '暂时打不开照片，请重试。'; homepagePhoto = undefined" />
              <span class="elder-photo-scrim" aria-hidden="true" />
              <span class="elder-photo-caption">
                <span>
                  <strong>{{ homepagePhoto.title }}</strong>
                  <small v-if="homepagePhoto.takenOn">{{ photoDate(homepagePhoto.takenOn) }}</small>
                </span>
                <span class="elder-photo-link">看照片 <ChevronRight :size="18" aria-hidden="true" /></span>
              </span>
            </button>
            <div v-else class="elder-photo-empty">
              <Images :size="34" aria-hidden="true" />
              <p v-if="photoLoading" role="status">正在打开家庭照片…</p>
              <template v-else-if="photoError">
                <p role="status">暂时看不到家庭照片。</p>
                <button class="elder-secondary" type="button" @click="loadPhoto">重新打开照片</button>
              </template>
              <p v-else>家人分享照片后，会显示在这里。</p>
            </div>
          </section>
        </section>

        <!-- Row 2: 4:4:4 Bespoke Architectural Widgets (White + White + Matte Obsidian) -->
        <section class="elder-row-widgets" aria-label="日常照护与家人">
          <section class="elder-widget elder-card-widget">
            <header class="elder-widget-head">
              <span class="elder-icon-pill"><CalendarDays :size="20" aria-hidden="true" /></span>
              <div class="elder-widget-title">
                <h2>今日安排 <span v-if="reminders.length" class="elder-count-pill">{{ completedReminders }}/{{ reminders.length }}</span></h2>
              </div>
              <button type="button" class="elder-widget-more" @click="view = 'today'">全部 <ChevronRight :size="15" /></button>
            </header>
            <div v-if="reminders.length" class="elder-mini-progress" aria-hidden="true">
              <span :style="{ width: reminderPercent + '%' }" />
            </div>
            <div v-if="previewReminders.length" class="elder-widget-list">
              <button v-for="item in previewReminders" :key="item.id" type="button" class="elder-check-row" :class="{ done: item.done }" :disabled="session.saving"
                @click="session.change({ type: 'reminder.toggle', id: item.id }, item.done ? '已撤销完成' : '已标为完成')">
                <span class="elder-check-circle" aria-hidden="true"><Check v-if="item.done" :size="14" /></span>
                <time>{{ item.time }}</time>
                <strong>{{ item.title }}</strong>
              </button>
            </div>
            <p v-else class="elder-widget-empty">今天还没有新的安排，好好休息。</p>
          </section>

          <section class="elder-widget elder-card-widget">
            <header class="elder-widget-head">
              <span class="elder-icon-pill"><Phone :size="20" aria-hidden="true" /></span>
              <div class="elder-widget-title">
                <h2>联系家人</h2>
              </div>
              <button type="button" class="elder-widget-more" @click="view = 'family'">全部 <ChevronRight :size="15" /></button>
            </header>
            <div v-if="previewContacts.length" class="elder-contact-tiles">
              <div v-for="person in previewContacts" :key="person.id" class="elder-contact-tile">
                <span class="elder-contact-avatar">{{ person.name.slice(0, 1) }}</span>
                <div class="elder-contact-info">
                  <strong>{{ person.name }}</strong>
                  <small>{{ person.relation }}</small>
                </div>
                <button v-if="person.phone" type="button" class="elder-call-icon" :aria-label="'拨打' + person.name" @click="activeCall = person">
                  <Phone :size="17" aria-hidden="true" />
                </button>
              </div>
            </div>
            <p v-else class="elder-widget-empty">家人还没有留下联系方式。</p>
          </section>

          <section class="elder-widget elder-card-widget">
            <header class="elder-widget-head">
              <span class="elder-icon-pill"><BookHeart :size="20" aria-hidden="true" /></span>
              <div class="elder-widget-title">
                <h2>认知辅助</h2>
              </div>
              <button type="button" class="elder-widget-more" @click="view = 'memory'">进入 <ChevronRight :size="15" /></button>
            </header>
            <div class="elder-memory-quote">
              <template v-if="featuredMemory">
                <strong>{{ featuredMemory.title }}</strong>
                <p>{{ featuredMemory.content }}</p>
              </template>
              <p v-else class="elder-widget-empty">回顾家人确认过的重要信息与温暖往事。</p>
            </div>
            <div class="elder-widget-foot">
              <button type="button" class="elder-foot-btn primary-btn" @click="view = 'memory'">查看记忆册</button>
              <RouterLink :to="{ name: 'elder-finger-exercise' }" class="elder-foot-btn subtle-btn"><Music :size="16" aria-hidden="true" /> 手指操游戏</RouterLink>
              <button v-if="!mockMode" type="button" class="elder-foot-btn subtle-btn" @click="view = 'settings'"><Settings :size="16" /> 风格</button>
            </div>
          </section>
        </section>
      </template>

      <template v-else>
        <div class="elder-subnav-bar">
          <button class="elder-text elder-back" @click="returnHome"><ArrowLeft :size="20" /> 返回首页</button>
          <nav v-if="view !== 'photo'" class="elder-subnav-pills" aria-label="快捷切换功能">
            <button
              v-for="item in nav"
              :key="item.id"
              type="button"
              class="elder-subnav-pill"
              :class="{ 'is-active': view === item.id }"
              @click="view = item.id"
            >
              <component :is="item.icon" :size="16" aria-hidden="true" />
              <span>{{ item.title }}</span>
            </button>
          </nav>
        </div>
        <h1 ref="viewTitle" class="elder-title" tabindex="-1">{{ view === 'photo' ? homepagePhoto?.title : nav.find((item) => item.id === view)?.title }}</h1>
        <div v-if="view === 'photo' && homepagePhoto" class="elder-photo-detail">
          <img :src="homepagePhoto.imageUrl" :alt="homepagePhoto.sample ? '虚构的家庭合照样例' : '家人分享的照片'" />
          <div class="elder-photo-story">
            <p class="elder-photo-provenance">{{ homepagePhoto.sample ? '虚构样例 · 演示家属已确认' : '照片资料由家人确认' }}</p>
            <FamilyPhotoInformation v-if="mockMode" :photo="homepagePhoto" />
            <button v-if="!mockMode" type="button" class="elder-secondary" :disabled="storyLoading" @click="readPhotoStory">查看已确认的回忆</button>
            <p v-if="storyAnswer" role="status">{{ storyAnswer }}</p>
            <p v-if="storyError" role="alert">暂时无法核验照片回忆，请重试。</p>
            <section v-if="photoMemories.length" class="elder-photo-memories">
              <h2>相关回忆</h2><article v-for="item in photoMemories" :key="item.id"><h3>{{ item.title }}</h3><p>{{ item.content }}</p></article>
            </section>
            <div class="elder-photo-narration">
              <p class="elder-identity"><Sparkles :size="17" aria-hidden="true" /> AI 陪伴助手 · 合成语音</p>
              <button v-if="narration" type="button" class="elder-secondary fill" @click="readPhoto"><Pause v-if="reading === photoSpeechId && !paused" :size="22" aria-hidden="true" /><Volume2 v-else :size="22" aria-hidden="true" />{{ reading === photoSpeechId ? paused ? '继续听照片介绍' : '暂停照片介绍' : '听 AI 介绍这张照片' }}</button>
              <p v-if="showIntroduction" class="elder-photo-transcript" role="status">{{ narration }}</p>
              <p v-if="showIntroduction && speechError" class="elder-notice" role="status">{{ speechError }}</p>
            </div>
          </div>
        </div>
        <div v-else-if="view === 'today'" class="elder-list">
          <section v-if="reminders.length" class="elder-today-summary">
            <div class="elder-today-summary-head">
              <div>
                <strong>{{ completedReminders === reminders.length ? '太棒了，今天的安排已全部完成' : `今天已完成 ${completedReminders} / ${reminders.length} 项安排` }}</strong>
                <p>{{ today }}</p>
              </div>
              <span class="elder-today-pct">{{ reminderPercent }}%</span>
            </div>
            <div class="elder-today-bar" aria-hidden="true"><span :style="{ width: reminderPercent + '%' }" /></div>
          </section>
          <ElderCareToday v-if="!mockMode" />
          <h2 v-if="!mockMode && reminders.length">家人设置的生活提醒</h2>
          <p v-if="mockMode && !reminders.length" class="elder-notice">今天没有家人设置的提醒。</p>
          <article v-for="item in reminders" :key="item.id" class="elder-row" :class="{ 'is-done': item.done }"><span class="elder-shortcut-icon"><Coffee v-if="item.kind === '饮水'" :size="24" /><CalendarDays v-else :size="24" /></span><div><time>{{ item.time }}</time><h2>{{ item.title }}</h2></div><button class="elder-secondary" :disabled="session.saving" :aria-pressed="item.done" @click="session.change({ type: 'reminder.toggle', id: item.id }, item.done ? '已撤销完成' : '已标为完成')"><Check v-if="item.done" :size="20" />{{ item.done ? '已完成' : '我做完了' }}</button></article>
        </div>
        <div v-else-if="view === 'family'" class="elder-list">
          <p v-if="!data.contacts.length" class="elder-notice">家人还没有留下联系方式。</p>
          <article v-for="item in data.contacts" :key="item.id" class="elder-row"><span class="elder-family-avatar">{{ item.name.slice(0, 1) }}</span><div><time>{{ item.relation }}</time><h2>{{ item.name }}</h2><p v-if="item.phone">{{ item.phone }}</p></div><button v-if="item.phone" class="elder-secondary fill" @click="activeCall = item"><Phone :size="19" /> 打电话</button><small v-else>家人还未填写电话</small></article>
          <article v-for="item in data.recordings" :key="item.id" class="elder-row"><span class="elder-shortcut-icon"><AudioLines :size="24" /></span><div><time>家人分享的真实录音</time><h2>{{ item.title }}</h2></div><audio controls preload="none" :src="item.dataUrl" :aria-label="item.title"></audio></article>
        </div>
        <CompanionSettings v-else-if="view === 'settings'" elder :key="session.epoch" />
        <div v-else class="elder-list">
          <article class="elder-row"><span class="elder-shortcut-icon"><CalendarDays :size="24" /></span><div><h2>今天是{{ today }}</h2><p>{{ mockMode ? '您可以在这里看看家人确认过的人和事。' : '您可以确认、更正和分享自己的记忆。' }}</p></div><button class="elder-secondary" @click="view = 'today'">看今天的安排</button></article>
          <ElderMemory v-if="!mockMode && session.account?.elderId" :key="session.epoch" />
          <template v-else>
            <p v-if="!verified.length" class="elder-notice">家人还没有核实过家庭记忆。</p>
            <article v-for="item in verified" :key="item.id" class="elder-row"><span class="elder-shortcut-icon rose"><BookHeart :size="24" /></span><div><h2>{{ item.title }}</h2><p>{{ item.content }}</p></div><button class="elder-secondary" @click="speak(item.content, item.id, data.preferences.voice)"><Pause v-if="reading === item.id && !paused" :size="20" /><Volume2 v-else :size="20" />{{ reading === item.id && !paused ? '暂停' : '读给我听' }}</button></article>
          </template>
          <MemoryEpisodes v-if="!mockMode && session.account?.elderId" />
          <p v-if="speechError" class="elder-notice" role="status">{{ speechError }}</p>
        </div>
      </template>
    </main>

    <ElDialog v-if="activeCall" :model-value="true" title="确认联系家人" class="elder-dialog" width="min(470px, calc(100% - 22px))" append-to-body @update:model-value="activeCall = undefined">
      <p class="elder-notice">要拨打{{ activeCall.relation }}{{ activeCall.name }}的电话吗？</p><div class="dialog-actions"><button class="elder-secondary" @click="activeCall = undefined">取消</button><a :href="'tel:' + activeCall.phone" class="elder-secondary fill" @click="activeCall = undefined">打开拨号</a></div>
    </ElDialog>
  </div>
</template>
