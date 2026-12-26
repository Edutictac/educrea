import { createPinia, setActivePinia } from 'pinia'
import { createRenderer, ssrContextKey, type Component } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import TeacherWorkspace from './TeacherWorkspace.vue'

// Runs the real component without drawing it: only its form and what it sends to the API matter here.
const nothing = () => null
const { createApp } = createRenderer<object, object>({ insert: nothing, remove: nothing, createElement: () => ({}), createText: () => ({}),
  createComment: () => ({}), setText: nothing, setElementText: nothing, parentNode: nothing, nextSibling: nothing, patchProp: nothing })
type Brief = Record<string, unknown>
type Workspace = { activity: Brief; dirty: boolean; blocked: boolean; loading: boolean; error: string; save: () => Promise<void>
  renamed: () => Promise<void> }

async function open(content: string | null) {
  const sent: { method: string; path: string; body: Brief }[] = []
  let file = { id: 'f1', path: 'activity.json', version: 1, content }
  vi.stubGlobal('localStorage', { getItem: nothing, setItem: nothing, removeItem: nothing })
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = url.replace('/api/projects/p1', ''), method = init.method ?? 'GET'
    if (method !== 'GET') {
      const body = init.body ? JSON.parse(String(init.body)) as Brief : {}
      sent.push({ method, path, body })
      if (path.startsWith('/files')) file = { ...file, version: file.version + 1, content: String(body.content) }
      return Response.json(file)
    }
    if (path === '/files') return Response.json(content === null ? [] : [file])
    if (path === '/files/f1') return Response.json(file)
    return Response.json(path === '/template' ? { outdated: [] } : [])
  }))
  const pinia = createPinia()
  setActivePinia(pinia)
  const app = createApp({ ...(TeacherWorkspace as Component), render: nothing } as Component, { projectId: 'p1' })
  app.provide(ssrContextKey, { modules: new Set() })  // Vitest compiles the components for the server
  const root = app.use(pinia).mount({}) as unknown as { $: { setupState: Workspace } }
  const form = root.$.setupState
  await vi.waitFor(() => expect(form.loading).toBe(false))
  const saved = async () => {
    await form.save()
    const file = sent.find(item => item.path.startsWith('/files'))!
    return { ...file, text: String(file.body.content), brief: JSON.parse(String(file.body.content)) as Brief }
  }
  return { form, sent, saved, rename: (title: string) => { file = { ...file, content: JSON.stringify({ title }), version: 5 } } }
}
afterEach(() => { vi.unstubAllGlobals() })

const EMPTY = { kind: 'actividad', title: '', instructions: '', language: 'es', level: 'primaria', activity_type: 'cuestionario',
  accessibility: { large_text: false, high_contrast: false, font: 'normal' }, answer_key: false, exercise_types: [], exercise_count: null,
  levels: 1, reading: false, calc_ops: ['add', 'sub'], calc_digits: 2, calc_count: 12, calc_problems: 3, calc_format: 'line',
  calc_carry: 'any', calc_remainder: false, calc_multiplier: 1, area: '', course: '', sessions: 4, context: '', challenge: '',
  final_product: '', evaluation: '', diversity: '' }
const FULL = { kind: 'ficha', title: 'Aigua', instructions: 'Cinc activitats', language: 'va', level: 'eso', activity_type: 'juego',
  accessibility: { large_text: true, high_contrast: true, font: 'dyslexia' }, answer_key: true, exercise_types: ['gap', 'open'],
  exercise_count: 5, levels: 3, reading: true, calc_ops: ['mul', 'div'], calc_digits: 3, calc_count: 20, calc_problems: 0,
  calc_format: 'column', calc_carry: 'without', calc_remainder: true, calc_multiplier: 2, area: 'Llengua', course: '1r', sessions: 6,
  context: 'a', challenge: 'b', final_product: 'c', evaluation: 'd', diversity: 'e' }
// What is stored of the form for a document or an activity that is not a worksheet.
const COMMON = { title: '', instructions: '', language: 'es', level: 'primaria', activity_type: 'cuestionario',
  accessibility: { large_text: false, high_contrast: false, font: 'normal' }, area: '', course: '', sessions: 4, context: '', challenge: '',
  final_product: '', evaluation: '', diversity: '' }

describe('the brief in the teacher form', () => {
  it('starts with the usual options', async () => {
    for (const content of [null, '', ' \n', '{}']) {
      const { form } = await open(content)
      expect(form.activity).toEqual(EMPTY)
      expect([form.dirty, form.blocked, form.error]).toEqual([false, false, ''])
    }
  })
  it('shows every saved option', async () => {
    const { form } = await open(JSON.stringify(FULL))
    expect(form.activity).toEqual(FULL)
    expect(form.dirty).toBe(false)
  })
  it('replaces the values it does not know', async () => {
    const wrong = Object.fromEntries(Object.keys(FULL).map(key => [key, { other: 1 }]))
    expect((await open(JSON.stringify(wrong))).form.activity).toEqual(EMPTY)
    const { form } = await open(JSON.stringify({ kind: 'plantilla', accessibility: { large_text: 'yes', font: 'comic' }, levels: 2, reading: 1,
      exercise_types: ['gap', 'other'], calc_ops: ['other'], calc_format: 'x', calc_carry: 'x', calc_multiplier: 3, exercise_count: '5' }))
    expect(form.activity).toEqual({ ...EMPTY, exercise_types: ['gap'] })
    expect((await open(JSON.stringify({ calc_ops: ['other', 'div'], accessibility: null }))).form.activity).toEqual({ ...EMPTY, calc_ops: ['div'] })
  })
  it('does not open a brief that is not an object', async () => {
    for (const content of ['[]', 'null', '7', '{']) {
      const { form } = await open(content)
      expect(form.blocked).toBe(true)
      expect(form.error).not.toBe('')
    }
  })

  it('creates the file with the options of an activity', async () => {
    const { form, saved } = await open(null)
    form.activity.title = 'Rius'
    const { method, path, body, text } = await saved()
    expect([method, path, body.path]).toEqual(['POST', '/files', 'activity.json'])
    expect(text).toBe(JSON.stringify({ kind: 'actividad', ...COMMON, title: 'Rius' }, null, 2) + '\n')
    expect(form.dirty).toBe(false)
  })
  it('keeps what the form does not show and its place in the file', async () => {
    const { form, saved } = await open(JSON.stringify({ mine: [1], title: 'Rius', template: 'cuestionario', mix: ['gap'], levels: 3,
      accessibility: { extra: true, large_text: true }, calc_seed: 7, calc_digits: 4, answer_key: true, reading: true }))
    form.activity.language = 'va'
    const { method, path, body, text } = await saved()
    expect([method, path, body.expected_version]).toEqual(['PUT', '/files/f1', 1])
    expect(text).toBe(JSON.stringify({ mine: [1], title: 'Rius', template: 'cuestionario', mix: ['gap'],
      accessibility: { extra: true, large_text: true, high_contrast: false, font: 'normal' }, calc_seed: 7, kind: 'actividad',
      instructions: '', language: 'va', level: 'primaria', activity_type: 'cuestionario', area: '', course: '', sessions: 4, context: '',
      challenge: '', final_product: '', evaluation: '', diversity: '' }, null, 2) + '\n')
  })
  it('stores only the options of each kind of document', async () => {
    const worksheet = { answer_key: true, exercise_types: ['gap', 'open'], exercise_count: 5 }
    const calc = Object.fromEntries(Object.entries(FULL).filter(([key]) => key.startsWith('calc_')))
    const common = Object.fromEntries(Object.keys(COMMON).map(key => [key, FULL[key as keyof typeof FULL]]))
    const kept = async (extra: Brief) => (await (await open(JSON.stringify({ ...FULL, ...extra }))).saved()).brief
    expect(await kept({ template: 'ficha' })).toEqual({ ...common, ...worksheet, kind: 'ficha', levels: 3, reading: true, template: 'ficha' })
    expect(await kept({ template: 'ficha', levels: 1, reading: false })).toEqual({ ...common, ...worksheet, kind: 'ficha', template: 'ficha' })
    expect(await kept({ template: 'calculo' })).toEqual({ ...common, ...worksheet, ...calc, kind: 'ficha', template: 'calculo' })
    expect(await kept({ kind: 'situacion' })).toEqual({ ...common, kind: 'situacion' })
  })
  it('stores an emptied number of exercises as «let the AI decide»', async () => {
    const { form, saved } = await open(JSON.stringify({ ...FULL, template: 'ficha' }))
    form.activity.exercise_count = ''
    expect((await saved()).brief.exercise_count).toBeNull()
  })
  it('asks for new operations only when the calculation changes', async () => {
    const { form, sent, saved } = await open(JSON.stringify({ ...FULL, template: 'calculo' }))
    form.activity.title = 'Altra'; form.activity.calc_problems = 2
    await saved()
    expect(sent.map(item => item.path)).toEqual(['/files/f1'])
    form.activity.calc_digits = 1
    await form.save()
    expect(sent.map(item => item.path.split('?')[0])).toEqual(['/files/f1', '/files/f1', '/calc'])
  })
  it('takes the new name of the project and keeps the unsaved changes', async () => {
    const { form, rename, saved } = await open(JSON.stringify({ title: 'Rius', template: 'cuestionario' }))
    form.activity.language = 'va'
    rename('Muntanyes')
    await form.renamed()
    expect([form.activity.title, form.activity.language, form.dirty]).toEqual(['Muntanyes', 'va', true])
    const { body, brief } = await saved()
    expect([body.expected_version, brief.title, brief.template]).toEqual([5, 'Muntanyes', 'cuestionario'])
  })
})
