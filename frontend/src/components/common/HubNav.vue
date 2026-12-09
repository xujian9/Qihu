<script setup lang="ts">
import type { Component } from 'vue'
import { useRoute } from 'vue-router'

export interface HubTab {
  label: string
  to: string
  match?: string[]
  icon: Component
  count?: number
  tone?: 'warn' | 'neutral' | 'ok'
}

defineProps<{
  title: string
  tabs: HubTab[]
}>()

const route = useRoute()

function active(tab: HubTab) {
  if (route.path === tab.to) return true
  if (tab.match?.some((prefix) => route.path.startsWith(prefix))) return true
  return false
}
</script>

<template>
  <nav class="hub-nav" :aria-label="title + '子模块导航'">
    <div class="hub-nav-track">
      <RouterLink
        v-for="tab in tabs"
        :key="tab.to"
        :to="tab.to"
        class="hub-tab"
        :class="{ 'is-active': active(tab) }"
      >
        <component :is="tab.icon" :size="15" aria-hidden="true" />
        <span>{{ tab.label }}</span>
        <span v-if="tab.count" class="hub-tab-badge" :class="tab.tone ? 'tone-' + tab.tone : ''">{{ tab.count }}</span>
      </RouterLink>
    </div>
  </nav>
</template>
