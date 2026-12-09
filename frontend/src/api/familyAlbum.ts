import { mockMode } from './index'
import { RequestError } from './errors'
import sampleImage from '../assets/family-album-sample.jpg'
import { albumLimit, photoDataLimit, photoPeopleLimit } from '../domain/familyPhoto'
import { notifyPhotoInvalidation } from '../domain/photoInvalidation'
import type { Account } from '../types'
import type { AlbumAction, FamilyAlbum, FamilyAlbumApi } from '../types/album'
import { elderPath } from './care'
import { transport } from './transport'

const sampleId = 'spring-family-sample'
const empty = (): FamilyAlbum => ({ photos: [], homepageId: null })

function scope(account: Account, role: 'family' | 'elder') {
  if (account.role !== role || !account.elderId) throw new RequestError(403, '当前身份无法访问该相册。')
  return account.elderId
}

export const albumStorageKey = (elderId: string) => `qihu-p0-family-album:${elderId}`

function read(elderId: string): FamilyAlbum {
  if (!mockMode) return empty()
  const value = localStorage.getItem(albumStorageKey(elderId))
  if (value) return JSON.parse(value) as FamilyAlbum
  if (elderId !== 'lin') return empty()
  return {
    homepageId: sampleId,
    photos: [{
      id: sampleId, sample: true, imageUrl: sampleImage, title: '春日里的全家福', takenOn: '2023-04-16',
      story: '那天下午，孩子们回家吃饭。饭后大家坐在客厅里，一起拍下了这张合照。',
      people: [{ name: '陈敏', relation: '女儿' }, { name: '林阿姨', relation: '本人' }, { name: '陈浩', relation: '儿子' }],
      confirmed: true, confirmedBy: '演示家属', memoryIds: [],
    }],
  }
}

function published(album: FamilyAlbum) {
  return album.photos.find((photo) => photo.id === album.homepageId && photo.confirmed && photo.confirmedBy)
}

function update(album: FamilyAlbum, account: Account, action: AlbumAction) {
  if (action.type === 'homepage') {
    const photo = album.photos.find((item) => item.id === action.id)
    if (action.id !== null && (!photo?.confirmed || !photo.confirmedBy)) throw new RequestError(400, '请先确认照片资料与展示许可。')
    album.homepageId = action.id
    return
  }

  const index = album.photos.findIndex((photo) => photo.id === action.id)
  const current = album.photos[index]
  if (action.id !== undefined && !current) throw new RequestError(404, '这张照片已移除，请刷新相册。')
  if (action.type === 'remove') {
    album.photos.splice(index, 1)
    if (current?.id === album.homepageId) album.homepageId = null
    return
  }

  if (!current && album.photos.length >= albumLimit) throw new RequestError(400, `相册最多保存 ${albumLimit} 张照片。`)
  const { photo } = action
  const title = photo.title.trim()
  const story = photo.story.trim()
  const people = photo.people.map(({ name, relation }) => ({ name: name.trim(), relation: relation.trim() }))
    .filter(({ name, relation }) => name || relation)
  if (!title || title.length > 60 || story.length > 500 || people.length > photoPeopleLimit ||
    people.some(({ name, relation }) => !name || !relation || name.length > 36 || relation.length > 30)) {
    throw new RequestError(400, '请填写照片标题，以及每位已填写人物的姓名和关系。')
  }
  if (photo.takenOn && (!/^\d{4}-\d{2}-\d{2}$/.test(photo.takenOn) || Number.isNaN(Date.parse(photo.takenOn)) || new Date(photo.takenOn).toISOString().slice(0, 10) !== photo.takenOn)) {
    throw new RequestError(400, '请填写有效的拍摄日期。')
  }
  if (photo.imageUrl !== current?.imageUrl && (photo.imageUrl.length > photoDataLimit || !/^data:image\/jpeg;base64,[A-Za-z0-9+/]+=*$/.test(photo.imageUrl))) {
    throw new RequestError(400, '请选择有效的照片。')
  }
  const saved = {
    ...photo, id: current?.id ?? crypto.randomUUID(), title, story, people,
    sample: Boolean(current?.sample && current.imageUrl === photo.imageUrl),
    confirmedBy: photo.confirmed ? account.name : undefined,
    memoryIds: photo.confirmed ? [...new Set(photo.memoryIds)].slice(0, 3) : [],
  }
  if (current) album.photos[index] = saved
  else album.photos.unshift(saved)
  if (!saved.confirmed && album.homepageId === saved.id) album.homepageId = null
}

export const familyAlbumApi: FamilyAlbumApi = {
  manage(account) { return read(scope(account, 'family')) },
  change(account, action) {
    const elderId = scope(account, 'family')
    if (!mockMode) throw new RequestError(501, '家庭相册服务待接入。')
    const album = read(elderId)
    update(album, account, action)
    try { localStorage.setItem(albumStorageKey(elderId), JSON.stringify(album)) }
    catch { throw new RequestError(507, '本机存储空间不足，请先移除不用的演示照片。') }
    return album
  },
  homepage(account) { return published(read(scope(account, 'elder'))) },
  memorySource(account, photoId) {
    if (account.role !== 'family' && account.role !== 'elder') return undefined
    const elderId = scope(account, account.role)
    const album = read(elderId)
    const photo = account.role === 'family' ? album.photos.find(({ id }) => id === photoId) : published(album)
    if (photo?.id !== photoId || !photo.confirmed || !photo.confirmedBy) return undefined
    return {
      kind: 'family-photo', elderId, photoId, title: photo.title, takenOn: photo.takenOn, story: photo.story,
      people: photo.people, confirmedBy: photo.confirmedBy, memoryIds: photo.memoryIds, sample: photo.sample,
    }
  },
}

export async function fetchAlbum(account: Account) {
  if (mockMode) return familyAlbumApi.manage(account)
  const result = (await transport.get<FamilyAlbum>(`${elderPath(account)}/photos`)).data
  return { ...result, photos: result.photos.map((item) => ({ ...item, takenOn: item.takenOn ?? '' })) }
}

export async function changeAlbum(account: Account, action: AlbumAction) {
  if (mockMode) return familyAlbumApi.change(account, action)
  const path = `${elderPath(account)}/photos`
  if (action.type === 'remove') await transport.delete(`${path}/${action.id}`)
  else if (action.type === 'homepage') await transport.put(`${path}/homepage`, { id: action.id })
  else {
    const { imageUrl, ...fields } = action.photo
    const metadata = { ...fields, takenOn: fields.takenOn || null, people: fields.people.filter((item) => item.name || item.relation) }
    if (imageUrl.startsWith('data:image/jpeg;')) {
      const form = new FormData()
      form.set('metadata', JSON.stringify(metadata))
      form.set('image', await (await fetch(imageUrl)).blob(), 'photo.jpg')
      if (action.id) await transport.put(`${path}/${action.id}/content`, form)
      else await transport.post(path, form)
    } else if (action.id) await transport.patch(`${path}/${action.id}`, metadata)
    else throw new RequestError(400, '请选择要上传的照片。')
  }
  notifyPhotoInvalidation()
  return fetchAlbum(account)
}
