import { describe, expect, it } from 'vitest'
import { messages } from '../i18n'
import { courseExample, LEVELS } from './levels'

describe('educational levels', () => {
  it('has a name and a course example in every language', () => {
    for (const locale of Object.values(messages) as Record<string, string>[]) {
      for (const level of LEVELS) {
        expect(locale[level.label], level.label).toBeTruthy()
        expect(locale[courseExample(level.value)], level.course).toBeTruthy()
      }
    }
  })
  it('falls back to a generic example for unknown levels', () => expect(courseExample('x')).toBe('coursePlaceholder'))
})
