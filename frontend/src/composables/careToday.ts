import { onMounted, onScopeDispose, ref, watch } from 'vue'
import { errorMessage, mockMode } from '../api'
import { planning, type Plan, type TodayItem } from '../api/carePlanning'
import { useSession } from '../stores/session'

export function useCareToday() {
  const session = useSession()
  const items = ref<TodayItem[]>([])
  const suggestions = ref<Plan[]>([])
  const busy = ref(false)
  const error = ref('')
  let pending: AbortController | undefined
  let timer: ReturnType<typeof setInterval> | undefined

  async function load() {
    const account = session.account
    if (mockMode || account?.role !== 'elder' || !account.elderId || pending) return
    const request = new AbortController()
    pending = request
    busy.value = true
    error.value = ''
    try {
      const result = await planning.today(account, request.signal)
      if (request.signal.aborted) return
      items.value = result.items
      suggestions.value = result.suggestions
    } catch (reason) {
      if (request.signal.aborted) return
      items.value = []
      suggestions.value = []
      error.value = errorMessage(reason)
    } finally {
      if (pending === request) { pending = undefined; busy.value = false }
    }
  }

  function reset() {
    pending?.abort()
    pending = undefined
    busy.value = false
    items.value = []
    suggestions.value = []
    error.value = ''
  }

  function refresh() {
    reset()
    return load()
  }

  function focus() { if (!document.hidden) void load() }
  function pushed(event: MessageEvent) { if (event.data === 'qihu-care-reminder') void load() }
  watch(() => [session.epoch, session.account?.elderId], refresh, { immediate: true })
  onMounted(() => {
    timer = setInterval(focus, 30_000)
    window.addEventListener('focus', focus)
    document.addEventListener('visibilitychange', focus)
    navigator.serviceWorker?.addEventListener('message', pushed)
  })
  onScopeDispose(() => {
    reset()
    clearInterval(timer)
    window.removeEventListener('focus', focus)
    document.removeEventListener('visibilitychange', focus)
    navigator.serviceWorker?.removeEventListener('message', pushed)
  })
  return { items, suggestions, busy, error, load, refresh }
}
