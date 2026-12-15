<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import 'element-plus/es/components/skeleton/style/css'
import '../styles/workspace.css'
import '../styles/intelligence.css'
import { useRoute, useRouter } from 'vue-router'
import { ElSkeleton, ElSkeletonItem, ElTooltip } from 'element-plus'
import {
  Activity, AudioLines, Bell, BookOpen, Brain, CalendarDays, ChevronDown, ChevronRight,
  CircleUserRound, ClipboardList, Cpu, FileClock, FlaskConical, House, Images, Languages, LogOut, Moon, Network, PanelLeftClose, PanelLeftOpen,
  RefreshCw, Search, Settings, Smartphone, Sparkles, Sun, Users,
} from 'lucide-vue-next'
import { mockMode, errorMessage } from '../api'
import { useSession } from '../stores/session'
import { useUi } from '../stores/ui'
import { useFeedback } from '../stores/feedback'
import DashboardSkeleton from '../views/dashboard/DashboardSkeleton.vue'
import Modal from '../components/common/Modal.vue'
import ElderSetup from '../components/common/ElderSetup.vue'
import HubNav, { type HubTab } from '../components/common/HubNav.vue'
import BrandMark from '../components/common/BrandMark.vue'

const session = useSession()
const ui = useUi()
const route = useRoute()
const router = useRouter()
const rail = ref<HTMLElement | null>(null)
const railOpener = ref<HTMLButtonElement | null>(null)
const accountWrap = ref<HTMLElement | null>(null)
const mobileViewport = matchMedia('(max-width: 800px)')
const accountMenu = ref(false)
const searchOpen = ref(false)
const searchText = ref('')
const searchIndex = ref(0)

const alertCount = computed(() => session.data?.alerts.filter((item) => item.status === '待确认').length || 0)
const pendingReminders = computed(() => session.data?.reminders.filter((item) => !item.done).length || 0)
const pendingMemories = computed(() => session.data?.memories.filter((item) => item.status === '待核实').length || 0)
const railAction = computed(() => ui.mobile ? '关闭导航' : ui.railExpanded ? '折叠导航' : '展开导航')

interface NavEntry {
  label: string
  path: string
  icon: typeof House
  match?: string[]
  count?: number
  countTone?: 'warn' | 'neutral'
}

const isAdmin = computed(() => session.account?.role === 'admin')

const groups = computed<Array<{ name: string; links: NavEntry[] }>>(() => [
  {
    name: '家庭照护',
    links: [
      { label: '照护总览', path: '/family/dashboard', icon: House },
      {
        label: '档案与记忆',
        path: '/family/elders/lin',
        match: ['/family/elders/', '/family/album', '/family/memories', '/memory'],
        icon: CircleUserRound,
        count: pendingMemories.value,
        countTone: 'neutral',
      },
      {
        label: '日程与预警',
        path: '/family/reminders',
        match: ['/family/reminders', '/family/alerts', '/family/care-plans'],
        icon: Bell,
        count: alertCount.value,
        countTone: 'warn',
      },
      {
        label: '感知与声音',
        path: '/family/sensors',
        match: ['/family/sensors', '/family/voice-consents', '/family/dialect'],
        icon: AudioLines,
      },
    ],
  },
  {
    name: '智能与系统',
    links: [
      {
        label: 'AI 与知识库',
        path: '/family/agents',
        match: ['/family/agents', '/knowledge'],
        icon: Sparkles,
      },
      ...(isAdmin.value ? [{
        label: '模型与实验',
        path: '/admin/models',
        match: ['/admin/models', '/admin/experiments'],
        icon: Cpu,
      }] : []),
      {
        label: isAdmin.value ? '系统与隐私' : '隐私与设置',
        path: isAdmin.value ? '/admin/users' : '/settings/privacy',
        match: isAdmin.value ? ['/admin/users', '/admin/logs', '/settings/privacy'] : ['/settings/privacy'],
        icon: Settings,
      },
    ],
  },
])

const activeHub = computed<{ title: string; tabs: HubTab[] } | null>(() => {
  const path = route.path
  if (path.startsWith('/family/elders/') || path === '/family/album' || path === '/family/memories' || path === '/memory') {
    return {
      title: '档案与记忆',
      tabs: [
        { label: '老人档案', to: '/family/elders/lin', match: ['/family/elders/'], icon: CircleUserRound },
        ...(session.account?.role === 'family' ? [{ label: '家庭相册', to: '/family/album', icon: Images }] : []),
        { label: '长期记忆', to: '/family/memories', match: ['/family/memories', '/memory'], icon: Brain, count: pendingMemories.value, tone: 'warn' as const },
      ],
    }
  }
  if (path === '/family/reminders' || path === '/family/alerts' || path === '/family/care-plans') {
    return {
      title: '日程与预警',
      tabs: [
        { label: '生活提醒', to: '/family/reminders', icon: CalendarDays, count: pendingReminders.value, tone: 'neutral' as const },
        { label: '智能预警', to: '/family/alerts', icon: Bell, count: alertCount.value, tone: 'warn' as const },
        ...(!mockMode && session.account?.role === 'family' ? [{ label: '照护计划', to: '/family/care-plans', icon: ClipboardList }] : []),
      ],
    }
  }
  if (path === '/family/sensors' || path === '/family/voice-consents' || path === '/family/dialect') {
    return {
      title: '感知与声音',
      tabs: [
        { label: '多模态感知', to: '/family/sensors', icon: Activity },
        { label: '亲属声音与对话', to: '/family/voice-consents', icon: AudioLines },
        { label: '方言识别中心', to: '/family/dialect', icon: Languages },
      ],
    }
  }
  if (path === '/family/agents' || path === '/knowledge') {
    return {
      title: 'AI 与知识库',
      tabs: [
        { label: 'AI 照护中心', to: '/family/agents', icon: Network },
        { label: '专业 RAG 知识库', to: '/knowledge', icon: BookOpen },
      ],
    }
  }
  if (isAdmin.value && (path === '/admin/models' || path === '/admin/experiments')) {
    return {
      title: '模型与实验',
      tabs: [
        { label: '模型训练中心', to: '/admin/models', icon: Cpu },
        { label: 'Agent 实验评测', to: '/admin/experiments', icon: FlaskConical },
      ],
    }
  }
  if (isAdmin.value && (path === '/admin/users' || path === '/admin/logs' || path === '/settings/privacy')) {
    return {
      title: '系统与隐私',
      tabs: [
        { label: '账号管理', to: '/admin/users', icon: Users },
        { label: '操作日志', to: '/admin/logs', icon: FileClock },
        { label: '隐私与设置', to: '/settings/privacy', icon: Settings },
      ],
    }
  }
  return null
})

function isNavActive(item: NavEntry) {
  if (route.path === item.path) return true
  return Boolean(item.match?.some((prefix) => route.path.startsWith(prefix)))
}

const allPages = computed(() => [
  { label: '照护总览', aliases: ['首页', '驾驶舱'], path: '/family/dashboard', icon: House },
  { label: '老人档案', aliases: ['基本信息', '联系人'], path: '/family/elders/lin', icon: CircleUserRound },
  ...(session.account?.role === 'family' ? [{ label: '家庭相册管理', aliases: ['全家福', '照片'], path: '/family/album', icon: Images }] : []),
  { label: '个人长期记忆', aliases: ['记忆', '家庭故事'], path: '/family/memories', icon: Brain, count: pendingMemories.value },
  { label: '生活提醒', aliases: ['日程', '喝水', '吃药'], path: '/family/reminders', icon: CalendarDays, count: pendingReminders.value },
  { label: '智能预警', aliases: ['告警', '安全'], path: '/family/alerts', icon: Bell, count: alertCount.value },
  ...(!mockMode && session.account?.role === 'family' ? [{ label: '照护计划', aliases: ['周期计划'], path: '/family/care-plans', icon: ClipboardList }] : []),
  { label: '多模态感知', aliases: ['传感器', '摄像头'], path: '/family/sensors', icon: Activity },
  { label: '亲属声音管理', aliases: ['亲情声音', '声音授权', '对话记录'], path: '/family/voice-consents', icon: AudioLines },
  { label: '方言识别中心', aliases: ['粤语', '四川话'], path: '/family/dialect', icon: Languages },
  { label: 'AI 照护中心', aliases: ['智能体', 'Agent'], path: '/family/agents', icon: Network },
  { label: '专业 RAG 知识库', aliases: ['医学资料', '知识检索'], path: '/knowledge', icon: BookOpen },
  ...(isAdmin.value ? [
    { label: '模型训练中心', aliases: ['LoRA', '微调', '训练'], path: '/admin/models', icon: Cpu },
    { label: 'Agent 实验评测', aliases: ['单Agent', '多Agent', '消融'], path: '/admin/experiments', icon: FlaskConical },
    { label: '账号管理', aliases: ['用户', '权限'], path: '/admin/users', icon: Users },
    { label: '操作日志', aliases: ['审计', '日志'], path: '/admin/logs', icon: FileClock },
  ] : []),
  { label: '隐私与设置', aliases: ['导出', '保留期'], path: '/settings/privacy', icon: Settings },
])

const searchResults = computed(() => {
  const query = searchText.value.trim().toLowerCase()
  if (!query) return allPages.value
  return allPages.value.filter((item) => item.label.toLowerCase().includes(query) || item.aliases.some((alias) => alias.toLowerCase().includes(query)))
})

watch(() => route.path, () => { ui.mobile = false; accountMenu.value = false; searchOpen.value = false })

function navLabel(item: NavEntry) {
  return item.count ? `${item.label}，${item.count} 项待处理` : item.label
}

async function openRail() {
  ui.mobile = true
  await nextTick()
  rail.value?.focus()
}

async function closeRail() {
  ui.mobile = false
  await nextTick()
  railOpener.value?.focus()
}

function toggleRail() {
  if (ui.mobile) void closeRail()
  else ui.toggleRail()
}

function onEscape() {
  accountMenu.value = false
  if (ui.mobile) void closeRail()
}

function resetMobileRail() {
  if (!mobileViewport.matches) ui.mobile = false
}

function openSearch() {
  searchText.value = ''
  searchIndex.value = 0
  searchOpen.value = true
}

function closeAccountOnOutsideClick(event: MouseEvent) {
  if (!accountMenu.value) return
  if (accountWrap.value && !accountWrap.value.contains(event.target as Node)) {
    accountMenu.value = false
  }
}

function searchShortcut(event: KeyboardEvent) {
  if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'k' || document.querySelector('dialog[open], [role="dialog"]')) return
  event.preventDefault()
  openSearch()
}

const currentElderName = computed(() => session.data?.person.name || session.elders.find((item) => item.id === session.account?.elderId)?.display_name || '')
const searchActions = computed(() => {
  const query = searchText.value.trim().toLowerCase()
  const items = [
    { id: 'theme', label: ui.dark ? '切换到浅色外观' : '切换到深色外观', hint: '外观', icon: ui.dark ? Sun : Moon, run: () => ui.theme() },
    { id: 'refresh', label: '刷新当前照护数据', hint: '同步', icon: RefreshCw, run: () => { void session.load(true) } },
    { id: 'elder', label: session.account?.demoSwitch ? '切换到老人端视图' : '打开老人端预览', hint: '视图', icon: Smartphone, run: () => { void router.push('/login?role=elder&switch=1') } },
  ]
  if (!query) return items
  return items.filter((item) => item.label.toLowerCase().includes(query) || item.hint.includes(query))
})

const totalSearchItems = computed(() => searchResults.value.length + searchActions.value.length)

watch([searchText, searchOpen], () => {
  searchIndex.value = 0
})

function moveSearchIndex(delta: number) {
  const total = totalSearchItems.value
  if (!total) return
  searchIndex.value = (searchIndex.value + delta + total) % total
}

function runSearchAction(action: () => void) {
  searchOpen.value = false
  action()
}

function goToSelectedResult() {
  const idx = searchIndex.value
  if (idx < searchResults.value.length) {
    const target = searchResults.value[idx]
    if (target) {
      searchOpen.value = false
      void router.push(target.path)
      return
    }
  }
  const action = searchActions.value[idx - searchResults.value.length]
  if (action) runSearchAction(action.run)
}

onMounted(() => {
  window.addEventListener('keydown', searchShortcut)
  window.addEventListener('mousedown', closeAccountOnOutsideClick)
  mobileViewport.addEventListener('change', resetMobileRail)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', searchShortcut)
  window.removeEventListener('mousedown', closeAccountOnOutsideClick)
  mobileViewport.removeEventListener('change', resetMobileRail)
})

async function logout() {
  try { await session.logout(); await router.push('/login') }
  catch (error) { useFeedback().show({ kind: 'error', title: errorMessage(error) }) }
}

const setupOpen = ref(false)
const needsElder = computed(() => !mockMode && session.account?.role === 'family' && !session.account.elderId && route.path.startsWith('/family/'))
function switchElder(event: Event) {
  session.selectElder((event.target as HTMLSelectElement).value)
  setupOpen.value = false
}
watch(() => session.account?.elderId, () => { setupOpen.value = false })
</script>

<template>
  <div class="workspace" :class="{ 'rail-expanded': ui.railExpanded, 'nav-open': ui.mobile }" @keydown.esc="onEscape">
    <button v-if="ui.mobile" class="nav-scrim" type="button" tabindex="-1" aria-label="关闭导航" @click="closeRail"></button>
    <aside id="workspace-nav" ref="rail" class="sidebar" tabindex="-1" aria-label="工作台侧栏">
      <RouterLink to="/family/dashboard" class="rail-brand" aria-label="栖护首页" @click="ui.mobile = false">
        <span class="rail-logo">
          <BrandMark :size="22" />
        </span>
        <span class="rail-brand-text">
          <strong>栖护</strong>
          <small>家庭照护工作台</small>
        </span>
      </RouterLink>

      <nav class="rail-nav" aria-label="工作台导航">
        <div v-for="group in groups" :key="group.name" class="nav-group" role="group" :aria-label="group.name">
          <span class="nav-group-title" aria-hidden="true">{{ group.name }}</span>
          <ElTooltip v-for="item in group.links" :key="item.path" :content="navLabel(item)" placement="right"
            :disabled="ui.railExpanded || ui.mobile" :trigger="['hover', 'focus']" :trigger-keys="[]" :show-after="140" :hide-after="90" popper-class="rail-tooltip">
            <RouterLink :to="item.path" :aria-label="navLabel(item)" class="nav-item" :class="{ 'is-hub-active': isNavActive(item) }" @click="ui.mobile = false">
              <component :is="item.icon" :size="18" aria-hidden="true" />
              <span class="nav-label">{{ item.label }}</span>
              <span v-if="item.count" class="rail-count" :class="item.countTone === 'neutral' ? 'is-neutral' : ''" aria-hidden="true">{{ item.count }}</span>
              <span v-if="item.count" class="rail-indicator" aria-hidden="true"></span>
            </RouterLink>
          </ElTooltip>
        </div>
      </nav>

      <!-- Warm Elder Status Card (Expanded Sidebar Only) -->
      <RouterLink v-if="currentElderName" to="/family/elders/lin" class="sidebar-elder-card" @click="ui.mobile = false">
        <span class="sidebar-elder-avatar">{{ currentElderName.slice(0, 1) }}</span>
        <span class="sidebar-elder-copy">
          <strong>{{ currentElderName }}</strong>
          <small><i class="elder-dot" :class="{ 'has-alert': alertCount > 0 }" />{{ alertCount ? alertCount + ' 项待核实' : '居家状态平稳' }}</small>
        </span>
      </RouterLink>

      <div class="sidebar-foot">
        <ElTooltip :content="railAction" :disabled="ui.mobile" placement="right" :trigger="['hover', 'focus']" :trigger-keys="[]"
          :show-after="140" :hide-after="90" popper-class="rail-tooltip">
          <button type="button" class="rail-close" :aria-label="railAction" aria-controls="workspace-nav" :aria-expanded="ui.mobile || ui.railExpanded" @click="toggleRail">
            <PanelLeftClose v-if="ui.mobile || ui.railExpanded" :size="17" aria-hidden="true" /><PanelLeftOpen v-else :size="17" aria-hidden="true" />
            <span class="rail-close-label">{{ railAction }}</span>
          </button>
        </ElTooltip>
      </div>
    </aside>

    <div class="workspace-body" :inert="ui.mobile">
      <header class="topbar">
        <div class="breadcrumb">
          <button ref="railOpener" class="icon-btn rail-open" type="button" aria-label="打开导航" aria-controls="workspace-nav" :aria-expanded="ui.mobile" @click="openRail"><PanelLeftOpen :size="20" aria-hidden="true" /></button>
          <span class="crumb-section">{{ activeHub?.title || route.meta.section }}</span><ChevronRight class="crumb-section" :size="15" /><strong :title="String(route.meta.title || '')">{{ route.meta.title }}</strong>
        </div>
        <div class="topbar-actions">
          <div v-if="session.elders.length > 1" class="topbar-elder-switch">
            <span class="elder-dot" :class="{ 'has-alert': alertCount > 0 }" aria-hidden="true" />
            <select class="topbar-elder-select" aria-label="切换照护档案" :value="session.account?.elderId" @change="switchElder">
              <option v-for="elder in session.elders" :key="elder.id" :value="elder.id">{{ elder.display_name }}</option>
            </select>
            <ChevronDown :size="14" aria-hidden="true" />
          </div>
          <RouterLink v-else-if="currentElderName && route.path !== '/family/dashboard'" class="topbar-elder-pill" to="/family/elders/lin" :title="'当前照护对象：' + currentElderName">
            <span class="elder-dot" :class="{ 'has-alert': alertCount > 0 }" aria-hidden="true" />
            <span>{{ currentElderName }}</span>
          </RouterLink>
          <button class="workspace-search" aria-label="搜索页面或快捷操作" @click="openSearch"><Search :size="16" /><span>搜索页面或操作</span><kbd>Ctrl K</kbd></button>
          <button class="icon-btn" :aria-label="ui.dark ? '切换浅色模式' : '切换深色模式'" @click="ui.theme()"><Sun v-if="ui.dark" :size="18" /><Moon v-else :size="18" /></button>
          <RouterLink class="icon-btn top-alert" to="/family/alerts" aria-label="查看预警"><Bell :size="18" /><span v-if="alertCount"></span></RouterLink>
          <div ref="accountWrap" class="account-wrap">
            <button class="account-button" aria-label="账户选项" :aria-expanded="accountMenu" @click="accountMenu = !accountMenu"><span class="avatar">{{ session.account?.name.slice(0, 1) }}</span><span class="account-name">{{ session.account?.name }}</span><ChevronDown :size="15" /></button>
            <div v-if="accountMenu" class="account-menu">
              <RouterLink v-if="session.account?.demoSwitch" to="/login?role=elder&switch=1">切换到老人端</RouterLink><RouterLink v-else to="/login">切换使用身份</RouterLink><button v-if="!mockMode && session.account?.role === 'family'" @click="setupOpen = true; accountMenu = false">新增或绑定档案</button><button @click="logout"><LogOut :size="15" />退出登录</button>
            </div>
          </div>
        </div>
      </header>

      <main id="main-content" class="workspace-main" tabindex="-1">
        <div v-if="session.error" class="panel failed" role="alert">
          <h1>暂时无法加载</h1><p>{{ session.error }}</p><div class="row"><button class="btn primary" @click="session.load()">重新加载</button><RouterLink class="btn secondary" to="/login">切换身份</RouterLink></div>
        </div>
        <DashboardSkeleton v-else-if="!session.data && route.path === '/family/dashboard'" />
        <ElSkeleton v-else-if="!session.data" animated :loading="true" aria-label="页面加载中">
          <template #template><div class="skeleton-layout" role="status"><ElSkeletonItem variant="h1" style="width: 180px" /><ElSkeletonItem variant="rect" style="height: 168px" /><div class="metric-grid"><ElSkeletonItem v-for="item in 4" :key="item" variant="rect" style="height: 110px" /></div><ElSkeletonItem variant="rect" style="height: 245px" /></div></template>
        </ElSkeleton>
        <ElderSetup v-else-if="needsElder || setupOpen" />
        <template v-else>
          <HubNav v-if="activeHub" :title="activeHub.title" :tabs="activeHub.tabs" />
          <RouterView v-slot="{ Component }"><Transition name="page" mode="out-in"><component :is="Component" :key="route.path + session.epoch" /></Transition></RouterView>
        </template>
      </main>
    </div>

    <Modal v-if="searchOpen" title="快捷导航与命令" @close="searchOpen = false" @submit="goToSelectedResult">
      <input
        v-model="searchText"
        aria-label="搜索页面或快捷操作"
        placeholder="输入页面名称，例如：智能预警、家庭相册、深色模式"
        autofocus
        @keydown.down.prevent="moveSearchIndex(1)"
        @keydown.up.prevent="moveSearchIndex(-1)"
      />
      <nav class="workspace-search-results" aria-label="页面搜索结果">
        <span v-if="searchResults.length" class="search-section-label">工作台页面</span>
        <RouterLink
          v-for="(item, idx) in searchResults"
          :key="item.path"
          :to="item.path"
          :class="{ 'is-selected': searchIndex === idx }"
          @mouseenter="searchIndex = idx"
          @click="searchOpen = false"
        >
          <component :is="item.icon" :size="17" />
          <span>{{ item.label }}</span>
          <span v-if="'count' in item && item.count" class="search-badge">{{ item.count }}</span>
          <ChevronRight :size="15" />
        </RouterLink>
        <span v-if="searchActions.length" class="search-section-label">快捷操作</span>
        <button
          v-for="(action, idx) in searchActions"
          :key="action.id"
          type="button"
          class="workspace-search-action"
          :class="{ 'is-selected': searchIndex === searchResults.length + idx }"
          @mouseenter="searchIndex = searchResults.length + idx"
          @click="runSearchAction(action.run)"
        >
          <component :is="action.icon" :size="17" />
          <span>{{ action.label }}</span>
          <small>{{ action.hint }}</small>
        </button>
        <p v-if="!searchResults.length && !searchActions.length" class="muted">没有匹配的页面或操作。</p>
      </nav>
      <div class="search-footer-hints" aria-hidden="true">
        <span><kbd>↑</kbd><kbd>↓</kbd> 选择</span>
        <span><kbd>Enter</kbd> 打开</span>
        <span><kbd>Esc</kbd> 关闭</span>
      </div>
    </Modal>
  </div>
</template>
