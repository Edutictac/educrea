import { afterEach, describe, expect, it, vi } from 'vitest'
import { CONVERTIBLE_TO_FICHA, convertToFicha } from './templates'

afterEach(() => vi.unstubAllGlobals())

describe('convertToFicha', () => {
  it('posts with the CSRF token and returns the new file', async () => {
    const request = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: 'f', path: 'ficha.md', version: 1 }), { status: 200 }))
    vi.stubGlobal('fetch', request)
    expect(await convertToFicha('p', 'token')).toEqual({ id: 'f', path: 'ficha.md', version: 1 })
    expect(request).toHaveBeenCalledWith('/api/projects/p/convert/ficha', { method: 'POST', headers: { 'X-CSRF-Token': 'token' } })
  })

  it('offers both word puzzles but no documents', () => {
    expect(CONVERTIBLE_TO_FICHA).toEqual(expect.arrayContaining(['sopa_letras', 'crucigrama']))
    expect(CONVERTIBLE_TO_FICHA).not.toContain('ficha')
  })
})
