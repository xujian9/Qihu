<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { FAMILY_MEMBERS, type FamilyMember, type PhotoTheme } from '../data/mockFamily'
import { drawFamilyPhoto } from '../three/proceduralTextures'
import { playWarmChime, speakChinese, stopSpeaking } from '../utils/speech'
import FamilyAvatar from './FamilyAvatar.vue'

const props = defineProps<{
  theme: PhotoTheme
}>()

const emit = defineEmits<{
  close: []
}>()

const canvasRef = ref<HTMLCanvasElement | null>(null)
const currentIndex = ref(0)
const stage = ref<'guess' | 'recognized' | 'recording' | 'sent'>('guess')
const gentlePrompt = ref('')
const highlightCorrect = ref(false)
let idleTimer: number | null = null
let recordTimer: number | null = null

const targetMember = computed<FamilyMember>(() => FAMILY_MEMBERS[currentIndex.value])

// Strictly at most 3 choices per screen
const choices = computed<FamilyMember[]>(() => {
  const target = targetMember.value
  const others = FAMILY_MEMBERS.filter((m) => m.id !== target.id).slice(0, 2)
  const list = [target, ...others]
  const shift = currentIndex.value % 3
  return [...list.slice(shift), ...list.slice(0, shift)]
})

function redrawPhoto() {
  if (!canvasRef.value) return
  drawFamilyPhoto(canvasRef.value, props.theme, targetMember.value.id)
}

function resetIdleTimer() {
  if (idleTimer !== null) window.clearTimeout(idleTimer)
  if (stage.value !== 'guess') return
  idleTimer = window.setTimeout(() => {
    gentlePrompt.value = targetMember.value.gentleHint
    highlightCorrect.value = true
    speakChinese(targetMember.value.gentleHint, { audioKey: `hint_${targetMember.value.id}` })
  }, 10000)
}

function chooseMember(member: FamilyMember) {
  if (stage.value !== 'guess') return
  if (member.id === targetMember.value.id) {
    if (idleTimer !== null) window.clearTimeout(idleTimer)
    highlightCorrect.value = false
    stage.value = 'recognized'
    const praise = `认得真准！这就是${member.displayLabel}，${member.featureText}。`
    gentlePrompt.value = praise
    playWarmChime('success')
    speakChinese(praise, { audioKey: `praise_${member.id}` })
  } else {
    gentlePrompt.value = `没关系，咱们慢慢看。${targetMember.value.gentleHint}`
    highlightCorrect.value = true
    speakChinese(targetMember.value.gentleHint, { audioKey: `hint_${targetMember.value.id}` })
  }
}

function startVoiceMessage() {
  stopSpeaking()
  stage.value = 'recording'
  gentlePrompt.value = `正在录您的声音，请慢慢对${targetMember.value.relation}说句话吧…`
  recordTimer = window.setTimeout(() => {
    finishVoiceMessage()
  }, 4500)
}

function finishVoiceMessage() {
  if (recordTimer !== null) {
    window.clearTimeout(recordTimer)
    recordTimer = null
  }
  stage.value = 'sent'
  gentlePrompt.value = targetMember.value.replyAck
  playWarmChime('success')
  speakChinese(targetMember.value.replyAck, { audioKey: `ack_${targetMember.value.id}` })
}

function nextFamilyMember() {
  stopSpeaking()
  currentIndex.value = (currentIndex.value + 1) % FAMILY_MEMBERS.length
  stage.value = 'guess'
  gentlePrompt.value = ''
  highlightCorrect.value = false
  redrawPhoto()
  resetIdleTimer()
}

watch(() => props.theme, redrawPhoto)

onMounted(() => {
  redrawPhoto()
  resetIdleTimer()
})

onBeforeUnmount(() => {
  if (idleTimer !== null) window.clearTimeout(idleTimer)
  if (recordTimer !== null) window.clearTimeout(recordTimer)
  stopSpeaking()
})
</script>

<template>
  <div class="game-shell">
    <div class="game-header">
      <div>
        <h2 class="game-title">全家福找一找</h2>
        <p class="game-subtitle">
          {{ theme === 'spring_trip' ? '春游新合照 · 看看亮圈里的家人是谁呀？' : '看看亮圈里的家人是谁呀？' }}
        </p>
      </div>
      <button class="close-btn" type="button" @click="emit('close')">返回客厅</button>
    </div>

    <div class="photo-stage">
      <canvas ref="canvasRef" width="640" height="440" class="photo-canvas" />
    </div>

    <div v-if="gentlePrompt" class="gentle-banner" :class="{ praise: stage === 'recognized' || stage === 'sent' }">
      {{ gentlePrompt }}
    </div>

    <!-- Step 1: Strictly 3 large option cards -->
    <div v-if="stage === 'guess'" class="choice-row">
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

    <!-- Step 2: Recognized -> Voice message loop -->
    <div v-else-if="stage === 'recognized'" class="action-row">
      <button type="button" class="primary-big-btn" @click="startVoiceMessage">
        🎤 跟 {{ targetMember.relation }} 说句话
      </button>
      <button type="button" class="secondary-big-btn" @click="nextFamilyMember">
        认认下一位家人
      </button>
    </div>

    <!-- Step 3: Simulated recording with gentle wave -->
    <div v-else-if="stage === 'recording'" class="recording-box">
      <div class="wave-bars" aria-hidden="true">
        <span v-for="n in 7" :key="n" :style="{ animationDelay: `${n * 0.1}s` }" />
      </div>
      <button type="button" class="primary-big-btn" @click="finishVoiceMessage">
        说好啦，发给 {{ targetMember.relation }}
      </button>
    </div>

    <!-- Step 4: Sent confirmation -->
    <div v-else class="action-row">
      <button type="button" class="primary-big-btn" @click="nextFamilyMember">
        再认认下一位家人
      </button>
      <button type="button" class="secondary-big-btn" @click="emit('close')">
        回到温馨客厅
      </button>
    </div>
  </div>
</template>

<style scoped>
.photo-stage {
  display: flex;
  justify-content: center;
  margin-bottom: 18px;
}
.photo-canvas {
  width: 100%;
  max-width: 560px;
  height: auto;
  border-radius: 20px;
  border: 6px solid #D9B382;
  box-shadow: 0 12px 28px rgba(72, 44, 18, 0.2);
}
.recording-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}
.wave-bars {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 46px;
}
.wave-bars span {
  width: 10px;
  height: 18px;
  border-radius: 8px;
  background: #D9822B;
  animation: wavePulse 0.9s ease-in-out infinite alternate;
}
@keyframes wavePulse {
  from {
    height: 14px;
    opacity: 0.6;
  }
  to {
    height: 44px;
    opacity: 1;
  }
}
</style>
