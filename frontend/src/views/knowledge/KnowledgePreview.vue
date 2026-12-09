<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowUpRight, ChevronLeft, ChevronRight, FileText } from 'lucide-vue-next'
import Modal from '../../components/common/Modal.vue'
import Tag from '../../components/common/Tag.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import TextExcerpt from './TextExcerpt.vue'
import { isProfessionalSource } from '../../domain/knowledge'
import type { DocumentEntry, RetrievalHit } from '../../types'

const props = defineProps<{ document?: DocumentEntry; result?: RetrievalHit; term?: string }>()
defineEmits<{ close: [] }>()
const order = ref(props.result?.order ?? 1)
const total = computed(() => props.document?.chunks.length ?? 0)
const excerpt = computed(() => props.document?.chunks[order.value - 1] ?? props.result?.text)
</script>

<template>
  <Modal :title="result ? '检索来源' : '文档分块预览'" @close="$emit('close')">
    <div class="rag-source-head"><span class="icon-box"><FileText :size="20" /></span><div><strong>{{ document?.name || result?.name }}</strong><p v-if="document">{{ document.category }} · {{ document.updated }}</p></div><Tag v-if="document" :tone="document.review === '已通过' ? 'ok' : 'warn'">{{ document.review }}</Tag></div>
    <div v-if="document" class="surface-block"><span>来源 · {{ document.source.name }}</span><a v-if="isProfessionalSource(document.source)" class="link-text justify-self-start" :href="document.source.url" target="_blank" rel="noopener noreferrer">打开原始发布页 <ArrowUpRight :size="15" /></a><small v-if="document.reviewer" class="muted">审核人 · {{ document.reviewer }}</small><p v-if="document.reviewNote">{{ document.reviewNote }}</p></div>
    <div v-if="total" class="rag-chunk-nav">
      <button type="button" class="icon-btn" aria-label="上一段" :disabled="order <= 1" @click="order--"><ChevronLeft :size="19" /></button>
      <label>原文片段<select v-model.number="order" aria-label="跳到原文片段"><option v-for="index in total" :key="index" :value="index">第 {{ index }} / {{ total }} 段</option></select></label>
      <button type="button" class="icon-btn" aria-label="下一段" :disabled="order >= total" @click="order++"><ChevronRight :size="19" /></button>
    </div>
    <p v-else-if="result" class="muted">检索返回片段 · 第 {{ result.order }} 段</p>
    <div v-if="excerpt" class="surface-block rag-excerpt" aria-live="polite"><TextExcerpt :text="excerpt" :term="term" /></div>
    <EmptyState v-else title="文档暂无可预览的片段" />
  </Modal>
</template>
