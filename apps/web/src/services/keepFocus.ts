import { nextTick } from 'vue'

const usable = (element: Element | null | undefined): element is HTMLElement =>
  !!element && element.isConnected && !(element as HTMLButtonElement).disabled
const lost = () => !document.activeElement || document.activeElement === document.body || !usable(document.activeElement)

/**
 * A control that is disabled or removed while it works drops the focus to the start of the page. Call this before the
 * action and the returned function after it: if the focus was lost, it goes back to the same control or, when that is
 * no longer possible, to the first of the given places. It never moves a focus that is somewhere else.
 */
export function keepFocus() {
  const before = typeof document === 'undefined' ? null : document.activeElement
  return async (...places: string[]) => {
    if (typeof document === 'undefined') return
    await nextTick()
    if (!lost()) return
    for (const element of [before === document.body ? null : before, ...places.map(place => document.querySelector(place))]) {
      if (!usable(element)) continue
      element.focus({ preventScroll: true })
      if (document.activeElement === element) return
    }
  }
}
