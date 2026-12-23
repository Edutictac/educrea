import { afterEach, describe, expect, it, vi } from 'vitest'
import { includedNoticeFaq } from '../i18n/landing'
import { includedNotice, type IncludedNotice } from './includedNotice'

const active: IncludedNotice = { provider: 'azure', gemini_fallback: false, credit: { es: 'Frase.', va: 'Frase va.', en: '' } }
afterEach(() => vi.unstubAllGlobals())

describe('included AI notice', () => {
  it('stays hidden when the service is inactive, fails or predates the endpoint', async () => {
    for (const response of [new Response('null'), new Response('{}', { status: 404 }), new Response('<html>')]) {
      vi.stubGlobal('fetch', vi.fn(async () => response))
      expect(await includedNotice()).toBeNull()
    }
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('offline') }))
    expect(await includedNotice()).toBeNull()
    expect(includedNoticeFaq(null, 'va')).toBeNull()
  })
  it('names Azure, adds the configured credit and mentions Gemini only with the fallback', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(active))))
    expect(await includedNotice()).toEqual(active)
    for (const language of ['es', 'va', 'ca', 'en'] as const) {
      const answer = includedNoticeFaq(active, language)!.a
      expect(answer).toContain('Microsoft Azure')
      expect(answer).not.toContain('Gemini')
      expect(answer).not.toContain('  ')
      expect(includedNoticeFaq({ ...active, gemini_fallback: true }, language)!.a).toContain('Google Gemini')
    }
    expect(includedNoticeFaq(active, 'es')!.a).toContain(' Frase. ')
    expect(includedNoticeFaq(active, 'ca')!.a).toContain(' Frase va. ')
  })
})
