import { afterEach, describe, expect, it, vi } from 'vitest'
import { importBankItem, searchImageBank, type BankItem } from './imageBanks'

const item: BankItem = {
  provider: 'openverse', id: '19b9a242-407f-42f9-98cc-dca245c58ae2', title: 'Casa', keywords: ['casa'],
  thumbnail_url: '/api/image-banks/openverse/19b9a242-407f-42f9-98cc-dca245c58ae2/thumbnail',
  content_url: '/api/image-banks/openverse/19b9a242-407f-42f9-98cc-dca245c58ae2/content',
  license: 'CC BY-SA 2.0', license_url: 'https://creativecommons.org/licenses/by-sa/2.0/',
  source_url: 'https://example.org/casa', credit: 'alvaro_qc · CC BY-SA 2.0', media_type: 'image/jpeg',
}

afterEach(() => vi.unstubAllGlobals())

describe('image banks service', () => {
  it('searches the selected provider with the query and language', async () => {
    const fetch = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response(JSON.stringify({ items: [item] }), { status: 200 }))
    vi.stubGlobal('fetch', fetch)
    const result = await searchImageBank('openverse', 'casa', 'es')
    expect(result.items[0].provider).toBe('openverse')
    const url = new URL(String(fetch.mock.calls[0][0]), 'https://example.org')
    expect(url.pathname).toBe('/api/image-banks/openverse/search')
    expect(url.searchParams.get('q')).toBe('casa')
    expect(url.searchParams.get('language')).toBe('es')
  })

  it('imports with the provider and id, without sending a client credit', async () => {
    const fetch = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response(JSON.stringify({ id: '1', path: 'imagenes/openverse-x.jpg' }), { status: 201 }))
    vi.stubGlobal('fetch', fetch)
    await importBankItem('project-1', item, 'Una casa', 'csrf-token')
    const [url, options] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/projects/project-1/assets/from-bank')
    expect(options.headers).toMatchObject({ 'X-CSRF-Token': 'csrf-token' })
    expect(JSON.parse(String(options.body))).toEqual({
      provider: 'openverse', id: '19b9a242-407f-42f9-98cc-dca245c58ae2', alt: 'Una casa',
    })
  })
})
