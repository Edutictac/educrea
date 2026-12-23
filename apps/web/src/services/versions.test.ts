import { afterEach, describe, expect, it, vi } from 'vitest'
import { downloadVersions, VersionsImpossible } from './versions'

afterEach(() => vi.unstubAllGlobals())

describe('downloadVersions', () => {
  it('downloads the PDF without leaving the editor', async () => {
    const link = { href: '', download: '', click: vi.fn(), remove: vi.fn() }
    vi.stubGlobal('document', { createElement: () => link, body: { append: vi.fn() } })
    const request = vi.fn().mockResolvedValue(new Response('%PDF-1.7', { status: 200 }))
    vi.stubGlobal('fetch', request)
    await downloadVersions('p', 'f')
    expect(request).toHaveBeenCalledWith('/api/projects/p/files/f/export.versions.pdf', { credentials: 'same-origin' })
    expect(link.download).toBe('ficha-versiones.pdf')
    expect(link.click).toHaveBeenCalledOnce()
  })

  it('tells a worksheet that cannot be shuffled apart from other failures', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{"detail":"x"}', { status: 422 })))
    await expect(downloadVersions('p', 'f')).rejects.toBeInstanceOf(VersionsImpossible)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{"detail":"Sesión requerida"}', { status: 401 })))
    await expect(downloadVersions('p', 'f')).rejects.not.toBeInstanceOf(VersionsImpossible)
  })
})
