import { afterEach, describe, expect, it } from 'vitest'
import { catalanise, detectLocale, intlLocale, locale, messages, t } from './index'
import { apiMessage } from './apiErrors'
import { PROVIDER_NAMES } from '../services/aiChoice'

afterEach(() => { locale.value = 'es' })

describe('translation coverage', () => {
  it('has every message and preserves interpolation parameters in all four languages', () => {
    const keys = Object.keys(messages.es).sort()
    for (const language of ['ca', 'va', 'en'] as const) {
      expect(Object.keys(messages[language]).sort()).toEqual(keys)
      for (const key of keys as (keyof typeof messages.es)[]) {
        expect(messages[language][key].trim(), `${language}.${key}`).not.toBe('')
        const parameters = (text: string) => [...text.matchAll(/\{(\w+)\}/g)].map(match => match[1]).sort()
        expect(parameters(messages[language][key]), `${language}.${key}`).toEqual(parameters(messages.es[key]))
      }
    }
  })
  it('switches provider labels and formatting with the chosen UI language', () => {
    locale.value = 'en'
    expect(PROVIDER_NAMES.educrea).toBe('EduCrea AI')
    expect(PROVIDER_NAMES.ollama).toBe('Ollama (server)')
    expect(t('languageSpanish')).toBe('Spanish')
    expect(new Date('2026-07-01T00:00:00Z').toLocaleDateString(intlLocale(), { month: 'long', timeZone: 'UTC' })).toBe('July')
    locale.value = 'va'
    expect(intlLocale()).toBe('ca-ES-valencia')
    expect(PROVIDER_NAMES.educrea).toBe('IA EduCrea')
    locale.value = 'ca'
    expect(intlLocale()).toBe('ca')
    expect(t('logout')).toBe('Sortir')
  })
  it('names panels and buttons as they appear on the screen', () => {
    for (const language of ['es', 'ca', 'va', 'en'] as const) {
      const text = messages[language] as Record<string, string>, labels = new Set(Object.values(text).map(label => label.replace(/'/g, '’')))
      for (const key of ['firstVersionReady', 'worksheetReady', 'situationReady', 'teacherNext', 'convertFichaDone', 'duaApplied', 'proposalAutoApplied',
        'illustrationsIntro', 'paidMediaWhere', 'materialFailed', 'briefImagesHint'])
        for (const [, name] of text[key].matchAll(/[«"]([^»"]+)[»"]/g)) expect(labels, `${language}.${key}`).toContain(name.replace(/'/g, '’'))
    }
  })

  it('turns Valencian forms into Catalan, also next to accented letters', () => {
    expect(catalanise('Ací, ací i d’ací. Açò i açò.')).toBe('Aquí, aquí i d’aquí. Això i això.')
    expect(catalanise('este este (este)')).toBe('aquest aquest (aquest)')
    expect(catalanise('sesteïar, estes_x i haçaña')).toBe('sesteïar, estes_x i haçaña')
    for (const text of Object.values(messages.ca)) expect(text).not.toMatch(/(^|[^\p{L}])(ací|açò|anglés|servix)(?!\p{L})/iu)
  })
  it('translates known API messages without changing unknown provider diagnostics', () => {
    locale.value = 'en'
    expect(apiMessage('Proyecto no encontrado')).toBe('Project not found')
    expect(apiMessage('Configura tu clave de Gemini antes de generar')).toBe('Set up your Gemini key before generating')
    expect(apiMessage('IA EduCrea no está disponible ahora. Puedes utilizar tu propia API.')).toContain('EduCrea AI is unavailable')
    expect(apiMessage('Provider returned code X-123')).toBe('Provider returned code X-123')
    expect(apiMessage('cambia el idioma del encargo, pero los ejercicios siguen en el idioma anterior')).toContain('still in the previous language')
    expect(apiMessage(null)).toBe(t('error'))
    expect(apiMessage('Sin cuenta puedes tener hasta 20 proyectos. Entra con tu cuenta.')).toContain('up to 20 projects')
    locale.value = 'va'
    expect(apiMessage('Sin cuenta puedes tener hasta 20 proyectos. Entra con tu cuenta.')).toContain('fins a 20 projectes')
    expect(apiMessage('La propuesta supera el límite de archivos')).toBe('La proposta supera el límit de fitxers')
    expect(apiMessage('la redacción se ha detenido: se ha cancelado o se ha cortado la conexión')).toContain('la redacció s’ha aturat')
    expect(apiMessage('no se han podido redactar: Avaluació, Sabers bàsics (se conserva el texto anterior)'))
      .toBe('no s’han pogut redactar: Avaluació, Sabers bàsics (es conserva el text anterior)')
    expect(apiMessage('Credenciales no válidas')).toBe('Credencials no vàlides')
    locale.value = 'es'
    expect(apiMessage('La propuesta supera el límite de archivos')).toBe('La propuesta supera el límite de archivos')
    expect(apiMessage('Proyecto no encontrado')).toBe('Proyecto no encontrado')
  })
})

describe('detectLocale', () => {
  it('distinguishes Catalan from Valencian', () => {
    expect(detectLocale(['ca'], null)).toBe('ca')
    expect(detectLocale(['ca-ES'], null)).toBe('ca')
    expect(detectLocale(['ca-ES-valencia', 'es'], null)).toBe('va')
  })
  it('uses the first supported browser language', () => {
    expect(detectLocale(['en-US', 'ca', 'es'], null)).toBe('en')
    expect(detectLocale(['fr', 'ca', 'es'], null)).toBe('ca')
    expect(detectLocale(['fr', 'es-ES'], null)).toBe('es')
    expect(detectLocale(['fr'], null)).toBe('es')
  })
  it('prefers a saved choice', () => {
    expect(detectLocale(['ca'], 'es')).toBe('es')
    expect(detectLocale(['es'], 'ca')).toBe('ca')
    expect(detectLocale(['es'], 'va')).toBe('va')
    expect(detectLocale(['es'], 'en')).toBe('en')
    expect(detectLocale(['ca'], 'zz')).toBe('ca')
  })
})

it('uses Valencian demonstratives while preserving the Catalan translations', () => {
  for (const key of ['calcHint', 'convertFichaIntro', 'promptBridgeNoMatch', 'promptBridgeDocumentHint'] as const) {
    expect.soft(messages.va[key]).not.toMatch(/\baquest(a|es|s)?\b/i)
    expect.soft(messages.ca[key]).toMatch(/\baquest(a|es|s)?\b/i)
  }
})

it('includes the exercise set among the scored SCORM activities', () => {
  expect(messages.va.scormIntro).toContain('bateria d’exercicis')
  expect(messages.es.scormIntro).toContain('batería de ejercicios')
  expect(messages.en.scormIntro).toContain('exercise set')
})
