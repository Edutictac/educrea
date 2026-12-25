import { apiError } from '../i18n/apiErrors'
import type { Locale } from '../i18n'
import type { Project } from '../stores/projects'

export interface InspireItem {
  id: string; title: string; description: string; author: string; license: string; template: string; language: string
  subject: string; stage: string; url: string; thumbnail: string; adaptable: boolean
}
export interface InspireFilter { text: string; stage: string; subject: string; language: string; template: string }
export const noFilter = (): InspireFilter => ({ text: '', stage: '', subject: '', language: '', template: '' })

const FACETS = ['stage', 'subject', 'language', 'template'] as const
const plain = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

export function filterItems(items: InspireItem[], filter: InspireFilter): InspireItem[] {
  const words = plain(filter.text).split(/\s+/).filter(Boolean)
  return items.filter(item => {
    const text = plain(`${item.title} ${item.description} ${item.author} ${item.subject}`)
    return words.every(word => text.includes(word)) && FACETS.every(name => !filter[name] || item[name] === filter[name])
  })
}
/** Only the values that some resource has: no option leads to an empty list on its own. */
export const valuesOf = (items: InspireItem[], name: typeof FACETS[number]) =>
  [...new Set(items.map(item => item[name]).filter(Boolean))].sort()

// The Bank keeps one canonical name per subject, in Spanish and partly without accents: [es, va, en].
const SUBJECTS: Record<string, [string, string, string]> = {
  'Artes': ['Artes', 'Arts', 'Arts'], 'Ciencias Naturales': ['Ciencias Naturales', 'Ciències Naturals', 'Natural Science'],
  'Ciencias Sociales': ['Ciencias Sociales', 'Ciències Socials', 'Social Science'],
  'Conocimiento del Medio': ['Conocimiento del Medio', 'Coneixement del Medi', 'Science and Social Studies'],
  'Dias especiales': ['Días especiales', 'Dies especials', 'Special days'],
  'Diversas áreas': ['Diversas áreas', 'Diverses àrees', 'Several subjects'],
  'Educacion Fisica': ['Educación Física', 'Educació Física', 'Physical Education'],
  'Educacion emocional': ['Educación emocional', 'Educació emocional', 'Emotional education'],
  'Frances': ['Francés', 'Francés', 'French'], 'General': ['General', 'General', 'General'],
  'Informatica': ['Informática', 'Informàtica', 'Computing'], 'Ingles': ['Inglés', 'Anglés', 'English'],
  'Juegos': ['Juegos', 'Jocs', 'Games'], 'Lengua': ['Lengua', 'Llengua', 'Language'], 'Logica': ['Lógica', 'Lògica', 'Logic'],
  'Manualitats': ['Manualidades', 'Manualitats', 'Crafts'], 'Matematicas': ['Matemáticas', 'Matemàtiques', 'Mathematics'],
  'Musica': ['Música', 'Música', 'Music'], 'Religion': ['Religión', 'Religió', 'Religion'],
  'Seguridad Digital': ['Seguridad digital', 'Seguretat digital', 'Digital safety'],
}
export function subjectName(subject: string, locale: Locale): string {
  const names = SUBJECTS[subject]
  if (!names) return subject
  if (locale === 'ca') return names[1].replace('Francés', 'Francès').replace('Anglés', 'Anglès')
  return names[locale === 'es' ? 0 : locale === 'en' ? 2 : 1]
}

async function call(path: string, init?: RequestInit) {
  const response = await fetch(`/api/inspire${path}`, { credentials: 'same-origin', ...init })
  if (!response.ok) throw apiError(((await response.json().catch(() => ({}))) as { detail?: unknown }).detail)
  return response.json()
}
export const listInspire = () => call('') as Promise<{ bank_url: string; items: InspireItem[] }>
export const createVersion = (id: string, csrf: string) =>
  call(`/${id}/version`, { method: 'POST', headers: { 'X-CSRF-Token': csrf } }) as Promise<Project>
