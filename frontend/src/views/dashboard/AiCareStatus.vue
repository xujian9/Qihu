<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ArrowUpRight, Brain, Database, Network, Route, Sparkles } from 'lucide-vue-next'
import { agentIcon } from '../../components/ai/agentIcons'
import { isProfessionalSource, professionalCategories } from '../../domain/knowledge'
import { useSession } from '../../stores/session'
import { mockMode } from '../../api'
import { medicalKnowledge, type MedicalStatus } from '../../api/medicalKnowledge'
import type { Workspace } from '../../types'

const props = defineProps<{ data: Workspace }>()
const session = useSession()
const latest = computed(() => props.data.traces[0])
const participants = computed(() => new Set(latest.value?.steps))
const approved = computed(() => props.data.documents.filter((item) => item.review === '已通过' && professionalCategories.includes(item.category) && isProfessionalSource(item.source)))
const chunks = computed(() => approved.value.reduce((total, item) => total + item.chunks.length, 0))
const confirmed = computed(() => props.data.memories.filter((item) => item.status === '已核实').length)
const pending = computed(() => props.data.memories.filter((item) => item.status === '待核实').length)
const status = ref<MedicalStatus>()
onMounted(async () => {
  if (!mockMode) {
    try { status.value = await medicalKnowledge.status() }
    catch { /* Knowledge page has a retry action. */ }
  }
})
</script>

<template>
  <section class="ai-engine-panel" aria-label="AI 智能照护引擎状态">
    <header class="ai-engine-head">
      <div class="ai-engine-title">
        <span class="ai-engine-mark" aria-hidden="true"><Sparkles :size="16" /></span>
        <div>
          <h2>AI 智能照护引擎</h2>
          <p>多智能体协同路由 · 专业医学知识检索 · 个人长期记忆</p>
        </div>
      </div>
      <span class="ai-engine-badge"><i aria-hidden="true" /> {{ mockMode ? '演示沙盒模式' : '实时架构在线' }}</span>
    </header>

    <div class="ai-engine-grid">
      <div class="ai-engine-cell">
        <h3><Network :size="15" /> 多智能体概况</h3>
        <strong>{{ data.agents.length }} 个专职角色</strong>
        <ul class="ai-engine-pills" aria-label="智能体参与状态">
          <li v-for="agent in data.agents" :key="agent.id" :class="{ 'is-active': participants.has(agent.id) }">
            <component :is="agentIcon(agent.id)" :size="13" />{{ agent.name }}
            <span class="sr-only">（{{ participants.has(agent.id) ? '参与最近任务' : '未参与最近任务' }}）</span>
          </li>
        </ul>
        <small>{{ latest ? `最近任务唤醒 ${participants.size} 个节点` : '等待协同任务触发' }}</small>
      </div>

      <RouterLink class="ai-engine-cell is-link" :to="{ path: '/family/agents', query: latest ? { trace: latest.id } : {} }">
        <h3><Route :size="15" /> 最近协同任务 <ArrowUpRight class="ai-engine-arrow" :size="15" /></h3>
        <strong>{{ latest?.title || '暂无任务' }}</strong>
        <small v-if="latest">{{ latest.time }} · {{ latest.sample ? '模拟路由' : '任务记录' }}</small>
        <span class="ai-engine-cta">查看协作拓扑</span>
      </RouterLink>

      <RouterLink class="ai-engine-cell is-link" to="/knowledge">
        <h3><Database :size="15" /> RAG 知识检索 <ArrowUpRight class="ai-engine-arrow" :size="15" /></h3>
        <strong v-if="mockMode">{{ approved.length }} 份已审 · {{ chunks }} 片段</strong>
        <strong v-else-if="status?.status === 'ready'">{{ status.approved }} 份已审 · {{ status.chunks }} 片段</strong>
        <strong v-else>索引暂不可用</strong>
        <small v-if="session.knowledgeSearches">本次工作台 {{ session.knowledgeSearches }} 次检索 · 命中 {{ session.lastKnowledgeMatches }} 段</small>
        <small v-else>{{ mockMode ? '专业医学与照护样例库' : '专业医学资料 · 查看索引状态' }}</small>
        <span class="ai-engine-cta">进入知识库</span>
      </RouterLink>

      <RouterLink class="ai-engine-cell is-link" to="/family/memories">
        <h3><Brain :size="15" /> 个人长期记忆 <ArrowUpRight class="ai-engine-arrow" :size="15" /></h3>
        <strong>{{ confirmed }} 条已核实</strong>
        <small>{{ pending }} 条待核实 · 家庭故事与偏好</small>
        <span class="ai-engine-cta">管理家庭记忆</span>
      </RouterLink>
    </div>
  </section>
</template>

<style scoped>
.ai-engine-panel {
  position: relative;
  overflow: hidden;
  margin-top: 18px;
  padding: 24px 26px 26px;
  border-radius: 26px;
  color: var(--ink);
  background:
    radial-gradient(ellipse 44% 70% at 100% 0%, rgba(15, 92, 86, 0.075), transparent 64%),
    radial-gradient(ellipse 36% 65% at 0% 100%, rgba(201, 122, 43, 0.06), transparent 62%),
    var(--surface);
  border: 1px solid rgba(15, 92, 86, 0.14);
  box-shadow: var(--shadow), var(--glass-highlight);
}
.ai-engine-panel::before {
  content: "";
  position: absolute;
  inset: 0 12% auto 12%;
  height: 2px;
  background: linear-gradient(90deg, transparent, var(--accent), var(--warm), transparent);
  opacity: .72;
  pointer-events: none;
}
:root.dark .ai-engine-panel {
  background:
    radial-gradient(ellipse 44% 70% at 100% 0%, rgba(45, 212, 191, 0.11), transparent 64%),
    radial-gradient(ellipse 36% 65% at 0% 100%, rgba(245, 176, 86, 0.08), transparent 62%),
    var(--surface);
  border-color: rgba(45, 212, 191, 0.2);
}
.ai-engine-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}
.ai-engine-title { display: flex; align-items: center; gap: 12px; }
.ai-engine-mark {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 13px;
  background: var(--ai-glow);
  border: 0;
  color: #ffffff;
  box-shadow: var(--shadow-accent);
}
:root.dark .ai-engine-mark { color: #06211f; }
.ai-engine-title h2 { font-size: 17.5px; font-weight: 720; letter-spacing: -.018em; color: var(--ink); }
.ai-engine-title p { font-size: 12.5px; color: var(--muted); margin-top: 2px; }
.ai-engine-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 13px;
  border-radius: 999px;
  background: var(--surface-tint);
  border: 1px solid rgba(15, 92, 86, 0.16);
  font-size: 12px;
  font-weight: 640;
  color: var(--accent-ink);
}
.ai-engine-badge i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ok-ink);
  box-shadow: 0 0 0 3px var(--ok-bg);
  animation: ai-pulse 2.2s ease-in-out infinite;
}
@keyframes ai-pulse {
  0%, 100% { box-shadow: 0 0 0 3px rgba(5, 150, 105, 0.22); }
  50% { box-shadow: 0 0 0 6px rgba(5, 150, 105, 0.06); }
}

.ai-engine-grid { display: grid; grid-template-columns: minmax(0, 1.55fr) repeat(3, minmax(0, 1fr)); gap: 12px; }
.ai-engine-cell {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  padding: 16px 18px;
  border-radius: 18px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  transition: background 180ms var(--ease-ui), border-color 180ms var(--ease-ui), transform 180ms var(--ease-ui), box-shadow 180ms var(--ease-ui);
}
.ai-engine-cell.is-link:hover {
  background: var(--surface);
  border-color: rgba(15, 92, 86, 0.28);
  box-shadow: var(--shadow-hover);
  transform: translateY(-2px);
}
.ai-engine-cell h3 { display: flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 640; color: var(--muted); }
.ai-engine-cell h3 svg:first-child { color: var(--accent-ink); }
.ai-engine-arrow { margin-inline-start: auto; color: var(--muted); transition: transform 160ms, color 160ms; }
.ai-engine-cell.is-link:hover .ai-engine-arrow { color: var(--accent-ink); transform: translate(2px, -2px); }
.ai-engine-cell strong { font-size: 16px; font-weight: 720; color: var(--ink); line-height: 1.35; overflow-wrap: anywhere; }
.ai-engine-cell small { font-size: 12px; color: var(--muted); line-height: 1.45; }
.ai-engine-cta { margin-top: auto; padding-top: 4px; font-size: 12.5px; font-weight: 660; color: var(--accent-ink); }

.ai-engine-pills { display: flex; flex-wrap: wrap; gap: 5px; list-style: none; padding: 0; margin: 2px 0; }
.ai-engine-pills li {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  color: var(--subtle);
  background: var(--surface);
  border: 1px solid var(--line);
}
.ai-engine-pills li.is-active {
  background: var(--accent-gradient);
  color: #ffffff;
  border-color: transparent;
  box-shadow: 0 3px 10px -2px rgba(15, 92, 86, 0.34);
}
:root.dark .ai-engine-pills li.is-active { color: #06211f; }

@media (max-width: 1050px) {
  .ai-engine-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 620px) {
  .ai-engine-panel { padding: 18px; }
  .ai-engine-grid { grid-template-columns: 1fr; }
}
</style>
