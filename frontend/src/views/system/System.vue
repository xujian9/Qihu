<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Download, LockKeyhole, Settings2, ShieldCheck, Trash2 } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import PageHeader from '../../components/common/PageHeader.vue'
import Panel from '../../components/common/Panel.vue'
import Tag from '../../components/common/Tag.vue'
import Modal from '../../components/common/Modal.vue'
import ListControls from '../../components/common/ListControls.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import Pager from '../../components/common/Pager.vue'
import { useList } from '../../composables/list'
import { useSession } from '../../stores/session'
import type { Role } from '../../types'

const session = useSession()
const route = useRoute()
const data = computed(() => session.data!)
const audit = computed(() => data.value.audit)
const admin = computed(() => session.account?.role === 'admin')
const retention = ref(data.value.preferences.retainDays)
const maintenance = ref(data.value.preferences.maintenance)
const changing = ref<Role>()
const deleting = ref(false)
const { query, filter, descending, page, pages, rows, count } = useList(audit, { haystack: (item) => item.actor + item.action, sort: (item) => item.time, size: 8 })
const title = computed(() => String(route.meta.title))
const names: Record<Role, string> = { elder: '老人', family: '家属', admin: '管理员' }
watch(data, (value) => { retention.value = value.preferences.retainDays; maintenance.value = value.preferences.maintenance })

async function toggle() {
  if (changing.value && await session.change({ type: 'user.toggle', id: changing.value }, '演示登录状态已更新')) changing.value = undefined
}
async function deletion() {
  if (await session.change({ type: 'preferences', value: { deletionRequested: true } }, '删除请求已登记')) deleting.value = false
}
function exportData() {
  const { person, contacts, memories, reminders, preferences } = data.value
  const url = URL.createObjectURL(new Blob([JSON.stringify({ person, contacts, memories, reminders, preferences }, null, 2)], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'qihu-home-demo.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
</script>

<template>
  <div class="stack">
    <PageHeader :title="title" :description="title === '账号管理' ? '控制本机各演示身份的登录状态。' : title === '操作日志' ? '查看工作台中的关键操作与审计记录。' : '管理数据保留策略、个人资料导出与隐私合规选项。'" />

    <Panel v-if="title === '账号管理'" title="演示账号">
      <div v-for="item in data.users" :key="item.id" class="record"><span class="avatar">{{ item.name.slice(0, 1) }}</span><div class="record-main"><strong>{{ item.name }}</strong><p>{{ names[item.id] }}</p></div><Tag :tone="item.enabled ? 'ok' : 'neutral'">{{ item.enabled ? '已启用' : '已停用' }}</Tag><button v-if="item.id !== 'admin'" class="link-text" @click="changing = item.id">{{ item.enabled ? '停用' : '启用' }}</button></div>
    </Panel>

    <Panel v-else-if="title === '操作日志'" title="操作记录">
      <ListControls v-model:query="query" v-model:filter="filter" v-model:descending="descending" sortable />
      <div v-for="item in rows" :key="item.id" class="record"><div class="record-main"><strong>{{ item.action }}</strong><p>操作者 · {{ item.actor }}</p></div><time class="muted">{{ item.time }}</time></div>
      <EmptyState v-if="!rows.length" title="没有匹配的操作记录" />
      <Pager v-model="page" :count="count" :pages="pages" />
    </Panel>

    <div v-else class="two-col">
      <Panel title="数据保留与导出" description="控制本机记录的保留天数，随时导出完整家庭档案副本。">
        <template #actions><span class="icon-box"><LockKeyhole :size="18" /></span></template>
        <form class="form" @submit.prevent="session.change({ type: 'preferences', value: { retainDays: retention } }, '演示保留期已更新')">
          <label>
            记录保留期（天）
            <div class="retention-row">
              <input v-model.number="retention" type="range" min="7" max="365" class="retention-slider" aria-label="记录保留天数滑块" />
              <input v-model.number="retention" type="number" min="1" max="365" required class="retention-num" />
            </div>
          </label>
          <div><button class="btn primary small" :disabled="session.saving">保存保留策略</button></div>
        </form>

        <div class="privacy-actions">
          <div class="privacy-action-card">
            <div>
              <strong>导出家庭照护资料</strong>
              <p>下载 JSON 格式的老人档案、联系人、已核实记忆与日程副本。</p>
            </div>
            <button type="button" class="btn secondary small" @click="exportData"><Download :size="15" /> 导出资料</button>
          </div>
          <div class="privacy-action-card is-danger">
            <div>
              <strong>申请删除全部资料</strong>
              <p>登记账号与家庭照护数据的删除请求。</p>
            </div>
            <button v-if="!data.preferences.deletionRequested" type="button" class="btn secondary small danger-link" @click="deleting = true"><Trash2 :size="15" /> 申请删除</button>
            <Tag v-else tone="info" dot>删除请求已登记</Tag>
          </div>
        </div>
      </Panel>

      <Panel :title="admin ? '系统配置' : '隐私边界说明'" description="所有涉及老人隐私的记忆、照片与声音均遵循最小授权原则。">
        <template #actions><span class="icon-box ok"><ShieldCheck v-if="!admin" :size="18" /><Settings2 v-else :size="18" /></span></template>
        <div class="stack">
          <p class="inline-notice">录音和样例资料保存在当前浏览器。本页保留期与删除请求用于流程演示与隐私自查。</p>
          <dl class="kv-list">
            <div><dt>记忆可见性</dt><dd>仅展示老人确认并分享的条目</dd></div>
            <div><dt>声音合成合规</dt><dd>需声音本人显式授权与有效期约束</dd></div>
            <div><dt>照片展示控制</dt><dd>需家属逐张核对后方可展示于老人端</dd></div>
          </dl>
          <form v-if="admin" class="form" @submit.prevent="session.change({ type: 'preferences', value: { maintenance } }, '系统配置已更新')">
            <label class="check"><input v-model="maintenance" type="checkbox" /> 标记演示系统为维护中</label>
            <div><button class="btn primary small" :disabled="session.saving">保存配置</button></div>
          </form>
        </div>
      </Panel>
    </div>

    <Modal v-if="changing" title="更改演示账号状态" submit="确认修改" :busy="session.saving" @close="changing = undefined" @submit="toggle"><p>更新后，{{ names[changing] }}身份的本机登录权限会发生变化。</p></Modal>
    <Modal v-if="deleting" title="申请删除资料" submit="登记申请" :busy="session.saving" @close="deleting = false" @submit="deletion"><p>在本机登记一条演示请求，真实数据删除服务待接入。</p></Modal>
  </div>
</template>

<style scoped>
.retention-row { display: flex; align-items: center; gap: 12px; }
.retention-slider { flex: 1; }
.retention-num { width: 92px !important; text-align: center; font-variant-numeric: tabular-nums; }
.privacy-actions { display: grid; gap: 10px; margin-top: 20px; padding-top: 18px; border-top: 1px solid var(--line); }
.privacy-action-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
}
.privacy-action-card strong { display: block; font-size: 14px; font-weight: 660; }
.privacy-action-card p { color: var(--muted); font-size: 12.5px; margin-top: 2px; }
</style>
