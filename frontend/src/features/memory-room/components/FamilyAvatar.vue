<script setup lang="ts">
import type { FamilyMember } from '../data/mockFamily'

defineProps<{
  member: FamilyMember
  size?: number
}>()
</script>

<template>
  <svg
    :width="size ?? 68"
    :height="size ?? 68"
    viewBox="0 0 100 100"
    class="family-avatar"
    aria-hidden="true"
  >
    <circle cx="50" cy="50" r="48" :fill="member.avatarBg" />
    <!-- Shoulders -->
    <path
      d="M18 96 C20 72, 34 66, 50 66 C66 66, 80 72, 82 96 Z"
      :fill="member.shirtColor"
    />
    <!-- Collar -->
    <path d="M40 66 Q50 76 60 66" fill="#FFF7EB" />
    <!-- Back hair -->
    <ellipse
      v-if="member.id === 'daughter'"
      cx="50"
      cy="44"
      rx="26"
      ry="27"
      :fill="member.hairColor"
    />
    <g v-if="member.id === 'granddaughter'">
      <circle cx="24" cy="44" r="11" :fill="member.hairColor" />
      <circle cx="76" cy="44" r="11" :fill="member.hairColor" />
      <circle cx="30" cy="36" r="4" fill="#E06055" />
      <circle cx="70" cy="36" r="4" fill="#E06055" />
    </g>
    <!-- Face -->
    <circle cx="50" cy="44" r="22" fill="#FCE0C6" />
    <!-- Cap or top hair -->
    <g v-if="member.id === 'grandson'">
      <path d="M28 38 A22 22 0 0 1 72 38 Z" fill="#3F7D6E" />
      <ellipse cx="56" cy="38" rx="24" ry="5" fill="#2D5E52" />
    </g>
    <path
      v-else
      d="M28 40 A22 22 0 0 1 72 40 Q54 32 28 40 Z"
      :fill="member.hairColor"
    />
    <!-- Cheeks -->
    <ellipse cx="39" cy="49" rx="4.5" ry="2.8" fill="rgba(240,128,114,0.42)" />
    <ellipse cx="61" cy="49" rx="4.5" ry="2.8" fill="rgba(240,128,114,0.42)" />
    <!-- Smiling eyes -->
    <path d="M38 43 Q42 39 46 43" fill="none" stroke="#36261E" stroke-width="2.6" stroke-linecap="round" />
    <path d="M54 43 Q58 39 62 43" fill="none" stroke="#36261E" stroke-width="2.6" stroke-linecap="round" />
    <!-- Glasses for daughter -->
    <g v-if="member.id === 'daughter'" fill="none" stroke="#6E4A2E" stroke-width="2">
      <circle cx="42" cy="43" r="6.5" />
      <circle cx="58" cy="43" r="6.5" />
      <line x1="48.5" y1="43" x2="51.5" y2="43" />
    </g>
    <!-- Warm smile -->
    <path d="M44 52 Q50 58 56 52" fill="none" stroke="#A84B3C" stroke-width="2.6" stroke-linecap="round" />
  </svg>
</template>

<style scoped>
.family-avatar {
  flex-shrink: 0;
  border-radius: 50%;
  box-shadow: 0 4px 10px rgba(92, 58, 28, 0.14);
}
</style>
