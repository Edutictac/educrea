import { beforeEach, describe, expect, it, vi } from 'vitest'
import { locale } from '../i18n'
import { aiChoice } from './aiChoice'
import { creationTask, estimateWait, timeOperation, waitText } from './waitTime'

const store = new Map<string, string>()
vi.stubGlobal('localStorage', { getItem: (key: string) => store.get(key) ?? null, setItem: (key: string, value: string) => { store.set(key, value) } })
function took(task: string, seconds: number) { let now = 0; const done = timeOperation(task, () => now); now = seconds * 1000; done() }

describe('estimated waiting time', () => {
  beforeEach(() => { store.clear(); locale.value = 'es'; aiChoice.value = { provider: 'educrea', model: 'included' } })

  it('uses the measured range with the included AI and admits it does not know the others', () => {
    expect(waitText(estimateWait('situacion'))).toBe('Suele tardar entre 2 y 4 minutos.')
    expect(waitText(estimateWait('ficha'))).toBe('Suele tardar entre 20 y 90 segundos.')
    aiChoice.value = { provider: 'groq', model: 'x' }
    expect(estimateWait('situacion')).toBeNull()
    expect(waitText(null)).toContain('depende de la IA')
    expect(estimateWait('pdf')).not.toBeNull()
  })
  it('learns from this device, separately for each AI', () => {
    aiChoice.value = { provider: 'groq', model: 'x' }
    took('ficha', 100); took('ficha', 130)
    expect(estimateWait('ficha')).toBeNull()
    took('ficha', 200)
    expect(estimateWait('ficha')).toEqual({ min: 100, max: 200 })
    expect(waitText(estimateWait('ficha'))).toBe('Suele tardar entre 1 y 4 minutos.')
    aiChoice.value = { provider: 'educrea', model: 'included' }
    expect(estimateWait('ficha')).toEqual({ min: 20, max: 90 })
    for (let i = 0; i < 10; i++) took('dua', 8)
    expect(waitText(estimateWait('dua'))).toBe('Suele tardar entre 5 y 10 segundos.')
  })
  it('ignores damaged storage', () => {
    store.set('educrea.durations', '[1'); expect(estimateWait('ficha')).toEqual({ min: 20, max: 90 })
    store.set('educrea.durations', '{"educrea/included|ficha":"x"}'); expect(estimateWait('ficha')).toEqual({ min: 20, max: 90 })
  })
  it('names each kind of creation', () => {
    expect(creationTask({ kind: 'ficha', template: 'calculo' })).toBe('calculo')
    expect(creationTask({ kind: 'actividad' })).toBe('actividad')
    expect(creationTask({ kind: 'situacion' })).toBe('situacion')
    const some = creationTask({ kind: 'situacion' }, ['Evaluación', 'Materiales y recursos'])
    expect(estimateWait(some)).toEqual({ min: 56, max: 122 })
    expect(waitText(estimateWait(some))).toBe('Suele tardar hasta 3 minutos.')
  })
})
