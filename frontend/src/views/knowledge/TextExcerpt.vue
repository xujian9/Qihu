<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ text: string; term?: string }>()
const parts = computed(() => {
  if (!props.term) return [props.text]
  const escaped = props.term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return props.text.split(new RegExp('(' + escaped + ')', 'giu'))
})
</script>

<template>
  <p class="text-excerpt"><template v-for="(part, index) in parts" :key="index"><mark v-if="index % 2">{{ part }}</mark><template v-else>{{ part }}</template></template></p>
</template>
