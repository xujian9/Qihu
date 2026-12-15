<script setup lang="ts">
import { computed, ref } from 'vue'
import { agentIcon } from './agentIcons'
import EmptyState from '../common/EmptyState.vue'
import Tag from '../common/Tag.vue'
import type { Agent } from '../../types'

const props = defineProps<{ agents: Agent[]; participants?: readonly string[] }>()
const selected = ref('coordinator')
const coordinator = computed(() => props.agents.find((agent) => agent.id === 'coordinator'))
const specialists = computed(() => props.agents.filter((agent) => agent.id !== 'coordinator'))
const role = computed(() => props.agents.find((agent) => agent.id === selected.value) || coordinator.value)
const participates = (id: string) => props.participants?.includes(id) ?? false
</script>

<template>
  <div v-if="coordinator" class="agent-topology">
    <button class="topology-node topology-hub" type="button" :aria-pressed="role?.id === coordinator.id"
      :class="{ 'in-trace': participates(coordinator.id) }" @click="selected = coordinator.id">
      <span class="icon-box"><component :is="agentIcon(coordinator.id)" :size="20" aria-hidden="true" /></span>
      <span><strong>{{ coordinator.name }}</strong><small>{{ coordinator.role }}</small></span>
    </button>
    <div v-if="specialists.length" class="topology-specialists">
      <button v-for="agent in specialists" :key="agent.id" class="topology-node" type="button" :aria-pressed="role?.id === agent.id"
        :class="{ 'in-trace': participates(agent.id) }" @click="selected = agent.id">
        <span class="icon-box"><component :is="agentIcon(agent.id)" :size="18" aria-hidden="true" /></span>
        <span><strong>{{ agent.name }}</strong><small>{{ agent.tool }}</small></span>
      </button>
    </div>
    <div v-if="role" class="agent-role-detail" aria-live="polite">
      <strong>{{ role.name }}</strong><span>{{ role.role }}</span>
      <Tag v-if="participants" :tone="participates(role.id) ? 'info' : 'neutral'">{{ participates(role.id) ? '参与所选任务' : '未参与所选任务' }}</Tag>
    </div>
  </div>
  <EmptyState v-else title="暂无主控角色配置" />
</template>
