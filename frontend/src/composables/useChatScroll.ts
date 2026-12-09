import { nextTick, ref } from 'vue'

export function useChatScroll(threshold = 72) {
  const log = ref<HTMLElement>()
  const nearBottom = ref(true)
  const hasNewMessage = ref(false)

  function trackScroll() {
    const area = log.value
    if (!area) return
    nearBottom.value = area.scrollHeight - area.scrollTop - area.clientHeight < threshold
    if (nearBottom.value) hasNewMessage.value = false
  }

  async function scrollToLatest() {
    await nextTick()
    if (log.value) log.value.scrollTop = log.value.scrollHeight
    trackScroll()
  }

  function onMessageAdded() {
    if (nearBottom.value) void scrollToLatest()
    else hasNewMessage.value = true
  }

  return {
    log,
    nearBottom,
    hasNewMessage,
    trackScroll,
    scrollToLatest,
    onMessageAdded,
  }
}
