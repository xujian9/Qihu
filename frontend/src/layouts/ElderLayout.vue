<script setup lang="ts">
import { watch } from 'vue'
import '../styles/elder.css'
import { useUi } from '../stores/ui'

const ui = useUi()
watch(
  () => ui.elderScale,
  (scale) => {
    document.documentElement.dataset.elderScale = scale
  },
  { immediate: true },
)
</script>

<template>
  <RouterView />
</template>
