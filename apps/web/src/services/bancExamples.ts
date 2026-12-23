import type { Locale } from '../i18n'

/** Public catalogue of the Resource Bank, showing only what teachers have made with EduCrea. */
export function bancExamplesUrl(locale: Locale): string {
  return `https://recursos.edutictac.es/?ui_lang=${locale}&format=educrea`
}
