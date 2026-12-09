/* global self, clients, fetch, URL */
const today = '/elder/chat?view=today'

self.addEventListener('push', (event) => {
  event.waitUntil((async () => {
    let receipt
    try { receipt = event.data?.json() } catch { return }
    const uuid = /^[a-f0-9-]{36}$/
    if (!uuid.test(receipt?.notice ?? '') || !uuid.test(receipt?.generation ?? '')) return
    const submit = (body) => fetch('/api/v1/care-reminder-display', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body), credentials: 'omit', cache: 'no-store',
    })
    try {
      const permission = await submit(receipt)
      if (!permission.ok || !(await permission.json()).display) return
      let displayed = false
      try {
        await self.registration.showNotification('栖护 · 今日安排', {
          body: '您有一项今日安排。打开栖护查看。', tag: 'qihu-care-' + receipt.notice,
        })
        displayed = true
        for (const tab of await clients.matchAll({ type: 'window', includeUncontrolled: true })) {
          tab.postMessage('qihu-care-reminder')
        }
      } finally {
        await submit({ ...receipt, displayed })
      }
    } catch {
      // The durable in-site item remains available when the browser cannot display a notification.
    }
  })())
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  event.waitUntil((async () => {
    const tabs = await clients.matchAll({ type: 'window', includeUncontrolled: true })
    const tab = tabs.find((candidate) => candidate.url === new URL(today, self.location.origin).href)
    if (tab) return tab.focus()
    return clients.openWindow(today)
  })())
})
