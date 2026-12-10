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

const curvePaths = computed(() => {
  const count = specialists.value.length
  if (!count) return []
  return specialists.value.map((agent, idx) => {
    const endX = ((idx + 0.5) / count) * 1000
    const d = `M 500 0 C 500 34, ${endX} 26, ${endX} 62`
    return {
      id: agent.id,
      d,
      endX,
      active: participates(agent.id) && (participates('coordinator') || !props.participants?.length),
    }
  })
})
</script>

<template>
  <div v-if="coordinator" class="agent-topology">
    <button
      class="topology-node topology-hub"
      type="button"
      :aria-pressed="role?.id === coordinator.id"
      :class="{ 'in-trace': participates(coordinator.id) }"
      @click="selected = coordinator.id"
    >
      <span class="topology-pulse" aria-hidden="true" />
      <span class="icon-box"><component :is="agentIcon(coordinator.id)" :size="20" aria-hidden="true" /></span>
      <span><strong>{{ coordinator.name }}</strong><small>{{ coordinator.role }}</small></span>
    </button>

    <svg
      v-if="curvePaths.length"
      class="topology-svg"
      viewBox="0 0 1000 62"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="topo-flow-grad" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stop-color="var(--accent)" />
          <stop offset="100%" stop-color="var(--warm)" />
        </linearGradient>
      </defs>
      <path
        v-for="curve in curvePaths"
        :key="'base-' + curve.id"
        :d="curve.d"
        class="topology-wire"
        :class="{ 'is-active': curve.active }"
      />
      <path
        v-for="curve in curvePaths.filter((c) => c.active)"
        :key="'flow-' + curve.id"
        :d="curve.d"
        class="topology-wire-flow"
      />
      <circle
        v-for="curve in curvePaths"
        :key="'dot-' + curve.id"
        :cx="curve.endX"
        cy="60"
        :r="curve.active ? 4.5 : 3"
        class="topology-wire-dot"
        :class="{ 'is-active': curve.active }"
      />
      <circle cx="500" cy="2" r="4.5" class="topology-wire-dot is-active" />
    </svg>

    <div v-if="specialists.length" class="topology-specialists">
      <button
        v-for="agent in specialists"
        :key="agent.id"
        class="topology-node topology-specialist"
        type="button"
        :aria-pressed="role?.id === agent.id"
        :class="{ 'in-trace': participates(agent.id) }"
        @click="selected = agent.id"
      >
        <span class="icon-box"><component :is="agentIcon(agent.id)" :size="18" aria-hidden="true" /></span>
        <span class="topology-copy">
          <strong>{{ agent.name }}</strong>
          <small>{{ agent.tool }}</small>
        </span>
        <span v-if="participates(agent.id)" class="topology-active-dot" aria-hidden="true" />
      </button>
    </div>

    <div v-if="role" class="agent-role-detail" aria-live="polite">
      <span class="icon-box"><component :is="agentIcon(role.id)" :size="15" aria-hidden="true" /></span>
      <strong>{{ role.name }}</strong>
      <span>{{ role.role }}</span>
      <Tag v-if="participants" :tone="participates(role.id) ? 'ok' : 'neutral'" :dot="participates(role.id)">
        {{ participates(role.id) ? '已参与当前协同路由' : '待命 · 未参与本轮任务' }}
      </Tag>
    </div>
  </div>
  <EmptyState v-else title="暂无主控角色配置" />
</template>
