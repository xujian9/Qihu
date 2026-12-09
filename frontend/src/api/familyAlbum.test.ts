import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { familyAlbumApi } from './familyAlbum'
import { photoIntroduction } from '../domain/familyPhoto'
import { accounts } from '../mocks/seed'
import type { FamilyPhotoDraft } from '../types/album'

const draft: FamilyPhotoDraft = {
  title: '家中合照', confirmed: false, takenOn: '2023-04-16',
  imageUrl: 'data:image/jpeg;base64,/9j/2Q==',
  story: '午饭后在客厅拍摄。', people: [{ name: '演示家人', relation: '女儿' }], memoryIds: ['mem-1'],
}

beforeEach(() => {
  const entries = new Map<string, string>()
  vi.stubEnv('VITE_API_MODE', 'mock')
  vi.stubGlobal('localStorage', { getItem: (key: string) => entries.get(key) ?? null, setItem: (key: string, value: string) => entries.set(key, value) })
})
afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs() })

describe('family album mock', () => {
  it('keeps draft photos out of the elder homepage and narration until confirmed and selected', () => {
    const { photos: [created] } = familyAlbumApi.change(accounts.family, { type: 'save', photo: draft })
    expect(familyAlbumApi.memorySource(accounts.family, created.id)).toBeUndefined()
    expect(photoIntroduction(created)).toBe('')
    expect(() => familyAlbumApi.change(accounts.family, { type: 'homepage', id: created.id })).toThrow('确认')
    familyAlbumApi.change(accounts.family, { type: 'save', id: created.id, photo: { ...draft, confirmed: true } })
    expect(familyAlbumApi.memorySource(accounts.elder, created.id)).toBeUndefined()
    familyAlbumApi.change(accounts.family, { type: 'homepage', id: created.id })
    const photo = familyAlbumApi.homepage(accounts.elder)!
    expect(photo.id).toBe(created.id)
    expect(photoIntroduction(photo)).toContain('演示家人（女儿）')
    expect(familyAlbumApi.memorySource(accounts.elder, created.id)).toMatchObject({ elderId: 'lin', memoryIds: ['mem-1'] })
  })

  it('clears published visibility and memory source when confirmation is removed or the record is deleted', () => {
    const sample = familyAlbumApi.homepage(accounts.elder)!
    const { photos: [edited] } = familyAlbumApi.change(accounts.family, { type: 'save', id: sample.id, photo: draft })
    expect(edited.sample).toBe(false)
    expect(familyAlbumApi.homepage(accounts.elder)).toBeUndefined()
    expect(familyAlbumApi.memorySource(accounts.family, sample.id)).toBeUndefined()
    familyAlbumApi.change(accounts.family, { type: 'save', id: sample.id, photo: { ...draft, confirmed: true } })
    familyAlbumApi.change(accounts.family, { type: 'homepage', id: sample.id })
    familyAlbumApi.change(accounts.family, { type: 'remove', id: sample.id })
    expect(familyAlbumApi.homepage(accounts.elder)).toBeUndefined()
    expect(familyAlbumApi.manage(accounts.family)).toEqual({ photos: [], homepageId: null })
  })

  it('scopes albums to the mock elder and limits management to family', () => {
    expect(familyAlbumApi.homepage({ ...accounts.elder, elderId: 'other' })).toBeUndefined()
    expect(familyAlbumApi.manage({ ...accounts.family, elderId: 'other' }).photos).toEqual([])
    expect(() => familyAlbumApi.manage(accounts.admin)).toThrow('无法访问')
    expect(() => familyAlbumApi.change(accounts.elder, { type: 'homepage', id: null })).toThrow('无法访问')
  })
})
