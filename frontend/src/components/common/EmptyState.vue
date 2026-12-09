<script setup lang="ts">
import { Inbox } from 'lucide-vue-next'
defineProps<{ title: string; detail?: string }>()
</script>
<template><div class="empty-state"><span class="icon-box"><Inbox :size="21" /></span><strong>{{ title }}</strong><p v-if="detail">{{ detail }}</p><slot /></div></template>
