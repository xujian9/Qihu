<script setup lang="ts">
import { computed } from 'vue'
import { describePerception, type TurnPerception } from '../../domain/perception'

const props = defineProps<{ context?: TurnPerception; showText?: boolean }>()
const summary = computed(() => describePerception(props.context, props.showText))
</script>

<template>
  <details v-if="summary.entries.length || summary.tasks.length" class="perception-summary">
    <summary>本轮处理</summary>
    <p v-if="summary.risk">{{ summary.risk }}</p>
    <p v-if="context?.fusion?.status === 'conflict'">语音描述与画面判断不同，请再核对。</p>
    <p v-else-if="context?.fusion?.status === 'consistent'">语音描述与画面颜色判断一致。</p>
    <ul v-if="summary.entries.length">
      <li v-for="entry in summary.entries" :key="entry.id">{{ entry.source }}：{{ entry.status }}</li>
    </ul>
    <ul v-if="summary.tasks.length" aria-label="交付的任务">
      <li v-for="task in summary.tasks" :key="task.id">
        <strong>{{ task.label }}：{{ task.status }}</strong>
        <div v-if="task.requestedBy">提出方式：{{ task.requestedBy }}</div>
        <div v-if="task.observedVia">画面依据：{{ task.observedVia }}</div>
        <div v-if="task.comparedVia">核对来源：{{ task.comparedVia }}</div>
        <div v-if="task.evidenceCount">可查阅 {{ task.evidenceCount }} 条依据</div>
        <div v-if="task.planCount">已读取 {{ task.planCount }} 项安排</div>
      </li>
    </ul>
  </details>
</template>

<style scoped>
.perception-summary { margin-block: 0.5rem; font-size: 0.9em; }
.perception-summary summary { cursor: pointer; padding-block: 0.4rem; }
.perception-summary ul { padding-inline-start: 1.25em; }
</style>
