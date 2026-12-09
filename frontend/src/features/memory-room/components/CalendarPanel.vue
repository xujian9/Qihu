<script setup lang="ts">
import { computed } from 'vue'
import type { CalendarReminder } from '../data/mockFamily'

defineProps<{
  reminders: CalendarReminder[]
}>()

const emit = defineEmits<{
  close: []
}>()

const todayText = computed(() => {
  const now = new Date()
  const weekdays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
  return `${now.getFullYear()}年${now.getMonth() + 1}月${now.getDate()}日 · ${weekdays[now.getDay()]}`
})
</script>

<template>
  <div class="game-shell">
    <div class="game-header">
      <div>
        <h2 class="game-title">今日温馨日历</h2>
        <p class="game-subtitle">{{ todayText }}</p>
      </div>
      <button class="close-btn" type="button" @click="emit('close')">返回客厅</button>
    </div>

    <div class="reminder-list">
      <div
        v-for="item in reminders"
        :key="item.id"
        class="reminder-item"
        :class="{ 'is-new': item.isNew }"
      >
        <div class="reminder-time">{{ item.time }}</div>
        <div class="reminder-body">
          <div class="reminder-title">
            <span v-if="item.isNew" class="new-pill">新消息</span>
            {{ item.title }}
          </div>
          <div class="reminder-from">来自：{{ item.from }}</div>
        </div>
      </div>
    </div>

    <div class="action-row">
      <button type="button" class="primary-big-btn" @click="emit('close')">
        知道啦，回客厅看看
      </button>
    </div>
  </div>
</template>

<style scoped>
.reminder-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-bottom: 22px;
}
.reminder-item {
  display: flex;
  align-items: center;
  gap: 18px;
  background: #FFF9EE;
  border: 3px solid #E5CEAD;
  border-radius: 20px;
  padding: 18px 22px;
}
.reminder-item.is-new {
  background: #FFF2CF;
  border-color: #E89B2D;
  box-shadow: 0 0 0 4px rgba(255, 190, 66, 0.25);
}
.reminder-time {
  min-width: 140px;
  font-size: 24px;
  font-weight: 800;
  color: #B84336;
}
.reminder-title {
  font-size: 25px;
  font-weight: 700;
  color: #3A2312;
  margin-bottom: 4px;
}
.reminder-from {
  font-size: 20px;
  color: #7A5A3E;
}
.new-pill {
  display: inline-block;
  margin-right: 8px;
  padding: 2px 12px;
  border-radius: 12px;
  background: #D96B27;
  color: #FFFDF8;
  font-size: 20px;
  vertical-align: middle;
}
</style>
