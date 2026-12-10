<script setup lang="ts">
import { ArrowRight } from 'lucide-vue-next'
import { agentIcon } from './agentIcons'
import type { Agent } from '../../types'
defineProps<{ nodes: Agent[]; selected?: string; selectedStep?: number }>()
const emit = defineEmits<{ select: [id: string]; selectStep: [index: number] }>()
</script>
<template>
  <ol class="workflow" aria-label="任务节点顺序">
    <li v-for="(node, index) in nodes" :key="index + ':' + node.id" class="workflow-step">
      <ArrowRight v-if="index > 0" :size="15" class="workflow-arrow" aria-hidden="true" />
      <button
        class="workflow-node"
        :aria-pressed="selectedStep !== undefined ? selectedStep === index : selected === node.id"
        @click="emit('select', node.id); emit('selectStep', index)"
      >
        <span class="workflow-index">{{ String(index + 1).padStart(2, '0') }}</span>
        <span class="icon-box"><component :is="agentIcon(node.id)" :size="15" /></span>
        <span class="text-left"><strong>{{ node.name }}</strong><small>{{ node.tool }}</small></span>
      </button>
    </li>
  </ol>
</template>
