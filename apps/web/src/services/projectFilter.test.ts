import { describe, expect, it } from 'vitest'
import type { Project } from '../stores/projects'
import { allTags, dateLimits, emptyFilter, filterProjects, isFiltering, parseTags } from './projectFilter'

const now = new Date(2026, 11, 23, 12)
const at = (year: number, month: number, date: number, hour = 12) => new Date(year, month - 1, date, hour).toISOString()
const project = (id: string, data: Partial<Project>): Project =>
  ({ id, slug: id, title: id, description: '', tags: [], kind: '', created_at: at(2026, 1, 1), updated_at: at(2026, 1, 1), ...data })
const items = [
  project('water', { title: 'El cicle de l’aigua', tags: ['4t', 'Medi'], kind: 'ficha', created_at: at(2026, 10, 1), updated_at: at(2026, 12, 23, 0) }),
  project('fractions', { title: 'Fraccions 10', description: 'Repàs', tags: ['4T'], kind: 'cuestionario', created_at: at(2026, 12, 20), updated_at: at(2026, 12, 20) }),
  project('old', { title: 'Fraccions 9', created_at: at(2025, 3, 1), updated_at: at(2026, 8, 31, 23) }),
]
const ids = (filter: object) => filterProjects(items, { ...emptyFilter(), ...filter }, 'va', now).map(item => item.id)

describe('project filter', () => {
  it('shows everything, last modified first, without filters', () => {
    expect(ids({})).toEqual(['water', 'fractions', 'old'])
    expect(isFiltering(emptyFilter())).toBe(false)
    expect(isFiltering({ ...emptyFilter(), sort: 'title', dateField: 'created' })).toBe(false)
    expect(isFiltering({ ...emptyFilter(), range: 'custom' })).toBe(false)
    expect(isFiltering({ ...emptyFilter(), range: 'custom', to: '2026-01-01' })).toBe(true)
  })
  it('finds words in any order, in name, description and tags, ignoring accents and capitals', () => {
    expect(ids({ text: 'AIGUA cicle' })).toEqual(['water'])
    expect(ids({ text: 'repas' })).toEqual(['fractions'])
    expect(ids({ text: 'medi' })).toEqual(['water'])
    expect(ids({ text: 'fraccions res' })).toEqual([])
  })
  it('filters by kind and by every chosen tag', () => {
    expect(ids({ kind: 'ficha' })).toEqual(['water'])
    expect(ids({ kind: 'libre' })).toEqual(['old'])
    expect(ids({ tags: ['4t'] })).toEqual(['water', 'fractions'])
    expect(ids({ tags: ['4t', 'medi'] })).toEqual(['water'])
  })
  it('filters by date of change or creation, both ends included', () => {
    expect(ids({ range: 'today' })).toEqual(['water'])
    expect(ids({ range: 'week' })).toEqual(['water', 'fractions'])
    expect(ids({ range: 'week', dateField: 'created' })).toEqual(['fractions'])
    expect(ids({ range: 'course' })).toEqual(['water', 'fractions'])
    expect(ids({ range: 'custom', from: '2026-08-31', to: '2026-12-20' })).toEqual(['fractions', 'old'])
    expect(ids({ range: 'custom', to: '2026-08-31' })).toEqual(['old'])
  })
  it('starts the school year in September', () => {
    const start = (date: Date) => new Date(dateLimits({ ...emptyFilter(), range: 'course' }, date)[0]).getFullYear()
    expect([start(new Date(2026, 7, 31)), start(new Date(2026, 8, 1)), start(new Date(2027, 0, 9))]).toEqual([2025, 2026, 2026])
  })
  it('sorts by date and by name with numbers in order', () => {
    expect(ids({ sort: 'created' })).toEqual(['fractions', 'water', 'old'])
    expect(ids({ sort: 'oldest' })).toEqual(['old', 'water', 'fractions'])
    expect(ids({ sort: 'title' })).toEqual(['water', 'old', 'fractions'])
  })
  it('counts tags once whatever their capitals and reuses the known spelling', () => {
    expect(allTags(items)).toEqual([{ name: '4t', count: 2 }, { name: 'Medi', count: 1 }])
    expect(parseTags(' 4T,  medi  natural , 4t,, Nova', ['4t'])).toEqual(['4t', 'medi natural', 'Nova'])
  })
})
