<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElDialog } from 'element-plus'
import { BookHeart } from 'lucide-vue-next'
import { errorMessage } from '../../api'
import { memoryDate, personal, type PersonalRecord } from '../../api/personalMemory'
import { memoryCategories } from '../../domain/memory'
import { useSession } from '../../stores/session'
import { onMemoryInvalidation } from '../../composables/memoryEvents'

const session = useSession()
const pending = ref<PersonalRecord[]>([])
const facts = ref<PersonalRecord[]>([])
const page = ref(1)
const more = ref(false)
const loading = ref(false)
const saving = ref(false)
const busy = computed(() => loading.value || saving.value)
const problem = ref('')
const notice = ref('')
const edit = ref<PersonalRecord>()
const shares = ref<{ record: PersonalRecord; people: Awaited<ReturnType<typeof personal.relatives>>; grants: Awaited<ReturnType<typeof personal.shares>> }>()
const removal = ref<{ record: PersonalRecord; onlyRevoke: boolean }>()
const selectedCategory = ref('全部')
const cards = computed(() => {
  const all = [...pending.value, ...facts.value]
  if (selectedCategory.value === '全部') return all
  return all.filter((item) => item.category === selectedCategory.value)
})
const availableCategories = computed(() => {
  const seen = new Set<string>(['全部'])
  for (const item of [...pending.value, ...facts.value]) {
    if (item.category) seen.add(item.category)
  }
  return Array.from(seen)
})
function sourceLabel(kind?: string | null): string {
  if (kind === 'photo_story') return '照片故事'
  if (kind === 'family_statement') return '家属提供'
  if (kind === 'self_statement') return '本人对话'
  return '手动记录'
}
let mounted = true
onBeforeUnmount(() => { mounted = false })
onMemoryInvalidation((online) => {
  pending.value = []; facts.value = []; edit.value = shares.value = removal.value = undefined
  if (online) void load()
})

async function run(action: () => Promise<void>) {
  if (busy.value) return
  saving.value = true
  problem.value = ''
  notice.value = ''
  try { await action() }
  catch (error) { if (mounted) problem.value = errorMessage(error) }
  finally { saving.value = false }
}

async function load(next = page.value): Promise<void> {
  const account = session.account
  if (!account || !mounted) return
  const epoch = session.epoch
  const version = session.memoryVersion
  loading.value = true
  problem.value = ''
  try {
    const [proposals, records] = await Promise.all([
      personal.list(account, 'memory-candidates', next), personal.list(account, 'memory-facts', next),
    ])
    if (!mounted || epoch !== session.epoch || version !== session.memoryVersion || !session.memoryOnline) return
    if (next > 1 && !proposals.items.length && !records.items.length) {
      await load(next - 1)
      return
    }
    pending.value = proposals.items
    facts.value = records.items
    page.value = next
    more.value = Math.max(proposals.total, records.total) > next * 20
  } catch (error) {
    if (mounted && epoch === session.epoch) problem.value = '无法刷新记忆列表。' + errorMessage(error)
  } finally { loading.value = false }
}

function changePage(next: number) {
  if (!busy.value) void load(next)
}

async function update(action: () => Promise<void>, message: string) {
  await run(async () => {
    await action()
    if (!mounted) return
    notice.value = message
    await load()
    if (mounted) void session.load(true)
  })
}

function openShares(record: PersonalRecord) {
  const account = session.account
  if (!account) return
  void run(async () => {
    const [people, grants] = await Promise.all([personal.relatives(account), personal.shares(account, record.id)])
    shares.value = { record, people, grants }
  })
}

function toggleShare(relation: string, enabled: boolean, allowModel = false) {
  const account = session.account
  const current = shares.value
  if (!account || !current) return
  void run(async () => {
    await personal.share(account, current.record.id, relation, enabled, allowModel)
    if (!mounted || shares.value !== current) return
    notice.value = enabled ? '分享权限已更新。' : '已撤销分享。'
    try {
      current.grants = await personal.shares(account, current.record.id)
    } catch (error) {
      if (shares.value === current) shares.value = undefined
      throw new Error('分享设置已提交，暂时无法刷新。请重新打开分享设置。' + errorMessage(error))
    }
  })
}

function changeModelShare(relation: string, event: Event) {
  const field = event.target as HTMLInputElement
  const requested = field.checked
  field.checked = shares.value?.grants.model_relation_ids.includes(relation) ?? false
  toggleShare(relation, true, requested)
}

function confirm(record: PersonalRecord) {
  const account = session.account
  if (account) void update(() => personal.confirm(account, record.id), '这条记忆已确认。')
}

function save() {
  const account = session.account
  const record = edit.value
  if (!account || !record) return
  void update(async () => {
    await personal.edit(account, record, { title: record.title, category: record.category, content: record.content })
    edit.value = undefined
  }, record.status === 'pending' ? '已保存更正，仍需您确认。' : '已保存更正。原有分享已停止。')
}

function remove() {
  const account = session.account
  const target = removal.value
  if (!account || !target) return
  void update(async () => {
    if (target.onlyRevoke) await personal.revoke(account, target.record.id)
    else await personal.remove(account, target.record)
    if (shares.value?.record.id === target.record.id) shares.value = undefined
    removal.value = undefined
  }, target.onlyRevoke ? '已停止使用这条记忆。' : '已从我的记忆删除。')
}

function sync() {
  const account = session.account
  if (account) void update(() => personal.sync(account), '记忆查找已刷新。')
}

onMounted(() => { void load() })
</script>

<template>
  <section class="elder-list personal-memory" aria-label="我的记忆">
    <p role="status" v-if="busy || notice" class="elder-notice">{{ notice || (loading ? '正在加载记忆…' : '正在处理，请稍等…') }}</p>
    <p v-if="problem" class="elder-notice" role="alert">{{ problem }} <button class="elder-secondary" :disabled="busy" @click="load()">重新加载</button></p>
    <p v-if="!busy && !cards.length && !problem" class="elder-notice">还没有记忆。在聊天里选择「请帮我记下这句话」，说一件想记住的事。</p>
    <div v-if="availableCategories.length > 2" class="personal-actions" role="tablist" aria-label="按记忆类别筛选">
      <button
        v-for="cat in availableCategories"
        :key="cat"
        type="button"
        class="elder-secondary"
        :class="{ fill: selectedCategory === cat }"
        @click="selectedCategory = cat"
      >
        {{ cat }}
      </button>
    </div>
    <article v-for="item in cards" :key="item.id" class="elder-row personal-record">
      <span class="elder-shortcut-icon"><BookHeart :size="25" /></span>
      <div>
        <p class="personal-record-status" :class="item.status">
          {{ item.status === 'pending' ? '等您确认' : item.status === 'confirmed' ? '您已确认' : '已停止使用' }}
          · {{ item.category }}
        </p>
        <h2>{{ item.title }}</h2>
        <p>{{ item.content }}</p>
        <details v-if="item.source_excerpt" class="personal-record-source"><summary>查看记录的原话</summary><p>{{ item.source_excerpt }}</p></details>
        <small v-if="item.source_at">记录于 {{ memoryDate(item.source_at) }} · 来源：{{ sourceLabel(item.source_kind) }}</small>
        <small v-if="item.confirmed_at">确认于 {{ memoryDate(item.confirmed_at) }}</small>
        <small v-if="item.updated_at">最后修改 {{ memoryDate(item.updated_at) }}</small>
        <div class="personal-actions">
          <button v-if="item.status === 'pending'" class="elder-secondary fill" :disabled="busy" @click="confirm(item)">确认记住</button>
          <button v-if="item.status !== 'revoked'" class="elder-secondary" :disabled="busy" @click="edit = { ...item }">更正</button>
          <button v-if="item.status === 'confirmed'" class="elder-secondary" :disabled="busy" @click="openShares(item)">分享给家人</button>
          <button v-if="item.status === 'confirmed'" class="elder-secondary" :disabled="busy" @click="removal = { record: item, onlyRevoke: true }">停止使用</button>
          <button class="elder-secondary" :disabled="busy" @click="removal = { record: item, onlyRevoke: false }">{{ item.status === 'pending' ? '不保存' : '删除' }}</button>
        </div>
      </div>
    </article>
    <div v-if="page > 1 || more" class="personal-actions">
      <button v-if="page > 1" class="elder-secondary" :disabled="busy" @click="changePage(page - 1)">上一页</button>
      <button v-if="more" class="elder-secondary" :disabled="busy" @click="changePage(page + 1)">下一页</button>
    </div>
    <button class="elder-text" :disabled="busy" @click="sync">刷新记忆查找</button>

    <ElDialog v-if="edit" :model-value="true" title="更正这条记忆" class="elder-dialog" width="min(510px, calc(100% - 24px))" append-to-body @update:model-value="edit = undefined">
      <form class="personal-form" @submit.prevent="save">
        <label>记忆标题<input v-model="edit.title" maxlength="120" required /></label>
        <label>记忆类别
          <select v-model="edit.category">
            <option v-for="cat in memoryCategories" :key="cat" :value="cat">{{ cat }}</option>
          </select>
        </label>
        <label>记忆内容<textarea v-model="edit.content" rows="3" maxlength="500" required /></label>
        <p v-if="problem" role="alert">{{ problem }}</p>
        <button class="elder-secondary fill" :disabled="busy">保存更正</button>
      </form>
    </ElDialog>
    <ElDialog v-if="removal" :model-value="true" :title="removal.onlyRevoke ? '停止使用这条记忆' : '移除这条记忆'" class="elder-dialog" width="min(510px, calc(100% - 24px))" append-to-body @update:model-value="removal = undefined">
      <p class="elder-notice">{{ removal.record.status === 'pending' ? '这条待确认的记忆将被移除，以后的聊天不会使用它。' : '「' + removal.record.title + '」将停止在以后聊天中使用，已分享的家人也无法再查找。' }}</p>
      <p v-if="problem" role="alert">{{ problem }}</p>
      <div class="personal-actions">
        <button class="elder-secondary" :disabled="busy" @click="removal = undefined">取消</button>
        <button class="elder-secondary fill" :disabled="busy" @click="remove">确认</button>
      </div>
    </ElDialog>
    <ElDialog v-if="shares" :model-value="true" title="选择可以看这条记忆的家人" class="elder-dialog" width="min(540px, calc(100% - 24px))" append-to-body @update:model-value="shares = undefined">
      <p class="elder-notice">家人只会看到这条已确认的记忆。您可以随时撤销。</p>
      <p v-if="problem" role="alert">{{ problem }}</p>
      <p v-if="!shares.people.length">还没有已绑定的家属。</p>
      <div v-for="person in shares.people" :key="person.id" class="personal-share-row">
        <strong>{{ person.name }} · {{ person.relation }}</strong>
        <div class="personal-actions">
          <button class="elder-secondary" :disabled="busy" @click="toggleShare(person.id, !shares.grants.relation_ids.includes(person.id))">
            {{ shares.grants.relation_ids.includes(person.id) ? '撤销分享' : '分享此条' }}
          </button>
          <label v-if="shares.grants.relation_ids.includes(person.id)" class="elder-chat-consent">
            <input type="checkbox" :checked="shares.grants.model_relation_ids.includes(person.id)" :disabled="busy"
              @change="changeModelShare(person.id, $event)" />
            允许这位家属将此条交给文字模型
          </label>
        </div>
      </div>
    </ElDialog>
  </section>
</template>
