import { IMAGE_BANKS, bankName, searchImageBank, type BankItem, type BankProvider } from './imageBanks'

// One shape and one search call for the free image banks, used by «Ilustrar este recurso».
export type SourceId = BankProvider
export type SearchLanguage = 'es' | 'va' | 'en'

export interface HubItem {
  key: string
  source: SourceId
  title: string
  thumb: string
  license: string
  sourceName: string
  raw: BankItem
}

export const SOURCES: { id: SourceId; name: string }[] = IMAGE_BANKS

export function fromBank(item: BankItem): HubItem {
  return { key: `${item.provider}:${item.id}`, source: item.provider, title: item.title, thumb: item.thumbnail_url,
    license: item.license, sourceName: bankName(item.provider), raw: item }
}

export async function searchSource(source: SourceId, query: string, language: SearchLanguage): Promise<HubItem[]> {
  return (await searchImageBank(source, query, language)).items.map(fromBank)
}
