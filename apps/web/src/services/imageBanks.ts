import { apiError } from '../i18n/apiErrors'
import type { Asset } from './assets'

// Free image banks searched server-side. The browser only talks to EduCrea; the API contacts the provider,
// validates the image and stores it in the project library with its attribution.
export type BankProvider = 'arasaac' | 'mulberry' | 'wikimedia' | 'inaturalist' | 'met' | 'openverse'

export const IMAGE_BANKS: { id: BankProvider; name: string }[] = [
  { id: 'arasaac', name: 'ARASAAC' },
  { id: 'mulberry', name: 'Mulberry' },
  { id: 'wikimedia', name: 'Wikimedia Commons' },
  { id: 'inaturalist', name: 'iNaturalist' },
  { id: 'met', name: 'The Met' },
  { id: 'openverse', name: 'Openverse' },
]

/** i18n key of the "this bank can be slow / has limits" notice shown while searching, if any. */
export function bankNoticeKey(provider: BankProvider): 'imageBankSlowOpenverse' | 'imageBankMetEnglish'
  | 'imageBankMulberry' | 'imageBankNature' | null {
  if (provider === 'openverse') return 'imageBankSlowOpenverse'
  if (provider === 'met') return 'imageBankMetEnglish'
  if (provider === 'mulberry') return 'imageBankMulberry'
  if (provider === 'inaturalist') return 'imageBankNature'
  return null
}

export function bankName(provider: BankProvider): string {
  return IMAGE_BANKS.find(bank => bank.id === provider)?.name ?? provider
}

export interface BankItem {
  provider: BankProvider
  id: number | string
  title: string
  keywords: string[]
  thumbnail_url: string
  content_url: string
  license: string
  license_url: string
  source_url: string
  credit: string
  media_type: string
  /** Only ARASAAC: categories and tags of the pictogram, in English. */
  topics?: string[]
}

export interface BankSearch {
  provider: string
  license: string
  license_url: string
  commercial_use: boolean
  items: BankItem[]
}

async function checked(response: Response): Promise<Response> {
  if (!response.ok) {
    const data = await response.json().catch(() => ({})) as { detail?: string }
    throw apiError(data.detail ?? `Error ${response.status}`)
  }
  return response
}

export async function searchImageBank(provider: BankProvider, query: string, language: string,
                                      signal?: AbortSignal): Promise<BankSearch> {
  const params = new URLSearchParams({ q: query, language })
  return await (await checked(await fetch(`/api/image-banks/${provider}/search?${params}`, { signal }))).json() as BankSearch
}

export async function importBankItem(projectId: string, item: BankItem, alt: string, csrf: string): Promise<Asset> {
  return await (await checked(await fetch(`/api/projects/${projectId}/assets/from-bank`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
    body: JSON.stringify({ provider: item.provider, id: item.id, alt }),
  }))).json() as Asset
}
