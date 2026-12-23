import type { Asset } from './assets'
import { searchImageBank, type BankItem, type BankProvider } from './imageBanks'

// Deterministic suggestions: the teacher's own brief is the source of the search terms. No AI call is made,
// so this costs no quota and works while the brief is still being written.
export interface BriefLike {
  title?: string
  area?: string
  challenge?: string
  final_product?: string
  instructions?: string
  context?: string
}

export interface ImageSuggestions {
  queries: string[]
  items: BankItem[]
  failed: string[]
}

const STOPWORDS = new Set([
  // Castellano
  'a', 'al', 'algo', 'algun', 'alguna', 'algunas', 'alguno', 'algunos', 'ante', 'antes', 'como', 'con', 'contra',
  'cual', 'cuando', 'de', 'del', 'desde', 'donde', 'durante', 'el', 'ella', 'ellas', 'ellos', 'en', 'entre', 'era',
  'es', 'esa', 'ese', 'eso', 'esta', 'estas', 'este', 'esto', 'estos', 'fue', 'ha', 'hacia', 'hasta', 'hay', 'la',
  'las', 'le', 'les', 'lo', 'los', 'mas', 'me', 'mi', 'mis', 'mucho', 'muy', 'no', 'nos', 'o', 'os', 'otra', 'otro',
  'para', 'pero', 'poco', 'por', 'porque', 'que', 'quien', 'se', 'sin', 'sobre', 'son', 'su', 'sus', 'te', 'tiene',
  'todo', 'todos', 'tu', 'tus', 'un', 'una', 'unas', 'uno', 'unos', 'y', 'ya', 'yo',
  // Valenciano/catalán
  'amb', 'aquest', 'aquesta', 'aquestes', 'aquests', 'aixo', 'cap', 'com', 'damunt', 'de', 'del', 'dels', 'des',
  'dins', 'el', 'els', 'en', 'entre', 'es', 'esta', 'estan', 'este', 'estes', 'estos', 'fa', 'fins', 'hi', 'ho',
  'la', 'les', 'li', 'els', 'mes', 'meu', 'meua', 'meues', 'meus', 'molt', 'molta', 'moltes', 'molts', 'ni', 'no',
  'nos', 'o', 'on', 'os', 'per', 'pero', 'poc', 'poca', 'pocs', 'poques', 'pot', 'poden', 'que', 'qui', 'se', 'sense',
  'ser', 'son', 'sota', 'seu', 'seua', 'seus', 'seues', 'te', 'teu', 'teua', 'teus', 'teues', 'tinc', 'tot', 'tota',
  'totes', 'tots', 'un', 'una', 'unes', 'uns', 'i', 'ja', 'jo',
  // English
  'a', 'about', 'after', 'all', 'also', 'an', 'and', 'any', 'are', 'as', 'at', 'be', 'because', 'been', 'before',
  'but', 'by', 'can', 'could', 'do', 'does', 'each', 'for', 'from', 'had', 'has', 'have', 'he', 'her', 'here', 'him',
  'his', 'how', 'i', 'if', 'in', 'into', 'is', 'it', 'its', 'just', 'me', 'more', 'most', 'my', 'no', 'not', 'of',
  'on', 'one', 'only', 'or', 'other', 'our', 'out', 'over', 'she', 'should', 'so', 'some', 'such', 'than', 'that',
  'the', 'their', 'them', 'then', 'there', 'these', 'they', 'this', 'those', 'to', 'too', 'up', 'us', 'very', 'was',
  'we', 'were', 'what', 'when', 'where', 'which', 'while', 'who', 'why', 'will', 'with', 'would', 'you', 'your',
  // Términos didácticos genéricos
  'actividad', 'actividades', 'alumnado', 'alumno', 'alumna', 'alumnos', 'alumnas', 'aprendizaje', 'aula', 'clase',
  'competencia', 'competencias', 'contenido', 'contenidos', 'curso', 'criterio', 'criterios', 'docente', 'docentes',
  'ejercicio', 'ejercicios', 'evaluacion', 'evaluar', 'ficha', 'fichas', 'grupo', 'grupos', 'guia', 'material',
  'materiales', 'nivel', 'objetivo', 'objetivos', 'primaria', 'secundaria', 'sesion', 'sesiones', 'situacion',
  'tarea', 'tareas', 'tema', 'unidad', 'activat', 'alumnat', 'aprenentatge', 'aula', 'classe', 'competencia',
  'competencies', 'contingut', 'continguts', 'criteri', 'criteris', 'docent', 'docents', 'exercici', 'exercicis',
  'avaluacio', 'avaluar', 'fitxa', 'fitxes', 'grup', 'grups', 'guia', 'materials', 'nivell', 'objectiu', 'objectius',
  'primaria', 'secundaria', 'sessio', 'sessions', 'situacio', 'tasca', 'tasques', 'tema', 'unitat', 'activity',
  'activities', 'assessment', 'class', 'classroom', 'content', 'course', 'curriculum', 'exercise', 'exercises',
  'group', 'groups', 'guide', 'learning', 'lesson', 'level', 'material', 'materials', 'objective', 'objectives',
  'primary', 'secondary', 'session', 'sessions', 'student', 'students', 'task', 'tasks', 'teacher', 'teachers',
  'topic', 'unit', 'worksheet',
  'crea', 'crear', 'crees', 'elabora', 'elaborar', 'disena', 'disenar', 'prepara', 'preparar', 'realiza', 'realizar',
  'dissenyar', 'realitza', 'realitzar', 'create', 'design', 'make', 'prepare', 'write',
])

const sortedWords = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  .split(/[^a-z0-9]+/)
  .filter(word => word.length >= 3 && !STOPWORDS.has(word))

const clean = (value: string) => value.replace(/\s+/g, ' ').trim().slice(0, 80)

/** Search terms taken from the brief, in priority order and without duplicates. */
export function briefQueries(brief: BriefLike, limit = 4): string[] {
  const pools = [
    sortedWords(brief.title ?? ''),
    sortedWords(brief.area ?? ''),
    sortedWords(brief.challenge ?? ''),
    sortedWords(brief.final_product ?? ''),
    sortedWords(brief.instructions ?? ''),
  ]
  const seen = new Set<string>()
  const ordered = [
    ...pools[0].slice(0, 2),
    pools[1][0], pools[2][0], pools[3][0], pools[4][0],
    ...pools[0].slice(2), ...pools[1].slice(1), ...pools[2].slice(1), ...pools[3].slice(1), ...pools[4].slice(1),
  ]
  const queries: string[] = []
  for (const word of ordered) {
    if (!word || seen.has(word)) continue
    seen.add(word)
    queries.push(clean(word))
    if (queries.length >= limit) break
  }
  return queries
}

/** ARASAAC ids already in the project, so suggestions do not offer duplicates. */
export function importedBankIds(assets: Asset[]): Set<number> {
  const ids = new Set<number>()
  for (const asset of assets) {
    const match = /^imagenes\/arasaac-(\d+)\.png$/.exec(asset.path)
    if (match) ids.add(Number(match[1]))
  }
  return ids
}

/** Provider key of every bank image already in the project (arasaac:2249, openverse:<uuid>). */
export function importedBankKeys(assets: Asset[]): Set<string> {
  const keys = new Set<string>()
  for (const asset of assets) {
    const arasaac = /^imagenes\/arasaac-(\d+)\.png$/.exec(asset.path)
    if (arasaac) { keys.add(`arasaac:${arasaac[1]}`); continue }
    const openverse = /^imagenes\/openverse-([0-9a-f-]+)\.(?:png|jpg)$/i.exec(asset.path)
    if (openverse) keys.add(`openverse:${openverse[1]}`)
    const bank = /^imagenes\/(wikimedia|met|mulberry|inaturalist)-(\d+|t\d+-\d+)\.(?:png|jpg)$/.exec(asset.path)
    if (bank) keys.add(`${bank[1]}:${bank[2]}`)
  }
  return keys
}

/** Searches one bank for each term and merges the results. A failing term does not cancel the others. */
export async function suggestImages(queries: string[], language: string, exclude: Set<string>,
                                    provider: BankProvider = 'arasaac', signal?: AbortSignal): Promise<ImageSuggestions> {
  const found = new Map<string, BankItem>()
  const failed: string[] = []
  const used: string[] = []
  for (const query of queries.slice(0, 4)) {
    if (!query) continue
    try {
      const result = await searchImageBank(provider, query, language, signal)
      used.push(query)
      for (const item of result.items) {
        const key = `${item.provider}:${item.id}`
        if (exclude.has(key) || found.has(key)) continue
        found.set(key, item)
      }
    } catch (cause) {
      if ((cause as Error)?.name === 'AbortError') throw cause
      failed.push(query)
    }
    if (found.size >= 16) break
  }
  return { queries: used, items: [...found.values()].slice(0, 16), failed }
}
