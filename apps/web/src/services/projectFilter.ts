import type { Project } from '../stores/projects'

export type DateField = 'updated' | 'created'
export type DateRange = '' | 'today' | 'week' | 'month' | 'course' | 'custom'
export type ProjectSort = 'updated' | 'created' | 'oldest' | 'title'
export interface ProjectFilter {
  text: string; kind: string; tags: string[]
  dateField: DateField; range: DateRange; from: string; to: string
  sort: ProjectSort
}
export const MAX_TAGS = 10
export const MAX_TAG_CHARS = 30
export const FREE_KIND = 'libre'

export const emptyFilter = (): ProjectFilter =>
  ({ text: '', kind: '', tags: [], dateField: 'updated', range: '', from: '', to: '', sort: 'updated' })
export const isFiltering = (filter: ProjectFilter) => Boolean(filter.text.trim() || filter.kind || filter.tags.length
  || (filter.range === 'custom' ? filter.from || filter.to : filter.range))

// «Fracció» is found by typing «fraccio».
const plain = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
export const sameTag = (one: string, other: string) => one.toLowerCase() === other.toLowerCase()
export const kindOf = (project: Project) => project.kind || FREE_KIND

// Local calendar days: a project saved at 00:30 belongs to that day for the teacher, whatever UTC says.
function day(value: string, offset = 0): number {
  const [year, month, date] = value.split('-').map(Number)
  return new Date(year!, month! - 1, date! + offset).getTime()
}
export function dateLimits(filter: ProjectFilter, now = new Date()): [number, number] {
  const daysAgo = (days: number) => new Date(now.getFullYear(), now.getMonth(), now.getDate() - days).getTime()
  switch (filter.range) {
    case 'today': return [daysAgo(0), Infinity]
    case 'week': return [daysAgo(6), Infinity]
    case 'month': return [daysAgo(29), Infinity]
    case 'course': return [new Date(now.getFullYear() - (now.getMonth() < 8 ? 1 : 0), 8, 1).getTime(), Infinity]
    case 'custom': return [filter.from ? day(filter.from) : -Infinity, filter.to ? day(filter.to, 1) : Infinity]
    default: return [-Infinity, Infinity]
  }
}

export function filterProjects(projects: Project[], filter: ProjectFilter, language = 'es', now = new Date()): Project[] {
  const words = plain(filter.text).split(/\s+/).filter(Boolean)
  const [from, to] = dateLimits(filter, now)
  const time = (project: Project, field: DateField) => Date.parse(field === 'created' ? project.created_at : project.updated_at)
  const found = projects.filter(project => {
    const text = plain([project.title, project.description, ...project.tags].join(' '))
    const when = time(project, filter.dateField)
    return words.every(word => text.includes(word))
      && (!filter.kind || kindOf(project) === filter.kind)
      && filter.tags.every(tag => project.tags.some(own => sameTag(own, tag)))
      && when >= from && when < to
  })
  const byTitle = new Intl.Collator(language === 'va' ? 'ca' : language, { numeric: true, sensitivity: 'base' })
  return found.sort((a, b) => filter.sort === 'title' ? byTitle.compare(a.title, b.title)
    : filter.sort === 'oldest' ? time(a, 'created') - time(b, 'created')
      : time(b, filter.sort) - time(a, filter.sort))
}

// Every tag in use, the most common first.
export function allTags(projects: Project[]): { name: string; count: number }[] {
  const tags = new Map<string, { name: string; count: number }>()
  for (const project of projects) for (const name of project.tags) {
    const known = tags.get(name.toLowerCase())
    if (known) known.count += 1
    else tags.set(name.toLowerCase(), { name, count: 1 })
  }
  return [...tags.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))
}

// «4t, mates ,  4T» → ['4t', 'mates'], written like the tags that already exist.
export function parseTags(text: string, known: string[] = []): string[] {
  const tags: string[] = []
  for (const part of text.split(',')) {
    const name = part.trim().replace(/\s+/g, ' ')
    if (name && !tags.some(tag => sameTag(tag, name))) tags.push(known.find(tag => sameTag(tag, name)) ?? name)
  }
  return tags
}
