<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { COMPANION_LINES, type InteractableId } from '../data/mockFamily'
import { speakChinese, stopSpeaking } from '../utils/speech'

const emit = defineEmits<{
  close: []
  jump: [id: InteractableId]
}>()

const lineIndex = ref(0)

function speakCurrent() {
  speakChinese(COMPANION_LINES[lineIndex.value], { audioKey: `companion_${lineIndex.value}` })
}

function nextLine() {
  lineIndex.value = (lineIndex.value + 1) % COMPANION_LINES.length
  speakCurrent()
}

onMounted(() => {
  speakCurrent()
})

onBeforeUnmount(() => {
  stopSpeaking()
})
</script>

<template>
  <div class="game-shell">
    <div class="game-header">
      <div>
        <h2 class="game-title">小栖陪您聊聊天</h2>
        <p class="game-subtitle">坐在沙发上的暖心小猫咪</p>
      </div>
      <button class="close-btn" type="button" @click="emit('close')">返回客厅</button>
    </div>

    <div class="companion-bubble" @click="nextLine">
      <div class="cat-badge" aria-hidden="true">🐱</div>
      <p class="companion-text">{{ COMPANION_LINES[lineIndex] }}</p>
    </div>

    <!-- Strictly 3 large buttons -->
    <div class="action-row">
      <button type="button" class="primary-big-btn" @click="emit('jump', 'interact_photo_frame')">
        🖼️ 去看看全家福
      </button>
      <button type="button" class="secondary-big-btn" @click="emit('jump', 'interact_radio')">
        📻 听家人说话
      </button>
      <button type="button" class="secondary-big-btn" @click="nextLine">
        💬 听小栖再说一句
      </button>
    </div>
  </div>
</template>

<style scoped>
.companion-bubble {
  display: flex;
  align-items: center;
  gap: 20px;
  background: #FFF6E6;
  border: 3px solid #E2BE89;
  border-radius: 22px;
  padding: 24px 26px;
  margin-bottom: 22px;
  cursor: pointer;
}
.cat-badge {
  font-size: 64px;
  line-height: 1;
  flex-shrink: 0;
}
.companion-text {
  margin: 0;
  font-size: 25px;
  line-height: 1.55;
  color: #3D2412;
  font-weight: 600;
}
</style>
