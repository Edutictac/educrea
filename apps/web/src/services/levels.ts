// Educational stages of the brief. The codes are stored in activity.json and read by the API (services/stages.py).
export const LEVELS = [
  { value: 'infantil', label: 'earlyYears', course: 'courseInfantil' },
  { value: 'primaria', label: 'primary', course: 'coursePrimaria' },
  { value: 'secundaria', label: 'secondary', course: 'courseSecundaria' },
  { value: 'bachillerato', label: 'baccalaureate', course: 'courseBachillerato' },
  { value: 'fp', label: 'vocational', course: 'courseFp' },
  { value: 'idiomas', label: 'languageSchool', course: 'courseIdiomas' },
  { value: 'otros', label: 'other', course: 'coursePlaceholder' },
] as const

export const LEVEL_CODES: string[] = LEVELS.map((level) => level.value)

/** Example for the «course» field that fits the chosen stage. */
export function courseExample(level: string) {
  return LEVELS.find((item) => item.value === level)?.course ?? 'coursePlaceholder'
}
