<script setup lang="ts">
import { ElDialog } from 'element-plus'
defineProps<{ title: string; busy?: boolean; submit?: string }>()
const emit = defineEmits<{ close: []; submit: [] }>()
</script>
<template>
  <ElDialog :model-value="true" :title="title" width="min(560px, calc(100% - 32px))" append-to-body :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" @update:model-value="emit('close')">
    <form class="form" :aria-busy="busy || undefined" @submit.prevent="!busy && emit('submit')">
      <slot />
      <div class="dialog-actions"><button type="button" class="btn secondary" :disabled="busy" @click="emit('close')">{{ submit ? '取消' : '关闭' }}</button><button v-if="submit" class="btn primary" :disabled="busy">{{ busy ? '处理中…' : submit }}</button></div>
    </form>
  </ElDialog>
</template>
