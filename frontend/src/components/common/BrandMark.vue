<script setup lang="ts">
import { useId } from 'vue'

withDefaults(defineProps<{ size?: number }>(), { size: 22 })
const gradId = useId()
</script>

<template>
  <svg :viewBox="'0 0 32 32'" :width="size" :height="size" fill="none" aria-hidden="true">
    <defs>
      <linearGradient :id="gradId" x1="11" y1="11" x2="21" y2="23" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stop-color="#f7ca82" />
        <stop offset="100%" stop-color="#e77355" />
      </linearGradient>
    </defs>
    <!-- Architectural Sanctuary Arch (栖 · 檐下庇护) -->
    <path
      d="M6.5 22.5V15.4C6.5 10.1 10.75 6 16 6s9.5 4.1 9.5 9.4v7.1"
      stroke="currentColor"
      stroke-width="2.5"
      stroke-linecap="round"
    />
    <!-- Embracing Care Cradle / Acoustic Wave (护 · 温柔托举与语音陪伴) -->
    <path
      d="M10.8 22.2c1.45 2.05 3.3 3.1 5.2 3.1s3.75-1.05 5.2-3.1"
      stroke="currentColor"
      stroke-width="2.35"
      stroke-linecap="round"
      opacity="0.88"
    />
    <!-- Luminous Warm Core (守心暖光) -->
    <circle cx="16" cy="15.8" r="3.9" :fill="`url(#${gradId})`" />
  </svg>
</template>
