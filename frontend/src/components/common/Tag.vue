<script setup lang="ts">
withDefaults(defineProps<{ tone?: 'neutral' | 'ok' | 'warn' | 'risk' | 'info'; dot?: boolean }>(), { tone: 'neutral' })
</script>
<template><span class="tag" :class="'tag-' + tone"><span v-if="dot" class="tag-dot" aria-hidden="true"></span><slot /></span></template>
