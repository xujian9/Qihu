<script setup lang="ts">
import { computed } from 'vue'
import { Search, ArrowDownWideNarrow, X } from 'lucide-vue-next'
import SegmentedControl from './SegmentedControl.vue'
const props = defineProps<{ filters?: string[]; placeholder?: string; sortable?: boolean; stateCounts?: Record<string, number> }>()
const query = defineModel<string>('query', { required: true })
const filter = defineModel<string>('filter', { required: true })
const descending = defineModel<boolean>('descending', { required: true })
const options = computed(() => [
  { value: '', label: '全部', count: props.stateCounts?.[''] },
  ...(props.filters || []).map((state) => ({ value: state, label: state, count: props.stateCounts?.[state] })),
])
</script>
<template>
  <div class="list-controls">
    <label class="search-box">
      <Search :size="16" />
      <input v-model="query" type="search" :aria-label="placeholder || '搜索列表'" :placeholder="placeholder || '搜索列表'" />
      <button v-if="query" type="button" class="search-clear" aria-label="清空搜索" @click="query = ''"><X :size="14" /></button>
    </label>
    <SegmentedControl v-if="filters?.length && filters.length <= 2" v-model="filter" label="筛选状态" :options="options" />
    <select v-else-if="filters?.length" v-model="filter" class="select-sm" aria-label="筛选状态"><option value="">全部状态</option><option v-for="item in filters" :key="item">{{ item }}</option></select>
    <slot />
    <button v-if="sortable" class="btn secondary small" :aria-pressed="descending" @click="descending = !descending"><ArrowDownWideNarrow :size="16" /> {{ descending ? '降序' : '升序' }}</button>
  </div>
</template>
