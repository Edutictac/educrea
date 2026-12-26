import { describe, expect, it } from 'vitest'
import { buildPreview } from './preview'
import { infographicTemplate } from './templates'

describe('infographicTemplate', () => {
  it('is self-contained, accessible and escapes the title', () => {
    const html = infographicTemplate('Notas <b>&</b>', 'es')
    expect(html).not.toMatch(/<script|https?:\/\/(?!www\.w3\.org|lucide\.dev)/)
    expect(html).toContain('<title>Notas b/b</title>')
    expect(html.match(/role="img"/g)).toHaveLength(3)
    expect(html).toContain('lucide.dev')
    expect(html).toContain('lucide-lightbulb')
    expect(buildPreview(html, {})).toContain('Primer paso')
  })
  it('translates the infographic body and accessible icon descriptions into English', () => {
    const html = infographicTemplate('Music', 'en')
    expect(html).toContain('<html lang="en">')
    expect(html).toContain('First step')
    expect(html).toContain('Light bulb: an idea')
    expect(html).toContain('More information')
    expect(html).not.toMatch(/Primer paso|Segundo paso|Más información|Bombilla/)
    expect(infographicTemplate('Música', 'va')).toContain('Primer pas')
    expect(infographicTemplate('Música', 'va')).toContain('<meta name="viewport" content="width=device-width') // readable on phones
  })
})
