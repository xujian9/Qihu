export const photoInvalidationKey = 'qihu-photo-authorization-changed'

export function notifyPhotoInvalidation() {
  try { localStorage.setItem(photoInvalidationKey, crypto.randomUUID()) } catch { /* Revalidation remains available. */ }
  window.dispatchEvent(new Event(photoInvalidationKey))
}
