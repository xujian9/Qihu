<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { FAMILY_MEMBERS, type FamilyMember } from '../data/mockFamily'
import { playWarmChime, speakChinese, stopSpeaking } from '../utils/speech'
import FamilyAvatar from './FamilyAvatar.vue'

const props = defineProps<{
  hasNewFamilyMessage: boolean
}>()

const emit = defineEmits<{
  close: []
}>()

const currentIndex = ref(0)
const isSpeaking = ref(false)
const solved = ref(false)
const gentlePrompt = ref('')
const highlightCorrect = ref(false)
let idleTimer: number | null = null

const targetMember = computed<FamilyMember>(() => FAMILY_MEMBERS[currentIndex.value])

const currentGreeting = computed(() =>
  props.hasNewFamilyMessage && currentIndex.value === 0
    ? targetMember.value.newMessageGreeting
    : targetMember.value.greeting,
)

// Strictly 3 choices
const choices = computed<FamilyMember[]>(() => {
  const target = targetMember.value
  const others = FAMILY_MEMBERS.filter((m) => m.id !== target.id).slice(0, 2)
  const list = [target, ...others]
  const shift = (currentIndex.value + 1) % 3
  return [...list.slice(shift), ...list.slice(0, shift)]
})

function resetIdleTimer() {
  if (idleTimer !== null) window.clearTimeout(idleTimer)
  if (solved.value) return
  idleTimer = window.setTimeout(() => {
    gentlePrompt.value = targetMember.value.gentleHint
    highlightCorrect.value = true
  }, 10000)
}

function playVoice() {
  const audioKey =
    props.hasNewFamilyMessage && currentIndex.value === 0
      ? 'greeting_daughter_new'
      : `greeting_${targetMember.value.id}`
  speakChinese(currentGreeting.value, {
    audioKey,
    onStart: () => {
      isSpeaking.value = true
    },
    onEnd: () => {
      isSpeaking.value = false
    },
  })
  resetIdleTimer()
}

function chooseMember(member: FamilyMember) {
  if (solved.value) return
  if (member.id === targetMember.value.id) {
    if (idleTimer !== null) window.clearTimeout(idleTimer)
    highlightCorrect.value = false
    solved.value = true
    const praise = `听得真准！刚才给您带话的正是${member.displayLabel}呀！`
    gentlePrompt.value = praise
    playWarmChime('success')
    speakChinese(praise, {
      audioKey: `praise_${member.id}`,
      onStart: () => {
        isSpeaking.value = true
      },
      onEnd: () => {
        isSpeaking.value = false
      },
    })
  } else {
    gentlePrompt.value = `不着急，再听一遍也可以。${targetMember.value.gentleHint}`
    highlightCorrect.value = true
    speakChinese(targetMember.value.gentleHint, { audioKey: `hint_${targetMember.value.id}` })
  }
}

function nextVoice() {
  stopSpeaking()
  currentIndex.value = (currentIndex.value + 1) % FAMILY_MEMBERS.length
  solved.value = false
  gentlePrompt.value = ''
  highlightCorrect.value = false
  playVoice()
}

onMounted(() => {
  playVoice()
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
        <h2 class="game-title">听声辨亲人</h2>
        <p class="game-subtitle">
          {{ hasNewFamilyMessage && currentIndex === 0 ? '收到家属新留言 · 听听是谁在跟您说话？' : '听听收音机里是谁在给您问好？' }}
        </p>
      </div>
      <button class="close-btn" type="button" @click="emit('close')">返回客厅</button>
    </div>

    <div class="radio-card">
      <div class="sound-wave" :class="{ active: isSpeaking }" aria-hidden="true">
        <span v-for="n in 9" :key="n" :style="{ animationDelay: `${n * 0.09}s` }" />
      </div>
      <p class="greeting-text">“{{ currentGreeting }}”</p>
      <button type="button" class="replay-btn" @click="playVoice">
        🔊 再听一遍
      </button>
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
        :class="{ 'glow-hint': highlightCorrect && member.id === targetMember.id }"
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
      <button type="button" class="primary-big-btn" @click="nextVoice">
        听听下一位家人的话
      </button>
      <button type="button" class="secondary-big-btn" @click="emit('close')">
        回到温馨客厅
      </button>
    </div>
  </div>
</template>

<style scoped>
.radio-card {
  background: linear-gradient(135deg, #FFF5E2 0%, #FCE8C7 100%);
  border: 3px solid #E2B87D;
  border-radius: 22px;
  padding: 22px 26px;
  margin-bottom: 18px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}
.sound-wave {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 44px;
}
.sound-wave span {
  width: 9px;
  height: 14px;
  border-radius: 6px;
  background: #C85A32;
  opacity: 0.45;
  transition: height 0.2s;
}
.sound-wave.active span {
  opacity: 1;
  animation: radioWave 0.75s ease-in-out infinite alternate;
}
@keyframes radioWave {
  from {
    height: 12px;
  }
  to {
    height: 42px;
  }
}
.greeting-text {
  margin: 0;
  font-size: 25px;
  line-height: 1.55;
  color: #3D2412;
  text-align: center;
  font-weight: 600;
}
.replay-btn {
  min-height: 64px;
  padding: 0 32px;
  border-radius: 18px;
  border: 2px solid #C85A32;
  background: #FFFDF8;
  color: #9C3E1E;
  font-size: 24px;
  font-weight: 700;
  cursor: pointer;
}
.replay-btn:hover {
  background: #FFEED9;
}
</style>
