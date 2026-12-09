import { transport } from './transport'

export type KnowledgeLibrary = 'medical_knowledge' | 'caregiving_guides' | 'communication' | 'safety_guides' | 'nutrition_sleep' | 'caregiver_support'
export type KnowledgeCorpus = KnowledgeLibrary | 'all'
export type KnowledgeJurisdiction = 'CN' | 'CN-BJ' | 'CN-SH' | 'CN-HK' | 'GB-ENG' | 'US' | 'OTHER'

interface LibraryStatus {
  files: number
  reviewed: number
  approved: number
  indexed: number
  chunks: number
  release?: string
  categories: string[]
  ready: boolean
}

export interface MedicalStatus {
  status: 'ready' | 'unavailable' | 'not_built'
  release?: string
  model?: string
  built_at?: string
  documents: number
  approved: number
  chunks: number
  categories: string[]
  libraries: Record<KnowledgeLibrary, LibraryStatus>
}

export interface MedicalDocument {
  id: string
  title: string
  file: string
  publisher: string
  source_url: string
  date: string
  date_kind: string
  language: string
  category: string
  corpus: KnowledgeLibrary
  topics?: string[]
  attribution?: string
  admitted_locators?: string[]
  license: string
  license_url: string
  review: string
  indexed: boolean
  note: string
  pages: number
  chunks: number
  blank_pages: number[]
  potential_scan_pages: number[]
  authority?: string
  source_verification?: string
  source_check_note?: string
  reference_url?: string
  integrity?: string
  document_quality_note?: string
  freshness?: string
  document_version?: string
  publication_date?: string
  source_page_date?: string
  effective_date?: string
  jurisdiction?: KnowledgeJurisdiction
  expires_on?: string
  reuse_status?: string
  index_state?: string
  admission_reason?: string
  admission_requirements?: string
  admitted_pages?: number[]
  reviewed_on?: string
}

export interface MedicalEvidence {
  id: string
  document_id: string
  title: string
  text: string
  page: number | null
  locator: string
  file: string
  corpus: KnowledgeLibrary
  attribution: string
  license_url?: string
  source_url: string
  publisher: string
  language: string
  category: string
  score: number
  jurisdiction?: KnowledgeJurisdiction
  effective_date?: string
  expires_on?: string
}

export interface MedicalAnswer {
  status: 'answered' | 'partial' | 'insufficient' | 'needs_clinician'
  answer: string
  evidence: MedicalEvidence[]
  latency_ms: number
  notice?: string
  source_reviews?: Array<{ intent_id: string; sources: Array<{
    id: string; source_url: string; locator: string; published_or_updated: string; date_kind: string; document_version: string;
    jurisdiction: string; effective_date: string; expires_on: string; topics: string[]
  }> }>
  intents?: Array<{ id: string; query: string; status: 'supported' | 'insufficient'; evidence_ids: string[]; selection?: { basis?: string } }>
}

export const medicalKnowledge = {
  async status() { return (await transport.get<MedicalStatus>('/knowledge/status')).data },
  async documents(corpus: KnowledgeCorpus = 'medical_knowledge') {
    const items: MedicalDocument[] = []
    const size = 100
    for (let page = 1; ; page += 1) {
      const { data } = await transport.get<{ items: MedicalDocument[]; total: number }>('/knowledge/documents', {
        params: { size, page, corpus },
      })
      items.push(...data.items)
      if (items.length >= data.total || !data.items.length) return items
    }
  },
  async document(id: string) { return (await transport.get<MedicalDocument>('/knowledge/documents/' + encodeURIComponent(id))).data },
  async retrieve(query: string, corpus: KnowledgeCorpus = 'medical_knowledge', category?: string, jurisdiction?: KnowledgeJurisdiction) {
    return (await transport.post<{ items: MedicalEvidence[]; latency_ms: number; notice?: string }>('/knowledge/retrieve', { query, corpus, category, jurisdiction, top_k: 5 })).data
  },
  async answer(query: string, corpus: KnowledgeCorpus = 'medical_knowledge', category?: string, jurisdiction?: KnowledgeJurisdiction) {
    return (await transport.post<MedicalAnswer>('/knowledge/answer', { query, corpus, category, jurisdiction })).data
  },
}
