<script setup lang="ts">
import { memoryDate, type TextTurn, type TurnEvidence } from '../../api/personalMemory'

defineProps<{ evidence: TurnEvidence[]; labeled?: boolean; explanations?: TextTurn['professional_explanations'] }>()
</script>

<template>
  <ul v-if="evidence.length" class="elder-evidence" aria-label="回答来源">
    <li v-for="entry in evidence" :key="entry.id">
      <template v-if="labeled">
        <span class="companion-source-label" :class="entry.kind">{{ entry.kind === 'personal' ? '个人记忆' : '专业资料' }}</span>
        <strong>{{ entry.title }}</strong>
      </template>
      <strong v-else>{{ entry.kind === 'personal' ? '个人记忆' : '专业资料' }} · {{ entry.title }}</strong>
      <div v-for="item in explanations?.filter(({ evidence_id }) => evidence_id === entry.id)" :key="item.original_text">
        <p><strong>中文说明</strong> {{ item.text }}</p>
        <blockquote :lang="/^[\x00-\x7F]+$/.test(item.original_text) ? 'en' : undefined">{{ item.original_text }}</blockquote>
      </div>
      <details v-if="entry.text && entry.kind === 'professional'" class="evidence-original">
        <summary>展开原文</summary>
        <p>{{ entry.text }}</p>
        <small>证据编号 <span class="evidence-id">{{ entry.id }}</span></small>
      </details>
      <p v-else-if="entry.text">{{ entry.text }}</p>
      <small v-if="entry.confirmed_at">确认于 {{ memoryDate(entry.confirmed_at) }}</small>
      <a v-if="entry.source_url" :href="entry.source_url" target="_blank" rel="noopener noreferrer">
        {{ [entry.page ? '第 ' + entry.page + ' 页' : '', entry.locator, entry.file].filter(Boolean).join(' · ') || '原始来源' }}
      </a>
    </li>
  </ul>
</template>

<style scoped>
.evidence-original > summary { min-block-size: 44px; padding-block: .45rem; cursor: pointer; }
.evidence-original p, blockquote { white-space: pre-wrap; overflow-wrap: anywhere; }
.evidence-id { overflow-wrap: anywhere; }
blockquote { margin: .25rem 0 .65rem; padding-inline-start: .75rem; border-inline-start: 2px solid currentColor; }
</style>
