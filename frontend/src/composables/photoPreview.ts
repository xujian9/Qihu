import { photoDataLimit } from '../domain/familyPhoto'

export const photoFileTypes = 'image/jpeg,image/png,image/webp'

export async function photoPreview(file: File) {
  if (!photoFileTypes.split(',').includes(file.type) || file.size > 12 * 1024 * 1024) {
    throw new Error('请选择 12 MB 以内的 JPG、PNG 或 WebP 照片。')
  }
  const bitmap = await createImageBitmap(file).catch(() => { throw new Error('无法读取这张照片，请换一张再试。') })
  try {
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('2d', { alpha: false })
    if (!context) throw new Error('当前浏览器无法生成照片预览。')
    for (const size of [1440, 1080, 800, 560]) {
      const ratio = Math.min(1, size / Math.max(bitmap.width, bitmap.height))
      canvas.width = Math.max(1, Math.round(bitmap.width * ratio))
      canvas.height = Math.max(1, Math.round(bitmap.height * ratio))
      context.fillStyle = '#ffffff'
      context.fillRect(0, 0, canvas.width, canvas.height)
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
      const image = canvas.toDataURL('image/jpeg', .83)
      if (image.startsWith('data:image/jpeg;') && image.length <= photoDataLimit) return image
    }
    throw new Error('照片预览仍然过大，请换一张再试。')
  } finally { bitmap.close() }
}
