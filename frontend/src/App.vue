<script setup lang="ts">
import { watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElConfigProvider } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useSession } from './stores/session'
import { useUi } from './stores/ui'
import FeedbackStack from './components/common/FeedbackStack.vue'
import { connectMemoryEvents, memoryViewEvent } from './composables/memoryEvents'

const ui = useUi()
const session = useSession()
const route = useRoute()
const router = useRouter()
connectMemoryEvents((online) => {
  session.invalidateMemoryView(online)
  window.dispatchEvent(new CustomEvent(memoryViewEvent, { detail: online }))
  if (online) void session.load(true)
})
watch(() => ui.dark, (dark) => { document.documentElement.classList.toggle('dark', dark) }, { immediate: true })
watch(() => [session.epoch, Boolean(route.meta.roles)] as const, ([, protectedPage]) => {
  if (protectedPage && session.account && !session.data) void session.load()
  if (protectedPage && !session.account) void router.replace({ path: '/login', query: { next: route.fullPath } })
}, { immediate: true })
</script>

<template>
  <ElConfigProvider :locale="zhCn">
    <a class="skip-link" href="#main-content">跳到主要内容</a>
    <RouterView />
    <FeedbackStack />
  </ElConfigProvider>
</template>
