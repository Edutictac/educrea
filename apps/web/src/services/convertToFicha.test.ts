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

  it('offers word searches but not crosswords, whose grid only the activity engine builds', () => {
    expect(CONVERTIBLE_TO_FICHA).toContain('sopa_letras')
    expect(CONVERTIBLE_TO_FICHA).not.toContain('crucigrama')
  })
})
