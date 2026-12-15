<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, BookHeart, CalendarDays, Check, Copy, HeartHandshake, Images, MapPin, Pencil, Phone, ShieldCheck, UserPlus } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import Panel from '../../components/common/Panel.vue'
import Modal from '../../components/common/Modal.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import Tag from '../../components/common/Tag.vue'
import { useSession } from '../../stores/session'
import { useFeedback } from '../../stores/feedback'
import { errorMessage, mockMode } from '../../api'
import { care } from '../../api/care'
import type { Contact, Person } from '../../types'

const session = useSession()
const feedback = useFeedback()
const route = useRoute()
const data = computed(() => session.data!)
const verified = computed(() => data.value.memories.filter((item) => item.status === '已核实'))
const pendingAlerts = computed(() => data.value.alerts.filter((item) => item.status === '待确认').length)
const preferenceTags = computed(() =>
  (data.value.person.preferences || '')
    .split(/[、，,；;。]/)
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 8),
)
const editing = ref(false)
const person = ref<Person>()
const contacts = ref<Contact[]>([])
const validProfile = computed(() => route.params.id === 'lin' || (!mockMode && route.params.id === session.account?.elderId))
const invite = ref<{ item: Contact; permission: 'self' | 'viewer' | 'manager'; token: string }>()
const inviteError = ref('')
const inviting = ref(false)
const copied = ref(false)
const addingContact = ref(false)
const newContact = ref({ name: '', relation: '本人', phone: '' })
const contactError = ref('')
const savingContact = ref(false)

async function createContact() {
  if (!session.account || !newContact.value.name.trim() || !newContact.value.relation.trim()) return
  savingContact.value = true
  contactError.value = ''
  try {
    await care.addContact(session.account, {
      name: newContact.value.name.trim(),
      relation: newContact.value.relation.trim(),
      phone: newContact.value.phone.trim() || undefined,
    })
    addingContact.value = false
    newContact.value = { name: '', relation: '本人', phone: '' }
    await session.load()
    feedback.show({ kind: 'success', title: '家庭联系人已添加，可点击「邀请」生成绑定码' })
  } catch (error) {
    contactError.value = errorMessage(error)
  } finally {
    savingContact.value = false
  }
}

function edit() {
  person.value = { ...data.value.person }
  contacts.value = data.value.contacts.filter((item) => mockMode || item.permission === 'contact').map((item) => ({ ...item }))
  editing.value = true
}

async function generateInvite() {
  if (!invite.value || !session.account) return
  inviting.value = true
  inviteError.value = ''
  try { invite.value.token = await care.invite(session.account, invite.value.item.id, invite.value.permission) }
  catch (error) { inviteError.value = errorMessage(error) }
  finally { inviting.value = false }
}

async function copyInvite() {
  if (!invite.value?.token) return
  try {
    await navigator.clipboard.writeText(invite.value.token)
    copied.value = true
    feedback.show({ kind: 'success', title: '邀请码已复制' })
    setTimeout(() => { copied.value = false }, 2000)
  } catch {
    feedback.show({ kind: 'error', title: '复制失败，请手动选中复制' })
  }
}

async function save() {
  if (person.value && await session.change({ type: 'profile', person: { ...person.value }, contacts: contacts.value.map((item) => ({ ...item })) }, '老人档案已更新')) editing.value = false
}
</script>

<template>
  <div class="profile-page">
    <Panel v-if="!validProfile">
      <EmptyState title="没有找到该档案">
        <RouterLink to="/family/elders/lin" class="btn secondary">打开当前档案</RouterLink>
      </EmptyState>
    </Panel>

    <div v-else class="stack">
      <!-- Editorial Profile Hero Card -->
      <section class="profile-hero">
        <div class="profile-hero-main">
          <span class="profile-avatar" aria-hidden="true">{{ data.person.name.slice(0, 1) }}</span>
          <div class="profile-identity">
            <div class="profile-title-row">
              <h1>{{ data.person.name }}</h1>
              <Tag tone="ok" dot><MapPin :size="12" /> 居家照护</Tag>
              <Tag v-if="pendingAlerts" tone="warn" dot>{{ pendingAlerts }} 项待核实预警</Tag>
            </div>
            <p class="profile-sub">{{ data.person.age === null ? '年龄待补充' : `${data.person.age} 岁` }} · {{ data.person.home }} · 共 {{ data.contacts.length }} 位家庭联系人 · {{ verified.length }} 条已核实记忆</p>
            <div v-if="preferenceTags.length" class="profile-chips" aria-label="日常偏好标签">
              <span v-for="tag in preferenceTags" :key="tag" class="profile-chip"><HeartHandshake :size="12" />{{ tag }}</span>
            </div>
          </div>
        </div>
        <div class="profile-hero-actions">
          <RouterLink v-if="session.account?.role === 'family'" class="btn secondary" to="/family/album"><Images :size="16" />家庭相册</RouterLink>
          <button class="btn primary" @click="edit"><Pencil :size="16" />编辑档案</button>
        </div>
      </section>

      <!-- Main Asymmetric Layout -->
      <div class="dashboard-grid profile-grid">
        <div class="stack">
          <Panel title="日常照护计划" description="家属确认的日常作息与陪伴重点">
            <template #actions>
              <RouterLink to="/family/reminders" class="link-text">生活提醒 <ArrowRight :size="15" /></RouterLink>
            </template>
            <div class="profile-plan-box">
              <span class="icon-box"><CalendarDays :size="18" /></span>
              <p>{{ data.person.plan || '暂未填写日常照护计划，可点击右上角编辑档案补充。' }}</p>
            </div>
          </Panel>

          <Panel title="已核实的家庭信息" :description="`共 ${verified.length} 条已确认内容，用于 AI 陪伴与老人端展示`">
            <template #actions>
              <RouterLink to="/family/memories" class="link-text">管理记忆 <ArrowRight :size="15" /></RouterLink>
            </template>
            <div v-if="verified.length" class="profile-memory-grid">
              <article v-for="item in verified" :key="item.id" class="profile-memory-card">
                <div class="profile-memory-head">
                  <span class="profile-memory-icon"><BookHeart :size="14" /></span>
                  <strong>{{ item.title }}</strong>
                  <Tag tone="ok">{{ item.status }}</Tag>
                </div>
                <p>{{ item.content }}</p>
              </article>
            </div>
            <EmptyState v-else title="暂无已核实的家庭信息" detail="前往长期记忆页添加并核实家庭故事与偏好。" />
          </Panel>
        </div>

        <div class="stack">
          <Panel title="家庭与紧急联系人" description="老人端可直接查看，已填号码支持一键拨号">
            <template #actions>
              <button v-if="!mockMode && session.account?.role === 'family'" type="button" class="btn secondary small" @click="contactError = ''; addingContact = true">
                <UserPlus :size="14" />新增联系人
              </button>
            </template>
            <div v-if="data.contacts.length" class="contact-list">
              <article v-for="item in data.contacts" :key="item.id" class="contact-card">
                <span class="contact-avatar" aria-hidden="true">{{ item.name.slice(0, 1) }}</span>
                <div class="contact-info">
                  <div class="contact-name-row">
                    <strong>{{ item.name }}</strong>
                    <Tag tone="neutral">{{ item.relation }}</Tag>
                  </div>
                  <p>{{ item.phone || '电话号码待填写' }}</p>
                </div>
                <div class="contact-actions">
                  <button v-if="!mockMode && item.permission === 'contact'" type="button" class="btn secondary small" @click="inviteError = ''; invite = { item, permission: 'self', token: '' }">
                    <UserPlus :size="14" />邀请
                  </button>
                  <a v-if="item.phone" :href="'tel:' + item.phone" class="btn primary small">
                    <Phone :size="14" />拨号
                  </a>
                </div>
              </article>
            </div>
            <EmptyState v-else title="暂无联系人" detail="编辑档案以添加紧急联系人。" />
          </Panel>

          <Panel title="最近照护动态" description="近期预警核实与安全记录">
            <template #actions>
              <RouterLink to="/family/alerts" class="link-text">全部记录 <ArrowRight :size="15" /></RouterLink>
            </template>
            <ol v-if="data.alerts.length" class="care-timeline">
              <li v-for="item in data.alerts.slice(0, 5)" :key="item.id">
                <span class="icon-box" :class="item.status === '已确认' ? 'ok' : 'warn'"><ShieldCheck :size="15" /></span>
                <div class="timeline-copy">
                  <small>{{ item.time }}</small>
                  <strong>{{ item.title }}</strong>
                  <p>{{ item.resolution || item.detail }}</p>
                </div>
                <Tag :tone="item.status === '已确认' ? 'ok' : 'warn'" dot>{{ item.status }}</Tag>
              </li>
            </ol>
            <EmptyState v-else title="暂无最近动态" />
          </Panel>
        </div>
      </div>
    </div>

    <Modal v-if="addingContact" title="新增家庭与绑定联系人" submit="保存联系人" :busy="savingContact" @close="addingContact = false" @submit="createContact">
      <div class="form-grid">
        <label>称呼 / 姓名<input v-model="newContact.name" required maxlength="30" placeholder="例如：林阿姨本人" /></label>
        <label>关系<input v-model="newContact.relation" required maxlength="20" placeholder="例如：本人、女儿、儿子" /></label>
      </div>
      <label>联系电话（可选）<input v-model="newContact.phone" type="tel" maxlength="25" placeholder="留空也可以生成账号绑定邀请码" /></label>
      <p v-if="contactError" class="inline-notice risk" role="alert">{{ contactError }}</p>
    </Modal>

    <Modal v-if="invite" title="绑定照护账号" :submit="invite.token ? undefined : '生成邀请码'" :busy="inviting" @close="invite = undefined" @submit="generateInvite">
      <label v-if="!invite.token">授权身份<select v-model="invite.permission"><option value="self">老人本人</option><option value="viewer">只读家属</option><option value="manager">照护家属</option></select></label>
      <div v-else class="stack">
        <label>一次性邀请码<input readonly :value="invite.token" /><small class="muted">有效期 24 小时，请交给受邀本人。</small></label>
        <div class="row"><button type="button" class="btn secondary small" @click="copyInvite"><Check v-if="copied" :size="15" /><Copy v-else :size="15" />{{ copied ? '已复制' : '复制邀请码' }}</button></div>
      </div>
      <p v-if="inviteError" class="inline-notice risk" role="alert">{{ inviteError }}</p>
    </Modal>

    <Modal v-if="editing && person" title="编辑老人档案" submit="保存档案" :busy="session.saving" @close="editing = false" @submit="save">
      <div class="form-grid"><label>称呼<input v-model="person.name" required maxlength="60" /></label><label>年龄<input v-model.number="person.age" type="number" min="1" max="130" :required="mockMode" /></label></div>
      <label>居住情况<input v-model="person.home" required maxlength="50" /></label>
      <label>日常偏好<textarea v-model="person.preferences" rows="2" maxlength="300"></textarea></label>
      <label>照护计划<textarea v-model="person.plan" rows="3" maxlength="500"></textarea></label>
      <div v-for="item in contacts" :key="item.id" class="form-grid"><label>{{ item.relation }}姓名<input v-model="item.name" maxlength="30" required /></label><label>{{ item.relation }}电话<input v-model="item.phone" type="tel" maxlength="25" placeholder="未填写" /></label></div>
    </Modal>
  </div>
</template>

<style scoped>
.profile-hero {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 18px 24px;
  padding: 24px 28px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 26px;
  box-shadow: var(--shadow);
}
.profile-hero-main { display: flex; align-items: flex-start; gap: 18px; min-width: 0; flex: 1 1 360px; }
.profile-avatar {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  flex: none;
  border-radius: 18px;
  background: linear-gradient(180deg, #252529 0%, #111113 100%);
  color: #ffffff;
  font-size: 26px;
  font-weight: 740;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.14);
}
:root.dark .profile-avatar { background: #fafafa; color: #09090b; }
.profile-identity { display: grid; gap: 7px; min-width: 0; }
.profile-title-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; }
.profile-title-row h1 { font-size: clamp(24px, 2.6vw, 32px); font-weight: 740; letter-spacing: -.03em; line-height: 1.15; }
.profile-sub { color: var(--muted); font-size: 13.5px; }
.profile-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }
.profile-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  font-size: 12px;
  font-weight: 560;
  color: var(--subtle);
}
.profile-hero-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.profile-grid { margin-top: 0; align-items: start; }

.profile-plan-box {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 16px 18px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
}
.profile-plan-box p { line-height: 1.65; color: var(--subtle); font-size: 14px; }

.profile-memory-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.profile-memory-card {
  display: grid;
  gap: 8px;
  padding: 15px 16px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  transition: border-color 160ms var(--ease-ui), background 160ms var(--ease-ui), box-shadow 160ms var(--ease-ui);
}
.profile-memory-card:hover { background: var(--surface); border-color: var(--line-strong); box-shadow: var(--shadow-soft); }
.profile-memory-head { display: flex; align-items: center; gap: 8px; }
.profile-memory-head strong { flex: 1; min-width: 0; font-size: 14px; font-weight: 680; overflow-wrap: anywhere; }
.profile-memory-icon { display: inline-grid; place-items: center; width: 26px; height: 26px; border-radius: 8px; background: var(--surface); color: var(--ink); border: 1px solid var(--line); flex: none; }
.profile-memory-card p { font-size: 13px; line-height: 1.55; color: var(--muted); }

.contact-list { display: grid; gap: 10px; }
.contact-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  border-radius: 16px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  transition: border-color 160ms var(--ease-ui), background 160ms var(--ease-ui), box-shadow 160ms var(--ease-ui);
}
.contact-card:hover { background: var(--surface); border-color: var(--line-strong); box-shadow: var(--shadow-soft); }
.contact-avatar {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: var(--surface);
  border: 1px solid var(--line-strong);
  font-weight: 700;
  font-size: 15px;
  color: var(--ink);
  flex: none;
}
.contact-info { flex: 1 1 140px; min-width: 0; }
.contact-name-row { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.contact-name-row strong { font-size: 14.5px; font-weight: 680; }
.contact-info p { color: var(--muted); font-size: 12.5px; margin-top: 2px; font-variant-numeric: tabular-nums; }
.contact-actions { display: flex; align-items: center; gap: 8px; }

@media (max-width: 720px) {
  .profile-hero { padding: 18px; }
  .profile-memory-grid { grid-template-columns: 1fr; }
}
</style>
