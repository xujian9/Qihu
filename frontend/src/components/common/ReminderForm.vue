<script setup lang="ts">
import { reactive } from 'vue'
import { Activity, CalendarDays, Coffee, Utensils } from 'lucide-vue-next'
import Modal from './Modal.vue'
import { useSession } from '../../stores/session'
import type { ReminderKind } from '../../types'

const emit = defineEmits<{ close: [] }>()
const session = useSession()
const draft = reactive({ title: '', time: '14:00', kind: '日程' as ReminderKind })

const kinds: Array<{ value: ReminderKind; label: string; icon: typeof Coffee }> = [
  { value: '饮水', label: '饮水', icon: Coffee },
  { value: '用餐', label: '用餐', icon: Utensils },
  { value: '活动', label: '活动', icon: Activity },
  { value: '日程', label: '日程', icon: CalendarDays },
]

const quickTimes = [
  { label: '晨间 08:00', value: '08:00' },
  { label: '上午 10:00', value: '10:00' },
  { label: '午间 12:00', value: '12:00' },
  { label: '下午 16:00', value: '16:00' },
  { label: '睡前 20:30', value: '20:30' },
]

async function save() {
  if (await session.change({ type: 'reminder.add', value: { ...draft } }, '提醒已添加，老人端可查看')) emit('close')
}
</script>

<template>
  <Modal title="添加生活提醒" submit="保存提醒" :busy="session.saving" @close="emit('close')" @submit="save">
    <div class="reminder-kind-group" role="radiogroup" aria-label="提醒类型">
      <button
        v-for="item in kinds"
        :key="item.value"
        type="button"
        class="reminder-kind-btn"
        :class="{ 'is-active': draft.kind === item.value }"
        @click="draft.kind = item.value"
      >
        <component :is="item.icon" :size="16" aria-hidden="true" />
        <span>{{ item.label }}</span>
      </button>
    </div>

    <label>
      提醒内容
      <input v-model="draft.title" required maxlength="60" placeholder="例如：下午喝一杯温水" />
    </label>

    <div class="stack" style="gap: 10px">
      <label>
        提醒时间
        <input v-model="draft.time" type="time" required />
      </label>
      <div class="quick-time-pills" aria-label="常用时间快捷选择">
        <button
          v-for="slot in quickTimes"
          :key="slot.value"
          type="button"
          class="quick-time-pill"
          :class="{ 'is-active': draft.time === slot.value }"
          @click="draft.time = slot.value"
        >
          {{ slot.label }}
        </button>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.reminder-kind-group { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.reminder-kind-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 42px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--subtle);
  font-size: 13px;
  font-weight: 620;
  transition: background 150ms, border-color 150ms, color 150ms;
}
.reminder-kind-btn:hover { border-color: var(--line-strong); color: var(--ink); }
.reminder-kind-btn.is-active { background: var(--ink); border-color: var(--ink); color: var(--surface); }

.quick-time-pills { display: flex; flex-wrap: wrap; gap: 6px; }
.quick-time-pill {
  padding: 5px 10px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  transition: background 150ms, color 150ms, border-color 150ms;
}
.quick-time-pill:hover { border-color: var(--line-strong); color: var(--ink); }
.quick-time-pill.is-active { background: var(--ink); border-color: var(--ink); color: var(--surface); }
</style>
