<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { MEMORY_KEEPSAKES, type KeepsakeItem } from '../data/mockFamily'
import { playWarmChime, speakChinese, stopSpeaking } from '../utils/speech'

const emit = defineEmits<{
  close: []
}>()

const activeItem = ref<KeepsakeItem>(MEMORY_KEEPSAKES[0])
const revealedAnswer = ref(false)

function selectKeepsake(item: KeepsakeItem) {
  stopSpeaking()
  activeItem.value = item
  revealedAnswer.value = false
  playWarmChime('select')
  speakChinese(`${item.name}。${item.story}`)
}

function readStory() {
  playWarmChime('select')
  speakChinese(`${activeItem.value.name}，${activeItem.value.era}。${activeItem.value.story}`)
}

function respondWarmly() {
  revealedAnswer.value = true
  playWarmChime('success')
  speakChinese(activeItem.value.warmAnswer)
}

onBeforeUnmount(() => {
  stopSpeaking()
})
</script>

<template>
  <div class="keepsake-panel">
    <header class="panel-header">
      <div>
        <h2 class="panel-title">🧳 记忆百宝箱 · 老物件故事</h2>
        <p class="panel-subtitle">点一件熟悉的老物件，听听那段温暖的岁月回忆</p>
      </div>
      <button type="button" class="close-btn" @click="emit('close')">返回客厅</button>
    </header>

    <div class="keepsake-tabs">
      <button
        v-for="item in MEMORY_KEEPSAKES"
        :key="item.id"
        type="button"
        class="keepsake-tab"
        :class="{ 'is-active': activeItem.id === item.id }"
        @click="selectKeepsake(item)"
      >
        <span class="tab-emoji">{{ item.emoji }}</span>
        <span>{{ item.name }}</span>
      </button>
    </div>

    <div class="keepsake-card">
      <div class="keepsake-head">
        <span class="big-emoji">{{ activeItem.emoji }}</span>
        <div>
          <span class="era-badge">{{ activeItem.era }}</span>
          <h3 class="item-name">{{ activeItem.name }}</h3>
        </div>
        <button type="button" class="read-btn" @click="readStory">🔊 语音听故事</button>
      </div>

      <p class="story-text">{{ activeItem.story }}</p>

      <div class="memory-prompt">
        <p class="prompt-q">💬 {{ activeItem.question }}</p>
        <button v-if="!revealedAnswer" type="button" class="warm-reply-btn" @click="respondWarmly">
          ✨ 记得呀，讲给我听
        </button>
        <p v-else class="warm-answer">💛 {{ activeItem.warmAnswer }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.keepsake-panel {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.keepsake-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.keepsake-tab {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-radius: 18px;
  border: 2.5px solid #E5CBA3;
  background: #FFFDF8;
  color: #4A2B13;
  font-size: 21px;
  font-weight: 700;
  cursor: pointer;
  text-align: left;
  transition: all 0.2s ease;
}

.keepsake-tab.is-active {
  background: #FFF1D6;
  border-color: #C8732B;
  box-shadow: 0 6px 16px rgba(180, 96, 28, 0.18);
}

.tab-emoji {
  font-size: 28px;
}

.keepsake-card {
  background: #FFFDF8;
  border: 2.5px solid #E5CBA3;
  border-radius: 22px;
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.keepsake-head {
  display: flex;
  align-items: center;
  gap: 14px;
}

.big-emoji {
  font-size: 48px;
  line-height: 1;
}

.era-badge {
  display: inline-block;
  padding: 3px 12px;
  border-radius: 999px;
  background: #F7E3C1;
  color: #8C4A1C;
  font-size: 16px;
  font-weight: 700;
  margin-bottom: 4px;
}

.item-name {
  margin: 0;
  font-size: 26px;
  color: #3F2410;
}

.read-btn {
  margin-left: auto;
  min-height: 50px;
  padding: 0 18px;
  border-radius: 999px;
  border: none;
  background: #D9822B;
  color: #FFFDF8;
  font-size: 20px;
  font-weight: 700;
  cursor: pointer;
}

.story-text {
  margin: 0;
  font-size: 23px;
  line-height: 1.65;
  color: #4B301B;
}

.memory-prompt {
  background: #FFF6E4;
  border-radius: 16px;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.prompt-q {
  margin: 0;
  font-size: 21px;
  font-weight: 700;
  color: #6B3C18;
}

.warm-reply-btn {
  align-self: flex-start;
  min-height: 50px;
  padding: 0 22px;
  border-radius: 999px;
  border: none;
  background: #2E7D60;
  color: #FFFDF8;
  font-size: 20px;
  font-weight: 700;
  cursor: pointer;
}

.warm-answer {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: #26634B;
}
</style>
