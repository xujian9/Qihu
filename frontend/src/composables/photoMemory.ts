import { onMounted, onScopeDispose, ref } from 'vue'
import { experience } from '../api/experience'
import { photoInvalidationKey } from '../domain/photoInvalidation'
import { useSession } from '../stores/session'
import { onMemoryInvalidation } from './memoryEvents'
import type { Account } from '../types'

export function usePhotoMemory(onInvalidate: () => void = () => {}) {
  const session = useSession()
  const answer = ref('')
  const busy = ref(false)
  const failed = ref(false)
  let active: AbortController | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let expiry: ReturnType<typeof setTimeout> | undefined
  let signature = ''

  function clear() {
    active?.abort()
    active = undefined
    clearTimeout(timer)
    clearTimeout(expiry)
    signature = ''
    answer.value = ''
    busy.value = failed.value = false
    onInvalidate()
  }

  async function load(account: Account, photoId: string, guard: () => boolean, refresh = false) {
    if (!refresh) clear()
    if (!session.memoryOnline) { failed.value = true; return }
    const request = new AbortController()
    active = request
    busy.value = !refresh
    const deadline = setTimeout(() => request.abort(), 2500)
    const started = performance.now()
    try {
      const result = await experience.photoStory(account, photoId, request.signal)
      if (active !== request || !guard()) return
      const next = JSON.stringify([result.photo_version, result.facts?.map(({ id, revision }) => [id, revision])])
      if (signature && signature !== next) onInvalidate()
      signature = next
      answer.value = result.answer
      clearTimeout(expiry)
      expiry = setTimeout(() => { clear(); failed.value = true }, 4000 - (performance.now() - started))
      timer = setTimeout(() => {
        if (guard()) void load(account, photoId, guard, true)
        else clear()
      }, 1800)
    } catch {
      if (active === request) { clear(); failed.value = true }
    } finally {
      clearTimeout(deadline)
      if (active === request) { active = undefined; busy.value = false }
    }
  }

  function storageChanged(event: StorageEvent) { if (event.key === photoInvalidationKey) clear() }
  onMemoryInvalidation(clear)
  onMounted(() => {
    window.addEventListener('storage', storageChanged)
    window.addEventListener(photoInvalidationKey, clear)
  })
  onScopeDispose(() => {
    window.removeEventListener('storage', storageChanged)
    window.removeEventListener(photoInvalidationKey, clear)
    clear()
  })
  return { answer, busy, failed, load, clear }
}
