import { afterEach, expect, it, vi } from 'vitest'
import { keepFocus } from './keepFocus'

type Fake = { isConnected: boolean; disabled: boolean; focus: () => void }
function page() {
  const body = { isConnected: true, disabled: false, focus: () => undefined }
  const found: Record<string, Fake> = {}
  const document = { body, activeElement: body as Fake, querySelector: (place: string) => found[place] ?? null }
  const control = (): Fake => { const item: Fake = { isConnected: true, disabled: false, focus: () => { document.activeElement = item } }; return item }
  vi.stubGlobal('document', document)
  return { document, found, control }
}
afterEach(() => { vi.unstubAllGlobals() })

it('goes back to the button once it works again', async () => {
  const { document, control } = page(), button = control()
  button.focus()
  const restore = keepFocus()
  document.activeElement = document.body
  await restore('#other')
  expect(document.activeElement).toBe(button)
})
it('uses the next place when the button is gone or stays disabled', async () => {
  for (const change of [{ isConnected: false }, { disabled: true }]) {
    const { document, found, control } = page(), button = control()
    found['#list'] = control()
    button.focus()
    const restore = keepFocus()
    Object.assign(button, change)
    await restore('#missing', '#list')
    expect(document.activeElement).toBe(found['#list'])
  }
})
it('leaves the focus where the teacher has moved it', async () => {
  const { document, control } = page(), button = control(), field = control()
  button.focus()
  const restore = keepFocus()
  button.isConnected = false; field.focus()
  await restore('#list')
  expect(document.activeElement).toBe(field)
})
