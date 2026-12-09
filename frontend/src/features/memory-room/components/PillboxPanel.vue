<script setup lang="ts">
import { computed, onBeforeUnmount } from 'vue'
import { useSession } from '../../../stores/session'
import { playWarmChime, speakChinese, stopSpeaking } from '../utils/speech'

const emit = defineEmits<{
  close: []
}>()

const session = useSession()

const reminders = computed(() => {
  const list = session.data?.reminders || []
  return [...list].sort((a, b) => a.time.localeCompare(b.time))
})

const pendingCount = computed(() => reminders.value.filter((r) => !r.done).length)

function readAll() {
  if (!reminders.value.length) {
    speakChinese('今天的服药和照护安排都已经完成啦，记得多喝温水，安心休息。')
    return
  }
  const next = reminders.value.find((r) => !r.done)
  if (next) {
    speakChinese(`今天还有 ${pendingCount.value} 项安排待完成。下一项是 ${next.time}，${next.title}。`)
  } else {
    speakChinese('太棒了！今天的服药和健康打卡已经全部完成啦！')
  }
}

async function toggleItem(id: string, done: boolean, title: string) {
  playWarmChime(done ? 'select' : 'success')
  await session.change({ type: 'reminder.toggle', id }, done ? '已撤销完成' : '已标为完成')
  if (!done) {
    speakChinese(`太棒了，已完成：${title}！`)
  }
}

onBeforeUnmount(() => {
  stopSpeaking()
})
</script>

<template>
  <div class="pillbox-panel">
    <header class="panel-header">
      <div>
        <h2 class="panel-title">💊 智能提醒药盒 · 今日健康打卡</h2>
        <p class="panel-subtitle">
          {{ pendingCount > 0 ? `今日还有 ${pendingCount} 项安排待完成，完成后点一下即可同步家属端` : '今日全部服药与健康打卡已完成，真棒！' }}
        </p>
      </div>
      <button type="button" class="close-btn" @click="emit('close')">返回客厅</button>
    </header>

    <div class="pillbox-toolbar">
      <button type="button" class="speak-btn" @click="readAll">🔊 语音播报今日服药提醒</button>
    </div>

    <div v-if="reminders.length" class="reminder-list">
      <button
        v-for="item in reminders"
        :key="item.id"
        type="button"
        class="reminder-row"
        :class="{ 'is-done': item.done }"
        :disabled="session.saving"
        @click="toggleItem(item.id, item.done, item.title)"
      >
        <span class="check-badge">{{ item.done ? '✓' : '' }}</span>
        <span class="time-pill">{{ item.time }}</span>
        <span class="item-title">{{ item.title }}</span>
        <span class="status-tag">{{ item.done ? '已完成' : '点我打卡' }}</span>
      </button>
    </div>

    <div v-else class="empty-tip">
      🌿 今天暂无待服药安排，记得定时喝杯温水哦！
    </div>
  </div>
</template>

<style scoped>
.pillbox-panel {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.pillbox-toolbar {
  display: flex;
  justify-content: flex-start;
}

.speak-btn {
  min-height: 52px;
  padding: 0 22px;
  border-radius: 999px;
  border: none;
  background: #2E7D60;
  color: #FFFDF8;
  font-size: 21px;
  font-weight: 700;
  cursor: pointer;
}

.reminder-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: 360px;
  overflow-y: auto;
}

.reminder-row {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px 18px;
  border-radius: 18px;
  border: 2.5px solid #DFC7A0;
  background: #FFFDF8;
  color: #3D2411;
  font-size: 22px;
  font-weight: 700;
  cursor: pointer;
  text-align: left;
  transition: all 0.2s ease;
}

.reminder-row.is-done {
  background: #EEF8F3;
  border-color: #93CEB4;
  color: #3E6B58;
}

.check-badge {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 2.5px solid #2E7D60;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 20px;
  color: #FFFDF8;
  background: transparent;
}

.reminder-row.is-done .check-badge {
  background: #2E7D60;
}

.time-pill {
  padding: 4px 12px;
  border-radius: 999px;
  background: #F8E5C5;
  color: #7D4418;
  font-size: 18px;
  flex-shrink: 0;
}

.item-title {
  flex: 1;
}

.status-tag {
  font-size: 18px;
  color: #2E7D60;
  flex-shrink: 0;
}

.empty-tip {
  padding: 28px;
  text-align: center;
  font-size: 22px;
  color: #5E432C;
  background: #FFFDF8;
  border-radius: 18px;
  border: 2px dashed #DFC7A0;
}
</style>
