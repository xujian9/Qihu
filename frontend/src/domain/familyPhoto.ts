import type { FamilyPhoto } from '../types/album'

export const albumLimit = 8
export const photoPeopleLimit = 8
export const photoDataLimit = 370_000

export function photoDate(value: string) {
  if (!value) return ''
  const [year, month, day] = value.split('-').map(Number)
  return `${year}年${month}月${day}日`
}

export function photoIntroduction(photo: FamilyPhoto) {
  if (!photo.confirmed || !photo.confirmedBy) return ''
  const when = photo.takenOn ? `拍摄于${photoDate(photo.takenOn)}。` : ''
  const people = photo.people.map(({ name, relation }) => `${name}（${relation}）`).join('、')
  return [
    `${photo.sample ? '这是演示相册里的样例照片' : '这张照片来自您的家庭相册'}，名字叫「${photo.title}」。`,
    when,
    people && `相册里记下的人有${people}。`,
    photo.story && `关于这张照片，相册里这样写：${photo.story}`,
  ].filter(Boolean).join('')
}
