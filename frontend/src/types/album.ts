import type { Account } from './index'

export interface PhotoPerson { name: string; relation: string }

export interface FamilyPhotoDraft {
  title: string
  imageUrl: string
  takenOn: string
  story: string
  people: PhotoPerson[]
  confirmed: boolean
  memoryIds: string[]
}

export interface FamilyPhoto extends FamilyPhotoDraft {
  id: string
  sample: boolean
  confirmedBy?: string
}

export interface FamilyAlbum { photos: FamilyPhoto[]; homepageId: string | null }

export type AlbumAction =
  | { type: 'save'; id?: string; photo: FamilyPhotoDraft }
  | { type: 'homepage'; id: string | null }
  | { type: 'remove'; id: string }

export interface PhotoMemorySource {
  kind: 'family-photo'
  elderId: string
  photoId: string
  title: string
  takenOn: string
  story: string
  people: PhotoPerson[]
  confirmedBy: string
  memoryIds: string[]
  sample: boolean
}

// A future service must authorize the elder scope and enforce deletion of the photo and its references.
export interface FamilyAlbumApi {
  manage(account: Account): FamilyAlbum
  change(account: Account, action: AlbumAction): FamilyAlbum
  homepage(account: Account): FamilyPhoto | undefined
  memorySource(account: Account, photoId: string): PhotoMemorySource | undefined
}
