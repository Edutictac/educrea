import { afterEach, describe, expect, it, vi } from 'vitest'
import { briefQueries, importedBankIds, importedBankKeys, suggestImages } from './imageSuggestions'
import type { Asset } from './assets'

const asset = (id: string, path: string): Asset => ({ id, path, media_type: 'image/png', size: 1, alt: '', credit: '' })

const item = (id: number, title: string) => ({
  provider: 'arasaac' as const, id, title, keywords: [title], thumbnail_url: `/t/${id}`, content_url: `/c/${id}`,
  license: 'CC BY-NC-SA 4.0', license_url: 'https://creativecommons.org/licenses/by-nc-sa/4.0/',
  source_url: `https://arasaac.org/pictograms/${id}`, credit: 'Sergio Palao / ARASAAC / CC BY-NC-SA 4.0',
  media_type: 'image/png',
})

afterEach(() => vi.unstubAllGlobals())

describe('briefQueries', () => {
  it('uses the title, area and challenge before generic instructions', () => {
    const queries = briefQueries({
      title: 'El ciclo del agua', area: 'Ciencias de la naturaleza',
      challenge: '¿Cómo llega el agua a casa?', instructions: 'Crea una actividad para el alumnado de primaria',
    })
    expect(queries).toEqual(['ciclo', 'agua', 'ciencias', 'llega'])
  })

  it('removes stopwords, short words and duplicates, and respects the limit', () => {
    expect(briefQueries({ title: 'La casa de la casa', area: 'de el', instructions: 'sol mar' }, 3))
      .toEqual(['casa', 'sol', 'mar'])
    expect(briefQueries({ title: 'pan' }, 4)).toEqual(['pan'])
  })
})

describe('importedBankIds', () => {
  it('reads the ARASAAC id from the project path and ignores other assets', () => {
    const ids = importedBankIds([asset('1', 'imagenes/arasaac-2249.png'), asset('2', 'imagenes/trompeta.png'),
      asset('3', 'imagenes/arasaac-12.jpg')])
    expect([...ids]).toEqual([2249])
  })
  it('builds provider keys for ARASAAC and Openverse assets', () => {
    const keys = importedBankKeys([asset('1', 'imagenes/arasaac-2249.png'),
      asset('2', 'imagenes/openverse-19b9a242-407f-42f9-98cc-dca245c58ae2.jpg'),
      asset('3', 'imagenes/trompeta.png')])
    expect([...keys]).toEqual(['arasaac:2249', 'openverse:19b9a242-407f-42f9-98cc-dca245c58ae2'])
  })
  it('recognises Wikimedia, Met, Mulberry and iNaturalist imports', () => {
    const keys = importedBankKeys([asset('1', 'imagenes/wikimedia-17009186.jpg'), asset('2', 'imagenes/met-552027.jpg'),
      asset('5', 'imagenes/mulberry-688476.png'), asset('6', 'imagenes/inaturalist-70.jpg'),
      asset('7', 'imagenes/inaturalist-t51-2.jpg')])
    expect([...keys]).toEqual(['wikimedia:17009186', 'met:552027', 'mulberry:688476', 'inaturalist:70', 'inaturalist:t51-2'])
  })
})

describe('suggestImages', () => {
  it('merges searches, deduplicates and excludes imported images', async () => {
    const responses: Record<string, unknown> = {
      casa: [item(1, 'casa'), item(2, 'edificio')],
      agua: [item(2, 'edificio'), item(3, 'agua')],
    }
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const query = new URL(url, 'https://example.org').searchParams.get('q') ?? ''
      return new Response(JSON.stringify({ items: responses[query] ?? [] }), { status: 200 })
    }))
    const result = await suggestImages(['casa', 'agua'], 'es', new Set(['arasaac:3']))
    expect(result.queries).toEqual(['casa', 'agua'])
    expect(result.items.map(entry => entry.id)).toEqual([1, 2])
    expect(result.failed).toEqual([])
  })

  it('keeps the other results when one search fails and reports the failed term', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const query = new URL(url, 'https://example.org').searchParams.get('q')
      if (query === 'roto') return new Response(JSON.stringify({ detail: 'sin conexión' }), { status: 502 })
      return new Response(JSON.stringify({ items: [item(7, 'sol')] }), { status: 200 })
    }))
    const result = await suggestImages(['roto', 'sol'], 'va', new Set())
    expect(result.items.map(entry => entry.id)).toEqual([7])
    expect(result.failed).toEqual(['roto'])
    expect(result.queries).toEqual(['sol'])
  })
})
