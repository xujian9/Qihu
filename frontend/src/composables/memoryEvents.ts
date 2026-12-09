import { onScopeDispose, watch } from 'vue'
import { mockMode } from '../api'
import { elderPath } from '../api/care'
import { useSession } from '../stores/session'

export const memoryViewEvent = 'qihu-memory-view-invalidated'

const HEARTBEAT_TIMEOUT_MS = 4500
const BASE_RETRY_DELAY_MS = 1500
const MAX_RETRY_DELAY_MS = 30_000

export function reconnectDelay(attempt: number, random = Math.random()): number {
  const step = Math.min(BASE_RETRY_DELAY_MS * (2 ** Math.max(0, attempt)), MAX_RETRY_DELAY_MS)
  const jitter = Math.round(step * 0.25 * Math.min(1, Math.max(0, random)))
  return step + jitter
}

export function connectMemoryEvents(invalidate: (online: boolean) => void) {
  const session = useSession()
  watch(() => [session.account, session.epoch] as const, ([account], _, cleanup) => {
    if (mockMode || !account?.elderId || account.role === 'admin') return
    const url = (import.meta.env.VITE_API_BASE_URL || '/api/v1') + elderPath(account) + '/memory-events'
    let stream: EventSource | undefined
    let timeout: ReturnType<typeof setTimeout> | undefined
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let revision = ''
    let current = true
    let offline = false
    let retryAttempt = 0

    const unavailable = () => {
      if (!current || offline) return
      revision = ''
      offline = true
      invalidate(false)
    }

    function disconnect() {
      clearTimeout(timeout)
      clearTimeout(retryTimer)
      stream?.close()
      stream = undefined
    }

    function scheduleReconnect() {
      if (!current || !navigator.onLine || document.hidden) return
      clearTimeout(retryTimer)
      const wait = reconnectDelay(retryAttempt++)
      retryTimer = setTimeout(() => {
        if (current && navigator.onLine && !document.hidden) connect()
      }, wait)
    }

    function lostNetwork() {
      unavailable()
      disconnect()
    }

    function handleOnline() {
      retryAttempt = 0
      connect()
    }

    function handleVisibility() {
      if (!current) return
      if (document.hidden) {
        clearTimeout(retryTimer)
      } else if (navigator.onLine && (!stream || offline)) {
        retryAttempt = 0
        connect()
      }
    }

    function connect() {
      disconnect()
      if (!current || !navigator.onLine) return
      const connection = new EventSource(url, { withCredentials: true })
      stream = connection
      const checkDeadline = () => {
        clearTimeout(timeout)
        timeout = setTimeout(() => {
          if (stream !== connection) return
          unavailable()
          disconnect()
          scheduleReconnect()
        }, HEARTBEAT_TIMEOUT_MS)
      }
      connection.addEventListener('invalidate', (raw) => {
        if (stream !== connection) return
        const token = (raw as MessageEvent<string>).data
        retryAttempt = 0
        checkDeadline()
        if (token === revision) return
        if (token === 'unavailable') return unavailable()
        revision = token
        offline = false
        invalidate(true)
      })
      connection.addEventListener('pulse', () => {
        if (stream !== connection) return
        retryAttempt = 0
        checkDeadline()
      })
      connection.onerror = () => {
        if (stream !== connection) return
        unavailable()
        disconnect()
        scheduleReconnect()
      }
      checkDeadline()
    }

    window.addEventListener('offline', lostNetwork)
    window.addEventListener('online', handleOnline)
    document.addEventListener('visibilitychange', handleVisibility)
    if (navigator.onLine) connect()
    else unavailable()

    cleanup(() => {
      current = false
      disconnect()
      window.removeEventListener('offline', lostNetwork)
      window.removeEventListener('online', handleOnline)
      document.removeEventListener('visibilitychange', handleVisibility)
    })
  }, { immediate: true })
}

export function onMemoryInvalidation(callback: (online: boolean) => void) {
  const listen = (event: Event) => callback((event as CustomEvent<boolean>).detail)
  window.addEventListener(memoryViewEvent, listen)
  onScopeDispose(() => window.removeEventListener(memoryViewEvent, listen))
}
