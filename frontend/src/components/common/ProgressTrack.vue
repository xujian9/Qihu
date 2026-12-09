<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ label: string; value: number; max: number; valueText?: string }>()
const limit = computed(() => Math.max(1, props.max))
const position = computed(() => Math.max(0, Math.min(props.value, limit.value)))
</script>

<template>
  <div class="progress-track" role="progressbar" :aria-label="label" :aria-valuenow="position" aria-valuemin="0" :aria-valuemax="limit" :aria-valuetext="valueText">
    <span :style="{ transform: 'scaleX(' + position / limit + ')' }"></span>
  </div>
</template>
