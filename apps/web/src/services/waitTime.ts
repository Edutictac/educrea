// How long a slow operation usually takes. Honest by design: a range measured with the included AI or on this device,
// never a countdown, and nothing at all when there is no data for the AI in use.
import { t } from '../i18n'
import { aiChoice } from './aiChoice'

export interface WaitRange { min: number; max: number }  // seconds
const KEY = 'educrea.durations'
const KEPT = 7
const ENOUGH = 3

// Fastest and slowest tenth of about 100 materials generated with scripts/quality in December 2026, rounded outwards.
const INCLUDED: Record<string, WaitRange> = {
  situacion: { min: 130, max: 240 }, ficha: { min: 20, max: 90 }, calculo: { min: 20, max: 60 },
  cuestionario: { min: 25, max: 50 }, verdadero_falso: { min: 20, max: 70 }, huecos: { min: 25, max: 75 },
  bateria: { min: 25, max: 60 }, lectura: { min: 20, max: 75 }, emparejar: { min: 15, max: 60 }, ordenar: { min: 15, max: 45 },
  clasificar: { min: 15, max: 45 }, tarjetas: { min: 15, max: 45 }, actividad: { min: 30, max: 90 },
}
const SECTION: WaitRange = { min: 8, max: 16 }
const HANDOUTS: WaitRange = { min: 40, max: 90 }  // written with «Materiales y recursos»
const LOCAL: Record<string, WaitRange> = { pdf: { min: 5, max: 20 } }  // the server converts it, no AI

export function creationTask(brief: { kind: string; template?: unknown }, sections: string[] = []): string {
  if (brief.kind === 'situacion') return sections.length ? `sections:${sections.length}${sections.includes('Materiales y recursos') ? '+' : ''}` : 'situacion'
  return typeof brief.template === 'string' && brief.template ? brief.template : brief.kind
}

function measured(task: string): WaitRange | null {
  const sections = /^sections:(\d+)(\+?)$/.exec(task)
  if (!sections) return INCLUDED[task] ?? null
  const extra = sections[2] ? HANDOUTS : { min: 0, max: 0 }
  return { min: Number(sections[1]) * SECTION.min + extra.min, max: Number(sections[1]) * SECTION.max + extra.max }
}

function history(): Record<string, number[]> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, number[]> : {}
  } catch { return {} }
}
const who = (task: string) => (task in LOCAL || task.startsWith('pdf') ? '' : `${aiChoice.value.provider || 'auto'}/${aiChoice.value.model}|`) + task

export function estimateWait(task: string): WaitRange | null {
  const known = history()[who(task)]
  const seconds = Array.isArray(known) ? known.filter(item => typeof item === 'number' && item > 0) : []
  if (seconds.length >= ENOUGH) return { min: Math.min(...seconds), max: Math.max(...seconds) }
  return LOCAL[task] ?? (aiChoice.value.provider === 'educrea' ? measured(task) : null)
}

// Call the returned function only when the operation ends well: cancelled or failed ones would spoil the estimate.
export function timeOperation(task: string, now: () => number = Date.now): () => void {
  const key = who(task), started = now()
  return () => {
    try {
      const all = history()
      const previous = Array.isArray(all[key]) ? all[key] : []
      all[key] = [...previous, Math.max(1, Math.round((now() - started) / 1000))].slice(-KEPT)
      localStorage.setItem(KEY, JSON.stringify(all))
    } catch { /* storage unavailable: the general range is used */ }
  }
}

export function waitText(range: WaitRange | null): string {
  if (!range) return t('waitUnknown')
  const fill = (key: Parameters<typeof t>[0], a: number, b: number) => t(key).replace('{a}', String(a)).replace('{b}', String(b))
  if (range.max <= 90) {
    const a = Math.max(5, Math.floor(range.min / 5) * 5), b = Math.max(10, Math.ceil(range.max / 5) * 5)
    return a < b ? fill('waitSeconds', a, b) : fill('waitUpToSeconds', a, b)
  }
  const a = Math.floor(range.min / 60), b = Math.ceil(range.max / 60)
  return a >= 1 && a < b ? fill('waitMinutes', a, b) : fill('waitUpToMinutes', a, b)
}
