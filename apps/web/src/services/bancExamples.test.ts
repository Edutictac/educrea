import { expect, it } from 'vitest'
import { bancExamplesUrl } from './bancExamples'

it('opens the Bank on EduCrea material in the current language', () => {
  const url = new URL(bancExamplesUrl('va'))
  expect(url.origin).toBe('https://recursos.edutictac.es')
  expect(url.searchParams.get('format')).toBe('educrea')
  expect(url.searchParams.get('ui_lang')).toBe('va')
})
