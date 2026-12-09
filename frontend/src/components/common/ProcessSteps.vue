<script setup lang="ts">
import { Check, CircleAlert, LoaderCircle } from 'lucide-vue-next'
import ProgressTrack from './ProgressTrack.vue'

defineProps<{
  label: string
  steps: readonly string[]
  completed: number
  active?: number
  failed?: number
}>()
</script>

<template>
  <section class="process" :aria-label="label">
    <ProgressTrack :label="label + '进度'" :value="completed" :max="steps.length" :value-text="'已完成 ' + completed + ' / ' + steps.length + ' 步'" />
    <ol class="process-steps">
      <li v-for="(step, index) in steps" :key="step"
        :class="{ 'step-complete': index < completed, 'step-active': index === active, 'step-failed': index === failed }"
        :aria-current="index === active || index === failed ? 'step' : undefined">
        <span class="process-mark" aria-hidden="true"><Check v-if="index < completed" :size="13" /><CircleAlert v-else-if="index === failed" :size="13" /><LoaderCircle v-else-if="index === active" class="feedback-spin" :size="13" /><span v-else></span></span>
        <span><strong>{{ step }}</strong><small>{{ index < completed ? '已完成' : index === failed ? '失败' : index === active ? '进行中' : '等待中' }}</small></span>
      </li>
    </ol>
  </section>
</template>
