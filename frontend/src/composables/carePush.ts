import { onMounted, onScopeDispose, ref, watch } from 'vue'
import { planning, type CarePush } from '../api/carePlanning'
import { useSession } from '../stores/session'

const key = 'qihu-care-device'
export function careDevice() { return localStorage.getItem(key) }

export function useCarePush() {
  const session = useSession()
  const available = typeof Notification !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window
  const state = ref<CarePush>()
  const busy = ref(false)
  const message = ref('')

  async function refresh() {
    const account = session.account
    if (!available || account?.role !== 'elder' || !account.elderId) return
    const epoch = session.epoch
    try {
      let id = careDevice()
      if (!id) { id = crypto.randomUUID(); localStorage.setItem(key, id) }
      const result = await planning.push(account, id)
      if (result.enabled && Notification.permission !== 'granted') {
        await planning.disablePush(account, id)
        result.enabled = false
      }
      if (session.epoch === epoch) state.value = result
    } catch { if (session.epoch === epoch) state.value = undefined }
  }

  async function toggle() {
    const account = session.account
    const id = careDevice()
    const config = state.value
    if (!available || account?.role !== 'elder' || !id || !config || busy.value) return
    busy.value = true
    message.value = ''
    try {
      if (config.enabled) {
        await planning.disablePush(account, id)
        const existing = await navigator.serviceWorker.getRegistration('/elder/')
        await (await existing?.pushManager.getSubscription())?.unsubscribe()
        for (const notice of await existing?.getNotifications() ?? []) notice.close()
      } else if (config.public_key) {
        if (await Notification.requestPermission() !== 'granted') {
          message.value = '浏览器没有允许通知。仍可在今日安排里查看提醒。'
          return
        }
        const registration = await navigator.serviceWorker.register('/elder/care-reminder-sw.js', { scope: '/elder/' })
        for (let check = 0; !registration.active && check < 50; check++) {
          await new Promise(resolve => setTimeout(resolve, 100))
        }
        if (!registration.active) throw new Error('Service worker activation timed out')
        if (session.account !== account) return
        const subscription = await registration.pushManager.getSubscription() ?? await registration.pushManager.subscribe({
          userVisibleOnly: true, applicationServerKey: config.public_key,
        })
        const { endpoint, keys } = subscription.toJSON()
        if (!endpoint || !keys?.auth || !keys.p256dh) throw new Error('Invalid browser subscription')
        if (session.account === account) await planning.enablePush(account, id, { endpoint, auth: keys.auth, p256dh: keys.p256dh })
      }
    } catch {
      message.value = '系统通知暂时无法设置。仍可在今日安排里查看提醒。'
    } finally { busy.value = false; await refresh() }
  }

  watch(() => session.epoch, () => { state.value = undefined; void refresh() })
  onMounted(() => { void refresh(); window.addEventListener('focus', refresh) })
  onScopeDispose(() => window.removeEventListener('focus', refresh))
  return { available, state, busy, message, toggle }
}
