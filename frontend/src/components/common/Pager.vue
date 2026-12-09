<script setup lang="ts">
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
defineProps<{ count: number; pages: number }>()
const page = defineModel<number>({ required: true })
</script>
<template>
  <div class="pager"><span>共 {{ count }} 条</span><div><button class="icon-btn" aria-label="上一页" :disabled="page <= 1" @click="page--"><ChevronLeft :size="18" /></button><span>{{ page }} / {{ pages }}</span><button class="icon-btn" aria-label="下一页" :disabled="page >= pages" @click="page++"><ChevronRight :size="18" /></button></div></div>
</template>
