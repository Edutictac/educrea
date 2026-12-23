import { afterEach, describe, expect, it, vi } from 'vitest'
import { MAX_PICTOGRAMS, illustrationTarget, pictogramsForIdeas, savePicked, templateIllustrable, togglePick } from './illustrations'

describe('illustrations', () => {
  it('targets the file that holds the content, like the API', () => {
    expect(illustrationTarget({ kind: 'actividad', template: 'infografia' })).toBe('infografia.html')
    expect(illustrationTarget({ kind: 'ficha', template: 'ficha' })).toBe('ficha.md')
    expect(illustrationTarget({ kind: 'situacion' })).toBe('situacion.md')
    expect(illustrationTarget({ kind: 'actividad', template: 'tarjetas' })).toBe('datos.js')
    expect(illustrationTarget({ kind: 'actividad', template: 'sopa_letras' })).toBeNull()
    expect(illustrationTarget({ kind: 'actividad' })).toBeNull()
  })

  it('trusts the catalog flag and falls back for older APIs', () => {
    expect(templateIllustrable({ id: 'infografia', illustrable: true })).toBe(true)
    expect(templateIllustrable({ id: 'tarjetas', illustrable: false })).toBe(false)
    expect(templateIllustrable({ id: 'crucigrama' })).toBe(false)
    expect(templateIllustrable({ id: 'infografia' })).toBe(true)
  })
})

describe('included images', () => {
  it('counts IA EduCrea images only for its model', async () => {
    const { includedLeft } = await import('./images')
    const status = { configured: true, default: 'm', models: [], budget: { monthly_limit_microusd: 0, spent_or_reserved_microusd: 0 },
      included: { model: 'm', weekly_limit: 10, used: 3, remaining: 7, renews_at: '' } } as never
    expect(includedLeft(status, 'm')).toBe(7)
    expect(includedLeft(status, 'other')).toBeNull()
    expect(includedLeft(null, 'm')).toBeNull()
  })
})

describe('api errors in Valencian', () => {
  it('translates illustration and IA EduCrea messages', async () => {
    const { locale } = await import('../i18n')
    const { apiMessage } = await import('../i18n/apiErrors')
    const previous = locale.value
    locale.value = 'va'
    expect(apiMessage('Configura una IA gratuita para que pueda describir las ilustraciones'))
      .toBe('Configura una IA gratuïta perquè puga descriure les il·lustracions')
    expect(apiMessage('Mensaje desconocido')).toBe('Mensaje desconocido')
    locale.value = previous
  })
})

describe('pictograms first', () => {
  afterEach(() => vi.unstubAllGlobals())
  const item = (id: number, source = 'arasaac') => ({ key: `${source}:${id}`, source, title: String(id), raw: { provider: source, id } }) as never

  it('combines pictograms in the order they are picked and replaces any other image', () => {
    let picked = togglePick(togglePick([], item(1)), item(2))
    expect(picked.map(known => known.key)).toEqual(['arasaac:1', 'arasaac:2'])
    expect(togglePick(picked, item(1)).map(known => known.key)).toEqual(['arasaac:2'])
    expect(togglePick(picked, item(9, 'wikimedia')).map(known => known.key)).toEqual(['wikimedia:9'])
    expect(togglePick([item(9, 'wikimedia')], item(1)).map(known => known.key)).toEqual(['arasaac:1'])
    for (const id of [3, 4, 5]) picked = togglePick(picked, item(id))
    expect(picked).toHaveLength(MAX_PICTOGRAMS)
  })

  it('looks up every word, preselects the first result of each and survives a failing search', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const q = new URL(url, 'http://x').searchParams.get('q')
      if (q === 'falla') return new Response('{}', { status: 502 })
      const base = q === 'regar' ? 10 : 20
      return new Response(JSON.stringify({ items: [0, 1, 2, 3, 4, 5].map(n => ({ provider: 'arasaac', id: base + n, title: q, keywords: [] })) }))
    }))
    const [found] = await pictogramsForIdeas([['regar', 'falla', 'planta']], 'va')
    expect(found.picked.map(known => known.key)).toEqual(['arasaac:10', 'arasaac:20'])
    expect(found.options).toHaveLength(8)
  })

  it('prefers the exact word and falls back to its Spanish equivalent', async () => {
    const results: Record<string, [number, string][]> = {
      'ca:tomaca': [[1, 'pa amb tomàquet']], 'es:tomate': [[2, 'salsa de tomate'], [3, 'tomate']], 'ca:sol': [[4, 'solar'], [5, 'Sol']], 'ca:xiqueta': [], 'es:niña': [[6, 'niña']] }
    const asked: string[] = []
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const params = new URL(url, 'http://x').searchParams
      const key = `${params.get('language') === 'es' ? 'es' : 'ca'}:${params.get('q')}`
      asked.push(key)
      return new Response(JSON.stringify({ items: (results[key] ?? []).map(([id, title]) => ({ provider: 'arasaac', id, title, keywords: [] })) }))
    }))
    const [found] = await pictogramsForIdeas([['xiqueta=niña', 'tomaca=tomate', 'sol=sol']], 'va')
    expect(found.picked.map(known => known.key)).toEqual(['arasaac:6', 'arasaac:3', 'arasaac:5'])
    expect(asked).toContain('es:sol')
  })

  it('prefers the pictogram that means the same in both languages', async () => {
    // In Valencian «terra» is also the floor; only one of its pictograms is «tierra» in Spanish.
    const ids: Record<string, number[]> = { terra: [2575, 3160], tierra: [3160, 30014] }
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const q = new URL(url, 'http://x').searchParams.get('q') ?? ''
      return new Response(JSON.stringify({ items: ids[q].map(id => ({ provider: 'arasaac', id, title: q, keywords: [] })) }))
    }))
    const [found] = await pictogramsForIdeas([['terra=tierra']], 'va')
    expect(found.picked.map(known => known.key)).toEqual(['arasaac:3160'])
    expect(found.options.map(known => known.key)).toEqual(['arasaac:3160', 'arasaac:2575', 'arasaac:30014'])
  })

  it('chooses the sense that fits the other ideas, and keeps the bank order without topics', async () => {
    const rows: Record<string, [number, string[]][]> = { 'ratón': [[1, ['mammal', 'animal']], [2, ['hardware', 'computing']]],
      teclado: [[3, ['hardware', 'computing']]], gato: [[4, ['mammal', 'animal']]], cortar: [[5, ['verb']], [6, ['verb', 'cutlery']]] }
    const fetcher = vi.fn(async (url: string) => {
      const q = new URL(url, 'http://x').searchParams.get('q') ?? ''
      return new Response(JSON.stringify({ items: rows[q].map(([id, topics]) => ({ provider: 'arasaac', id, title: q, keywords: [], topics })) }))
    })
    vi.stubGlobal('fetch', fetcher)
    const keys = async (ideas: string[][]) => (await pictogramsForIdeas(ideas, 'es')).map(found => found.picked.map(known => known.key))
    expect(await keys([['ratón'], ['teclado']])).toEqual([['arasaac:2'], ['arasaac:3']])
    expect(await keys([['ratón', 'gato'], ['cortar']])).toEqual([['arasaac:1', 'arasaac:4'], ['arasaac:5']])
    fetcher.mockClear()
    expect(await keys([['ratón'], ['ratón']])).toEqual([['arasaac:1'], ['arasaac:1']])
    expect(fetcher).toHaveBeenCalledTimes(1)
    for (const row of Object.values(rows)) for (const entry of row) entry[1] = []
    expect(await keys([['ratón'], ['teclado']])).toEqual([['arasaac:1'], ['arasaac:3']])
  })

  it('leaves narrower senses behind and accepts the other names of a pictogram', async () => {
    const rows: Record<string, [number, string[]][]> = { seure: [[1, ['seure', 'seure al vàter']], [2, ['seure a la cadira']]], sentar: [[3, ['sentar']]],
      crio: [[4, ['criollo']], [5, ['niño', 'crío']]] }
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const q = new URL(url, 'http://x').searchParams.get('q') ?? ''
      return new Response(JSON.stringify({ items: rows[q].map(([id, keywords]) => ({ provider: 'arasaac', id, title: keywords[0], keywords })) }))
    }))
    const [sit] = await pictogramsForIdeas([['seure=sentar']], 'va')
    expect(sit.options.map(known => known.key)).toEqual(['arasaac:3', 'arasaac:1', 'arasaac:2'])
    expect((await pictogramsForIdeas([['crio']], 'es'))[0].picked[0].key).toBe('arasaac:5')
  })

  it('saves a strip in one call and reuses an image the project already has', async () => {
    const fetcher = vi.fn(async (_url: string, _init?: RequestInit) => new Response(JSON.stringify({ path: 'imagenes/tira.png' })))
    vi.stubGlobal('fetch', fetcher)
    expect(await savePicked('p', [item(1), item(2)], 'alt', true, 'c')).toBe('imagenes/tira.png')
    expect(fetcher.mock.calls[0][0]).toContain('/assets/pictogram-strip')
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({ ids: [1, 2], alt: 'alt', arrows: true })
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: 'Esta imagen ya está en el proyecto como imagenes/arasaac-1.png' }), { status: 409 })))
    expect(await savePicked('p', [item(1)], 'alt', false, 'c')).toBe('imagenes/arasaac-1.png')
  })
})
