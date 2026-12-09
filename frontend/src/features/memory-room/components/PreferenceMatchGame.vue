<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  FAMILY_MEMBERS,
  PREFERENCE_QUESTIONS,
  type FamilyMember,
  type PreferenceQuestion,
} from '../data/mockFamily'
import { playWarmChime, speakChinese, stopSpeaking } from '../utils/speech'
import FamilyAvatar from './FamilyAvatar.vue'

const emit = defineEmits<{
  close: []
}>()

const currentIndex = ref(0)
const solved = ref(false)
const gentlePrompt = ref('')
const highlightCorrect = ref(false)
let idleTimer: number | null = null

const currentQ = computed<PreferenceQuestion>(() => PREFERENCE_QUESTIONS[currentIndex.value])

// Strictly 3 family choices
const choices = computed<FamilyMember[]>(() => {
  const target = FAMILY_MEMBERS.find((m) => m.id === currentQ.value.targetMemberId) ?? FAMILY_MEMBERS[0]
  const others = FAMILY_MEMBERS.filter((m) => m.id !== target.id).slice(0, 2)
  const list = [target, ...others]
  const shift = currentIndex.value % 3
  return [...list.slice(shift), ...list.slice(0, shift)]
})

function prefSlug(): string {
  return currentQ.value.id.replace('pref_', '')
}

function resetIdleTimer() {
  if (idleTimer !== null) window.clearTimeout(idleTimer)
  if (solved.value) return
  idleTimer = window.setTimeout(() => {
    gentlePrompt.value = currentQ.value.gentleHint
    highlightCorrect.value = true
    speakChinese(currentQ.value.gentleHint, { audioKey: `pref_hint_${prefSlug()}` })
  }, 10000)
}

function chooseMember(member: FamilyMember) {
  if (solved.value) return
  if (member.id === currentQ.value.targetMemberId) {
    if (idleTimer !== null) window.clearTimeout(idleTimer)
    highlightCorrect.value = false
    solved.value = true
    gentlePrompt.value = currentQ.value.praiseText
    playWarmChime('success')
    speakChinese(currentQ.value.praiseText, { audioKey: `pref_praise_${prefSlug()}` })
  } else {
    gentlePrompt.value = `没关系，咱们慢慢想。${currentQ.value.gentleHint}`
    highlightCorrect.value = true
    speakChinese(currentQ.value.gentleHint, { audioKey: `pref_hint_${prefSlug()}` })
  }
}

function nextQuestion() {
  stopSpeaking()
  currentIndex.value = (currentIndex.value + 1) % PREFERENCE_QUESTIONS.length
  solved.value = false
  gentlePrompt.value = ''
  highlightCorrect.value = false
  resetIdleTimer()
}

onMounted(() => {
  resetIdleTimer()
})

onBeforeUnmount(() => {
  if (idleTimer !== null) window.clearTimeout(idleTimer)
  stopSpeaking()
})
</script>

<template>
  <div class="game-shell">
    <div class="game-header">
      <div>
        <h2 class="game-title">这道菜留给谁</h2>
        <p class="game-subtitle">猜猜这是家里哪位亲人的最爱？</p>
      </div>
      <button class="close-btn" type="button" @click="emit('close')">返回客厅</button>
    </div>

    <div class="dish-card">
      <div class="dish-icon" aria-hidden="true">{{ currentQ.itemIcon }}</div>
      <div class="dish-info">
        <h3 class="dish-title">{{ currentQ.itemTitle }}</h3>
        <p class="dish-desc">{{ currentQ.itemDesc }}</p>
      </div>
    </div>

    <div v-if="gentlePrompt" class="gentle-banner" :class="{ praise: solved }">
      {{ gentlePrompt }}
    </div>

    <div v-if="!solved" class="choice-row">
      <button
        v-for="member in choices"
        :key="member.id"
        type="button"
        class="choice-card"
        :class="{ 'glow-hint': highlightCorrect && member.id === currentQ.targetMemberId }"
        @click="chooseMember(member)"
      >
        <FamilyAvatar :member="member" :size="68" />
        <div class="choice-text">
          <span class="choice-relation">{{ member.relation }}</span>
          <span class="choice-name">{{ member.name }}</span>
        </div>
      </button>
    </div>

    <div v-else class="action-row">
      <button type="button" class="primary-big-btn" @click="nextQuestion">
        看看下一份家人最爱
      </button>
      <button type="button" class="secondary-big-btn" @click="emit('close')">
        回到温馨客厅
      </button>
    </div>
  </div>
</template>

<style scoped>
.dish-card {
  display: flex;
  align-items: center;
  gap: 24px;
  background: linear-gradient(135deg, #F5FAF2 0%, #E7F2E4 100%);
  border: 3px solid #8EB191;
  border-radius: 22px;
  padding: 24px 28px;
  margin-bottom: 18px;
}
.dish-icon {
  font-size: 76px;
  line-height: 1;
  flex-shrink: 0;
}
.dish-title {
  margin: 0 0 8px;
  font-size: 32px;
  color: #2B4730;
}
.dish-desc {
  margin: 0;
  font-size: 24px;
  line-height: 1.5;
  color: #3E5442;
}
</style>
