/** Position of the tab that a key asks for, or null: arrows move and wrap, Home and End go to the first and the last. */
export function tabFromKey(event: KeyboardEvent, current: number, count: number): number | null {
  const next = { ArrowRight: (current + 1) % count, ArrowLeft: (current - 1 + count) % count, Home: 0, End: count - 1 }[event.key]
  if (next === undefined) return null
  event.preventDefault()  // Home and End would also scroll the page
  return next
}
