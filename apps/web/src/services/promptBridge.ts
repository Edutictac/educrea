import { LEVEL_CODES } from './levels'
export const MAX_INSTRUCTIONS = 20000
export const MAX_HANDOFF_PAYLOAD = 48000
export const PROMPT_APP_URL = 'https://pages.edutictac.es/Edutictac/edutictac-prompt/'
export const HANDOFF_STORAGE_KEY = 'eduprompt.handoff'
export const HANDOFF_PARAMS_KEY = 'eduprompt.handoff.params'

export type BridgeQuery = { openCreate: boolean; fromPrompt: boolean }
export type BridgeMeta = { language: string; level: string }
export type BridgeOptions = { calc_ops?: string[]; calc_count?: number; mix?: ('choice' | 'true_false' | 'gap')[] }
// Everything the landing needs, kept together so that signing in or reloading does not lose the type or the stage.
export type PendingHandoff = { text: string; params: string }
export type FillResult = { ok: true; text: string } | { ok: false; reason: 'empty' | 'too_long' }

function first(value: unknown): string {
  if (Array.isArray(value)) return String(value[0] ?? '')
  return value == null ? '' : String(value)
}

export function parseBridgeQuery(query: Record<string, unknown>): BridgeQuery {
  return { openCreate: first(query.nuevo) === '1', fromPrompt: first(query.desde) === 'eduprompt' }
}

export function fillInstructions(text: string): FillResult {
  const value = text.trim()
  if (!value) return { ok: false, reason: 'empty' }
  if (value.length > MAX_INSTRUCTIONS) return { ok: false, reason: 'too_long' }
  return { ok: true, text: value }
}

export function payloadFromHash(hash: string): string {
  if (!hash) return ''
  return new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash).get('encargo') ?? ''
}

export function templateFromHash(hash: string): string {
  if (!hash) return ''
  return new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash).get('plantilla') ?? ''
}

const BRIDGE_LANGUAGES = ['es', 'ca', 'va', 'en']
const BRIDGE_LEVELS = LEVEL_CODES

export function bridgeMetaFromHash(hash: string): BridgeMeta {
  if (!hash) return { language: '', level: '' }
  const params = new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash)
  const language = params.get('idioma') ?? ''
  const level = params.get('nivel') ?? ''
  return { language: BRIDGE_LANGUAGES.includes(language) ? language : '',
           level: BRIDGE_LEVELS.includes(level) ? level : '' }
}

// Only direct equivalents: when a Prompt template has none, the landing asks the teacher to choose
// instead of silently creating a different product (e.g. a printable worksheet).
const PROMPT_TYPE_TO_EDUCREA: Record<string, string> = {
  'learning-situation': 'situacion',
  infographic: 'infografia',
  'multiple-choice': 'cuestionario',
  gift: 'cuestionario',
  qti: 'cuestionario',
  h5p: 'cuestionario',
  'html-game': 'bateria',
  scorm: 'bateria',
  'exercise-battery': 'bateria',
  'word-search': 'sopa_letras',
  crossword: 'crucigrama',
  'true-false': 'verdadero_falso',
  'fill-gaps': 'huecos',
  matching: 'emparejar',
  ordering: 'ordenar',
  classifying: 'clasificar',
  flashcards: 'tarjetas',
  'reading-comprehension': 'lectura',
  'listening-comprehension': 'escucha',
  worksheet: 'ficha',
  'illustrated-worksheet': 'ficha',
  'calculation-worksheet': 'calculo',
}

const CALC_OPS = ['add', 'sub', 'mul', 'div', 'mixed']
const MIX = ['choice', 'true_false', 'gap'] as const

// Choices made in the Prompt form that live in the brief, not in the instructions. Only for the chosen type.
export function bridgeOptionsFromHash(hash: string, type: string): BridgeOptions {
  const params = new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash)
  const chosen = (params.get('opciones') ?? '').split(',')
  const result: BridgeOptions = {}
  if (type === 'calculo') {
    const ops = CALC_OPS.filter(op => chosen.includes(op))
    if (ops.length) result.calc_ops = ops
    const count = Number(params.get('cantidad'))
    if (Number.isInteger(count) && count >= 4 && count <= 40) result.calc_count = count
  }
  if (type === 'bateria') {
    const mix = MIX.filter(kind => chosen.includes(kind))
    if (mix.length) result.mix = mix
  }
  return result
}

// The fragment without the brief itself: small enough to be kept next to it.
export function paramsFromHash(hash: string): string {
  const params = new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash)
  params.delete('encargo')
  return params.toString()
}

export function eduCreaTypeForPrompt(template: string): string {
  return PROMPT_TYPE_TO_EDUCREA[template] ?? ''
}

function base64urlToBytes(value: string): Uint8Array | null {
  if (!value || !/^[A-Za-z0-9_-]+$/.test(value)) return null
  const padded = value.replace(/-/g, '+').replace(/_/g, '/').padEnd(value.length + (4 - value.length % 4) % 4, '=')
  try {
    const binary = atob(padded)
    const bytes = new Uint8Array(binary.length)
    for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index)
    return bytes
  } catch { return null }
}

async function inflate(bytes: Uint8Array): Promise<Uint8Array | null> {
  if (typeof DecompressionStream === 'undefined') return null
  try {
    const stream = new Blob([bytes as unknown as BlobPart]).stream().pipeThrough(new DecompressionStream('deflate'))
    return new Uint8Array(await new Response(stream).arrayBuffer())
  } catch { return null }
}

export async function decodePromptPayload(payload: string): Promise<string | null> {
  if (!payload || payload.length > MAX_HANDOFF_PAYLOAD + 2) return null
  const separator = payload.indexOf('.')
  if (separator < 1) return null
  const kind = payload.slice(0, separator)
  const bytes = base64urlToBytes(payload.slice(separator + 1))
  if (!bytes) return null
  const decoded = kind === 'r' ? bytes : kind === 'z' ? await inflate(bytes) : null
  if (!decoded) return null
  try {
    const result = fillInstructions(new TextDecoder('utf-8', { fatal: true }).decode(decoded))
    return result.ok ? result.text : null
  } catch { return null }
}

export function storePendingPrompt(text: string, params = ''): void {
  try {
    sessionStorage.setItem(HANDOFF_STORAGE_KEY, text.trim())
    sessionStorage.setItem(HANDOFF_PARAMS_KEY, params)
  } catch { /* ignore unavailable storage */ }
}

export function peekPendingHandoff(): PendingHandoff | null {
  const text = peekPendingPrompt()
  if (text === null) return null
  try { return { text, params: sessionStorage.getItem(HANDOFF_PARAMS_KEY) ?? '' } } catch { return { text, params: '' } }
}

export function peekPendingPrompt(): string | null {
  try {
    const text = sessionStorage.getItem(HANDOFF_STORAGE_KEY)
    const result = text ? fillInstructions(text) : null
    return result?.ok ? result.text : null
  } catch { return null }
}

export function clearPendingPrompt(): void {
  try { sessionStorage.removeItem(HANDOFF_STORAGE_KEY); sessionStorage.removeItem(HANDOFF_PARAMS_KEY) } catch { /* ignore unavailable storage */ }
}

export function takePendingPrompt(): string | null {
  const text = peekPendingPrompt()
  if (text !== null) clearPendingPrompt()
  return text
}
