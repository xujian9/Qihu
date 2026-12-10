<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import '../../styles/access.css'
import obsidianArt from '../../assets/login-obsidian-art.jpg'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft, ArrowRight, Eye, EyeOff, House,
  Moon, SlidersHorizontal, Sun, Users,
} from 'lucide-vue-next'
import Brand from '../../components/common/Brand.vue'
import { api, errorMessage, mockMode } from '../../api'
import { unauthorized } from '../../api/transport'
import { destinations } from '../../router'
import { useSession } from '../../stores/session'
import { useUi } from '../../stores/ui'
import type { Role } from '../../types'

const route = useRoute()
const router = useRouter()
const session = useSession()
const ui = useUi()

const roles = [
  {
    id: 'family',
    title: '家属工作台',
    detail: '照护总览、预警核实与长期记忆管理',
    icon: Users,
  },
  {
    id: 'elder',
    title: '老人陪伴端',
    detail: '大字适老界面、方言语音陪伴与日程',
    icon: House,
  },
] as const

const role = ref<Role>(
  route.query.role === 'admin' ? 'admin' : roles.find((item) => item.id === route.query.role)?.id || 'family',
)
const username = ref('')
const password = ref('')
const showPassword = ref(false)
const hoveredRole = ref<Role | null>(null)
const parallax = ref({ x: 0, y: 0 })
const error = ref('')

function onFrameMove(event: MouseEvent) {
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const nx = (event.clientX - rect.left) / rect.width - 0.5
  const ny = (event.clientY - rect.top) / rect.height - 0.5
  parallax.value = { x: Math.round(nx * -12 * 10) / 10, y: Math.round(ny * -10 * 10) / 10 }
}
function onFrameLeave() {
  parallax.value = { x: 0, y: 0 }
}
const busy = ref(false)
const registering = ref(false)
const name = ref('')
const back = computed(() => session.account ? destinations[session.account.role] : null)
const switchRole = computed(() => {
  const selected = route.query.role
  return !mockMode && session.account?.demoSwitch && (selected === 'family' || selected === 'elder')
    ? selected
    : null
})
const switchTitle = computed(() => roles.find((item) => item.id === switchRole.value)?.title)

function destination(selected: Role) {
  const next = typeof route.query.next === 'string' ? router.resolve(route.query.next) : null
  return (next?.meta.roles as Role[] | undefined)?.includes(selected) && next
    ? next.fullPath
    : destinations[selected]
}

async function switchIdentity(selected: Exclude<Role, 'admin'>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (session.account?.role !== selected) await session.switchDemoRole(selected)
    await router.replace(destination(selected))
  } catch (reason) {
    if (unauthorized(reason)) session.reset(null)
    error.value = errorMessage(reason)
  } finally { busy.value = false }
}

watch([switchRole, () => route.query.switch], ([selected, auto]) => {
  if (selected && auto === '1') void switchIdentity(selected)
}, { immediate: true })

async function enter(selected: Role) {
  error.value = ''
  busy.value = true
  try {
    if (registering.value && selected !== 'admin') {
      await api.register(name.value, selected, username.value, password.value)
      registering.value = false
    }
    await session.login(selected, username.value, password.value)
    await router.push(destination(selected))
  } catch (reason) { error.value = errorMessage(reason) }
  finally { busy.value = false }
}
</script>

<template>
  <main id="main-content" class="access-shell">
    <div class="access-monolith" @mousemove="onFrameMove" @mouseleave="onFrameLeave">
      <!-- Left: Bespoke Obsidian 3D Architectural Visual -->
      <section class="access-story" aria-label="栖护平台简介">
        <img
          :src="obsidianArt"
          alt=""
          class="access-art"
          aria-hidden="true"
          :style="{ transform: `scale(1.05) translate3d(${parallax.x}px, ${parallax.y}px, 0)` }"
        />
        <div class="access-art-scrim" aria-hidden="true" />

        <header class="access-story-top">
          <Brand />
          <span class="access-live-pill"><i aria-hidden="true" /> 双端协同在线</span>
        </header>

        <div class="access-story-bottom">
          <span class="access-kicker"><i aria-hidden="true" /> QIHU HOME CARE</span>
          <h1>照护，从家开始。</h1>
          <p>让家人随时看清每天的照护安排与安全状态，也让长辈在熟悉的声音里从容生活。</p>
          <footer class="access-story-foot">
            <span :class="{ 'is-lit': hoveredRole === 'family' || hoveredRole === 'admin' }">分级安全预警</span>
            <i aria-hidden="true" />
            <span :class="{ 'is-lit': hoveredRole === 'family' }">家庭长期记忆</span>
            <i aria-hidden="true" />
            <span :class="{ 'is-lit': hoveredRole === 'elder' }">方言语音陪伴</span>
            <i aria-hidden="true" />
            <span :class="{ 'is-lit': hoveredRole === 'elder' }">3D 记忆客厅</span>
          </footer>
        </div>
      </section>

      <!-- Right: Seamless Pure Architectural Auth Pane -->
      <section class="access-main" aria-label="身份登录与注册">
        <div class="access-main-top">
          <RouterLink v-if="back && !busy" :to="back" class="access-back">
            <ArrowLeft :size="15" /> 返回原工作台
          </RouterLink>
          <span v-else class="access-env-pill">{{ mockMode ? '演示体验模式' : registering ? '创建账号' : '安全登录' }}</span>
          <button type="button" class="icon-btn access-theme-btn" :aria-label="ui.dark ? '切换浅色模式' : '切换深色模式'" @click="ui.theme()">
            <Sun v-if="ui.dark" :size="16" />
            <Moon v-else :size="16" />
          </button>
        </div>

        <div class="access-main-body">
          <div class="access-main-head">
            <h2>{{ switchRole ? (busy ? '正在切换到' : '切换到') + switchTitle : mockMode ? '选择进入视角' : registering ? '创建栖护账号' : '欢迎回到栖护' }}</h2>
            <p class="muted">{{ switchRole ? '即将为您切换对应工作台视图。' : mockMode ? '选择家属或老人视角，立即体验居家照护流程。' : registering ? '填写基本信息，完成后自动登录。' : '选择您的使用身份并输入账号密码。' }}</p>
          </div>

          <p v-if="route.query.blocked && !switchRole" class="inline-notice warn" role="status">当前身份无法访问该页面，请使用对应身份进入。</p>
          <p v-if="error" class="inline-notice risk" role="alert">{{ error }}</p>

          <button v-if="switchRole" class="access-submit" :disabled="busy" @click="switchIdentity(switchRole)">
            <span>{{ busy ? '正在切换…' : '进入' + switchTitle }}</span>
            <ArrowRight :size="16" aria-hidden="true" />
          </button>

          <!-- Demo Mode -->
          <div v-else-if="mockMode" class="access-choices">
            <button
              v-for="item in roles"
              :key="item.id"
              class="access-role"
              :disabled="busy"
              :class="{ suggested: item.id === role }"
              @mouseenter="hoveredRole = item.id"
              @mouseleave="hoveredRole = null"
              @click="enter(item.id)"
            >
              <span class="access-role-icon"><component :is="item.icon" :size="20" /></span>
              <span class="access-role-body">
                <strong>{{ item.title }}</strong>
                <small>{{ item.detail }}</small>
              </span>
              <ArrowRight :size="16" class="access-role-arrow" aria-hidden="true" />
            </button>

            <div class="access-sep" aria-hidden="true" />

            <button
              type="button"
              class="access-admin-entry"
              :disabled="busy"
              :class="{ suggested: role === 'admin' }"
              @mouseenter="hoveredRole = 'admin'"
              @mouseleave="hoveredRole = null"
              @click="enter('admin')"
            >
              <SlidersHorizontal :size="14" aria-hidden="true" />
              <span>管理员工作台</span>
              <small>模型 · 评测 · 审计</small>
              <ArrowRight :size="14" aria-hidden="true" />
            </button>
          </div>

          <!-- Real Account Form -->
          <form v-else class="access-form" @submit.prevent="enter(role)">
            <div class="access-role-tabs" role="radiogroup" aria-label="选择登录身份">
              <button
                v-for="item in roles"
                :key="item.id"
                type="button"
                class="access-role-tab"
                :class="{ 'is-active': role === item.id }"
                @click="role = item.id"
              >
                <component :is="item.icon" :size="15" />
                <span>{{ item.title }}</span>
              </button>
            </div>

            <div class="access-fields">
              <label v-if="registering" class="access-field">
                <span>称呼</span>
                <input v-model="name" maxlength="60" placeholder="例如：林女士" required />
              </label>

              <label class="access-field">
                <span>账号</span>
                <input v-model="username" autocomplete="username" placeholder="请输入账号" required />
              </label>

              <label class="access-field">
                <span class="access-field-row">
                  <span>密码</span>
                  <small v-if="registering">至少 10 位字符</small>
                </span>
                <span class="access-pwd-wrap">
                  <input
                    v-model="password"
                    :type="showPassword ? 'text' : 'password'"
                    :autocomplete="registering ? 'new-password' : 'current-password'"
                    :minlength="registering ? 10 : undefined"
                    placeholder="请输入密码"
                    required
                  />
                  <button type="button" class="access-pwd-eye" :aria-label="showPassword ? '隐藏密码' : '显示密码'" @click="showPassword = !showPassword">
                    <EyeOff v-if="showPassword" :size="16" />
                    <Eye v-else :size="16" />
                  </button>
                </span>
              </label>
            </div>

            <button class="access-submit" :disabled="busy">
              <span>{{ busy ? '请稍候…' : registering ? '注册并登录' : '登录进入' }}</span>
              <ArrowRight :size="16" aria-hidden="true" />
            </button>

            <p class="access-switch-row">
              <span>{{ registering ? '已有栖护账号？' : '还没有栖护账号？' }}</span>
              <button
                type="button"
                :disabled="busy"
                @click="registering = !registering; if (registering && role === 'admin') role = 'family'; error = ''"
              >
                {{ registering ? '返回登录' : '立即注册' }}
              </button>
            </p>
          </form>
        </div>

        <footer class="access-main-foot">
          <span>栖护 · 智慧居家照护</span>
          <span>隐私最小授权</span>
        </footer>
      </section>
    </div>
  </main>
</template>
