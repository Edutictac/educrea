import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { guidePieces, guideSections, guideVideos, shotUrl, VIDEO_HOST, videoFor, type Shot } from './guide'
import { guideText, guideUi } from './guideUi'
import { messages, type Locale } from './index'

const languages = Object.keys(messages) as Locale[]
const isText = (value: object): value is Parameters<typeof guideText>[0] => 'es' in value && 'va' in value && 'en' in value
function texts(value: unknown): Parameters<typeof guideText>[0][] {
  if (!value || typeof value !== 'object') return []
  return isText(value) ? [value] : Object.values(value).flatMap(texts)
}
const all = texts([guideSections, guideUi])

describe('guide', () => {
  it('only names interface labels that exist, and the same ones in every language', () => {
    for (const text of all) {
      const keys = (['es', 'va', 'en'] as const).map(language => [...text[language].matchAll(/\{\{=?(\w+)\}\}/g)].map(match => match[1]!))
      for (const key of keys[0]!) expect(messages.es, key).toHaveProperty(key)
      expect([...keys[1]!].sort()).toEqual([...keys[0]!].sort())
      expect([...keys[2]!].sort()).toEqual([...keys[0]!].sort())
    }
  })

  it('leaves no markup, placeholder or empty text on the page', () => {
    for (const language of languages) for (const text of all) {
      const shown = guidePieces(guideText(text, language), language).map(piece => piece.text).join('')
      expect(shown.trim()).not.toBe('')
      expect(shown).not.toMatch(/[{}]|\]\(/)
    }
  })

  it('links only to routes of the application', () => {
    const routes = readFileSync('src/main.ts', 'utf8')
    for (const text of all) for (const piece of guidePieces(text.es, 'es')) if (piece.to) expect(routes).toContain(`path: '${piece.to}'`)
  })

  it('has every screenshot in every language and unique section anchors', () => {
    const shots = guideSections.flatMap(section => section.blocks).flatMap(block => block.type === 'shot' ? [block.name as Shot] : [])
    for (const language of languages) for (const shot of shots) expect(existsSync(`public${shotUrl(shot, language)}`), shotUrl(shot, language)).toBe(true)
    expect(new Set(guideSections.map(section => section.id)).size).toBe(guideSections.length)
  })

  it('shows every video tutorial in its section, and the web server allows its host', () => {
    const shown = guideSections.flatMap(section => section.blocks.flatMap(block => block.type === 'video' ? [[section.id, block.name]] : []))
    expect(shown).toEqual(Object.keys(guideVideos).map(name => [name, name]))
    expect(videoFor('ia', 'ca').page).toBe(videoFor('ia', 'va').page)
    expect(videoFor('ia', 'en').page).toBe(videoFor('ia', 'es').page)
    const ids = Object.values(guideVideos).flatMap(video => [video.va[0], video.es[0]])
    expect(new Set(ids).size).toBe(ids.length)
    expect(readFileSync('nginx.conf', 'utf8')).toContain(`frame-src 'self' ${VIDEO_HOST};`)
  })

  it('has no public file or folder named like a route: the web server would answer with it instead of the page', () => {
    const routes = [...readFileSync('src/main.ts', 'utf8').matchAll(/path: '\/([\w-]+)/g)].map(match => match[1])
    expect(routes).toContain('guia')
    expect(readdirSync('public').filter(name => routes.includes(name))).toEqual([])
  })
})
