<script setup lang="ts">
import BrandMark from './BrandMark.vue'

defineProps<{ compact?: boolean }>()
</script>

<template>
  <span class="brand">
    <span class="brand-icon" aria-hidden="true">
      <BrandMark :size="22" />
    </span>
    <span v-if="!compact"><strong>栖护</strong><small>居家照护平台</small></span>
  </span>
</template>
